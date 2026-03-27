# LangGraph 架构设计文档

> 版本: v1.1.3 | 最后更新: 2026-03-27

## 目录

- [1. 系统分层架构](#1-系统分层架构)
- [2. Monorepo 包依赖关系](#2-monorepo-包依赖关系)
- [3. 核心组件架构](#3-核心组件架构)
- [4. 核心调用链路](#4-核心调用链路)
- [5. 数据流设计](#5-数据流设计)
- [6. 常见 Agent 架构模式](#6-常见-agent-架构模式)
- [7. 部署架构](#7-部署架构)

---

## 1. 系统分层架构

LangGraph 采用经典的分层架构设计，从上到下分为 6 个层次。上层依赖下层，下层对上层无感知。

```mermaid
graph TB
    subgraph "用户应用层"
        APP["用户 Agent 应用"]
    end

    subgraph "预构建组件层 (libs/prebuilt)"
        CRA["create_react_agent()"]
        TN["ToolNode"]
        TC["tools_condition()"]
        VN["ValidationNode"]
    end

    subgraph "图构建 API 层 (libs/langgraph)"
        SG["StateGraph"]
        MG["MessagesState"]
        EP["@entrypoint"]
        TK["@task"]
    end

    subgraph "执行引擎层 (pregel/)"
        PR["Pregel (主类)"]
        PP["PregelProtocol"]
        RN["PregelRunner"]
        LP["PregelLoop"]
        EX["PregelExecutor"]
    end

    subgraph "状态管理层 (channels/)"
        BC["BaseChannel"]
        LV["LastValue"]
        BA["BinaryOperatorAggregate"]
        TP["Topic"]
        EV["EphemeralValue"]
    end

    subgraph "持久化层 (libs/checkpoint + store)"
        BCS["BaseCheckpointSaver"]
        BS["BaseStore"]
        IMS["InMemorySaver"]
        PGS["PostgresSaver"]
        SLS["SQLiteSaver"]
    end

    subgraph "序列化层 (checkpoint/serde)"
        JP["JsonPlusSerializer"]
        MP["MsgPackSerializer"]
        ES["EncryptedSerializer"]
    end

    APP --> CRA & TN & SG & EP
    CRA & TN & TC & VN --> SG
    SG & MG --> PR
    EP & TK --> PR
    PR --> PP & RN
    RN --> LP & EX
    LP --> BC
    BC --> LV & BA & TP & EV
    PR --> BCS & BS
    BCS --> IMS & PGS & SLS
    BCS --> JP & MP & ES
```

**说明**: LangGraph 的核心设计理念是"低级编排框架"。用户可以在任意层次接入：使用预构建组件快速创建 Agent，或直接使用 StateGraph/函数式 API 进行精细控制。执行引擎层（Pregel）是整个框架的心脏，负责图的调度、执行和状态管理。

---

## 2. Monorepo 包依赖关系

LangGraph 采用 monorepo 结构，包含 9 个独立发布的包。

```mermaid
graph LR
    subgraph "核心包"
        CP["langgraph-checkpoint<br/>(基础接口)"]
        LG["langgraph<br/>(核心框架)"]
        PB["langgraph-prebuilt<br/>(预构建组件)"]
    end

    subgraph "Checkpoint 实现"
        PG["langgraph-checkpoint-postgres"]
        SL["langgraph-checkpoint-sqlite"]
    end

    subgraph "SDK & CLI"
        SDK_PY["langgraph-sdk (Python)"]
        SDK_JS["langgraph-sdk (JS/TS)"]
        CLI["langgraph-cli"]
    end

    CP --> PG
    CP --> SL
    CP --> PB
    CP --> LG
    PB --> LG
    SDK_PY --> LG
    SDK_PY --> CLI

    style CP fill:#e1f5fe
    style LG fill:#fff3e0
    style PB fill:#e8f5e9
```

**说明**: `langgraph-checkpoint` 是最底层的包，定义了所有持久化相关的抽象接口。`langgraph` 核心包依赖 checkpoint、prebuilt 和 sdk-py。修改底层包时需要注意对所有下游包的影响。

---

## 3. 核心组件架构

### 3.1 StateGraph 构建流程

从定义状态到执行图的完整生命周期：

```mermaid
flowchart TD
    A["定义 State Schema<br/>TypedDict + Annotated[type, reducer]"] --> B["创建 StateGraph(state_schema=...)"]
    B --> C["add_node(name, function)<br/>注册节点"]
    C --> D{"定义边"}
    D -->|"确定性路由"| E["add_edge(source, target)"]
    D -->|"条件路由"| F["add_conditional_edges(source, path_func, path_map)"]
    E & F --> G["set_entry_point() / set_finish_point()<br/>或使用 START/END 常量"]
    G --> H["compile(checkpointer, store, cache)<br/>编译为可执行图"]
    H --> I["CompiledStateGraph<br/>(Pregel 实例)"]
    I --> J{"执行方式"}
    J -->|"同步"| K["invoke(input, config)"]
    J -->|"流式"| L["stream(input, config, stream_mode)"]
    J -->|"异步"| M["ainvoke() / astream()"]

    style A fill:#e3f2fd
    style H fill:#fff9c4
    style I fill:#c8e6c9
```

**说明**: `StateGraph` 是一个构建器（Builder）模式的实现。`compile()` 方法将构建器转换为 `Pregel` 实例（即 `CompiledStateGraph`），后者才是真正可执行的对象。编译过程中会验证图的结构、解析 Channel 类型、设置 reducer 等。

### 3.2 Pregel 执行引擎内部架构

```mermaid
graph TB
    subgraph "Pregel 主类 (pregel/main.py)"
        PREGEL["Pregel<br/>- nodes: dict[str, PregelNode]<br/>- channels: dict[str, BaseChannel]<br/>- checkpointer: BaseCheckpointSaver<br/>- store: BaseStore"]
    end

    subgraph "执行控制"
        RUNNER["PregelRunner<br/>(pregel/_runner.py)<br/>管理执行循环的生命周期"]
        LOOP["SyncPregelLoop / AsyncPregelLoop<br/>(pregel/_loop.py)<br/>单步执行逻辑"]
        EXECUTOR["PregelExecutor<br/>(pregel/_executor.py)<br/>并行任务执行器"]
    end

    subgraph "I/O 处理"
        READ["ChannelRead<br/>(pregel/_read.py)<br/>从 Channel 读取状态"]
        WRITE["ChannelWrite<br/>(pregel/_write.py)<br/>向 Channel 写入更新"]
        IO["_io.py<br/>输入/输出处理"]
    end

    subgraph "辅助模块"
        ALGO["_algo.py<br/>核心调度算法"]
        RETRY["_retry.py<br/>重试逻辑"]
        CKPT["_checkpoint.py<br/>检查点管理"]
        DEBUG["debug.py<br/>调试信息生成"]
        MSG["_messages.py<br/>消息流处理"]
        DRAW["_draw.py<br/>图可视化"]
    end

    PREGEL --> RUNNER
    RUNNER --> LOOP
    LOOP --> EXECUTOR
    LOOP --> ALGO
    LOOP --> CKPT
    EXECUTOR --> READ & WRITE
    READ & WRITE --> IO
    RUNNER --> RETRY
    RUNNER --> DEBUG & MSG
    PREGEL --> DRAW

    style PREGEL fill:#fff3e0
    style LOOP fill:#e8f5e9
    style ALGO fill:#fce4ec
```

**说明**: Pregel 执行引擎的核心是"超步"（Superstep）循环。每个超步中：(1) `_algo.py` 确定哪些节点需要执行；(2) `PregelExecutor` 并行执行这些节点；(3) 节点通过 `ChannelWrite` 写入更新；(4) `_checkpoint.py` 创建检查点。循环持续直到没有更多节点需要执行或达到递归限制。

### 3.3 Channel 类型体系

```mermaid
classDiagram
    class BaseChannel {
        <<abstract>>
        +key: str
        +typ: Any
        +ValueType: Any
        +UpdateType: Any
        +get() Value
        +update(values) bool
        +checkpoint() Checkpoint
        +from_checkpoint(checkpoint) Self
        +consume() bool
        +finish() bool
    }

    class LastValue {
        保留最后写入的值
        +get() Value
        +update(values) bool
    }

    class BinaryOperatorAggregate {
        使用 reducer 函数聚合值
        -operator: Callable
        +get() Value
        +update(values) bool
    }

    class Topic {
        追加模式，收集所有写入
        +get() Sequence[Value]
        +update(values) bool
        +consume() bool
    }

    class EphemeralValue {
        临时值，每步重置
        +get() Value
        +update(values) bool
    }

    class AnyValue {
        接受任意值
        +get() Value
        +update(values) bool
    }

    class NamedBarrierValue {
        命名屏障，等待所有指定节点完成
        +get() Value
        +update(values) bool
    }

    BaseChannel <|-- LastValue
    BaseChannel <|-- BinaryOperatorAggregate
    BaseChannel <|-- Topic
    BaseChannel <|-- EphemeralValue
    BaseChannel <|-- AnyValue
    BaseChannel <|-- NamedBarrierValue
```

**说明**: Channel 是 LangGraph 状态管理的核心抽象。当用户定义 `State(TypedDict)` 时，每个字段会被映射为一个 Channel：普通字段映射为 `LastValue`（保留最后值），带 `Annotated[type, reducer]` 的字段映射为 `BinaryOperatorAggregate`（使用 reducer 聚合）。`Topic` 用于内部的消息传递。

---

## 4. 核心调用链路

### 4.1 `graph.invoke()` 完整调用链路

```mermaid
sequenceDiagram
    participant User as 用户
    participant Pregel as Pregel (主类)
    participant Runner as PregelRunner
    participant Loop as PregelLoop
    participant Algo as _algo.py
    participant Channel as Channels
    participant Node as 用户节点
    participant CKP as CheckpointSaver

    User->>Pregel: invoke(input, config)
    activate Pregel

    Pregel->>CKP: get_tuple(config)
    CKP-->>Pregel: CheckpointTuple | None

    Pregel->>Channel: 初始化 Channels<br/>(from_checkpoint 或 新建)

    Pregel->>Channel: update([input])<br/>写入 START channel

    Pregel->>Runner: tick(input_keys, stream)
    activate Runner

    loop 超步循环 (Superstep)
        Runner->>Loop: step()
        activate Loop

        Loop->>Algo: prepare_next_tasks()
        Algo->>Channel: 检查 channel_versions<br/>vs versions_seen
        Algo-->>Loop: 待执行任务列表

        alt 有待执行任务
            Loop->>Runner: 提交任务到 Executor
            Runner->>Node: 执行节点函数(state)
            activate Node
            Node-->>Runner: 返回状态更新 dict
            deactivate Node

            Runner->>Channel: ChannelWrite.update(values)
            Channel-->>Runner: 更新成功

            Loop->>CKP: put(checkpoint, metadata)
            CKP-->>Loop: 持久化完成
        else 无待执行任务 (到达 END)
            Loop-->>Runner: 执行完成
        end

        deactivate Loop
    end

    Runner-->>Pregel: 最终状态
    deactivate Runner

    Pregel->>Channel: 读取 END channel
    Pregel-->>User: 返回输出结果
    deactivate Pregel
```

**说明**: `invoke()` 是同步执行的入口。核心流程是一个超步循环：每步中，算法模块检查哪些 Channel 有新数据（通过版本号比较），确定需要执行的节点，并行执行后将结果写回 Channel。循环持续直到没有节点需要执行（即到达 `END`）或触发中断。

### 4.2 `graph.stream()` 流式输出数据流

```mermaid
flowchart LR
    subgraph "执行引擎"
        LOOP["PregelLoop<br/>超步循环"]
        NODE["Node 执行"]
        CW["ChannelWrite"]
    end

    subgraph "StreamProtocol"
        SP["StreamProtocol<br/>__call__(chunk)"]
    end

    subgraph "stream_mode 分发"
        V["values<br/>每步后完整状态"]
        U["updates<br/>节点名→更新"]
        M["messages<br/>LLM token 流"]
        C["custom<br/>StreamWriter 数据"]
        CK["checkpoints<br/>检查点事件"]
        T["tasks<br/>任务开始/结束"]
        D["debug<br/>checkpoints + tasks"]
    end

    subgraph "用户"
        USER["for chunk in<br/>graph.stream(...)"]
    end

    LOOP --> NODE
    NODE --> CW
    CW --> SP

    NODE -->|"LLM 回调"| M
    NODE -->|"StreamWriter()"| C

    SP --> V & U & CK & T & D

    V & U & M & C & CK & T & D --> USER
```

**说明**: 流式输出通过 `StreamProtocol` 统一管理。不同的 `stream_mode` 决定了输出的内容和时机。`messages` 模式通过 LangChain 的回调机制捕获 LLM 的逐 token 输出；`custom` 模式通过 `StreamWriter` 让用户在节点内主动推送数据。

### 4.3 `interrupt()` 中断/恢复完整流程

```mermaid
sequenceDiagram
    participant User as 用户
    participant Graph as CompiledGraph
    participant Node as 节点函数
    participant Int as interrupt()
    participant CKP as CheckpointSaver

    Note over User,CKP: === 第一次调用（触发中断）===

    User->>Graph: stream({"query": "..."}, config)
    Graph->>Node: 执行节点
    Node->>Int: interrupt("请确认是否继续?")

    Int->>Int: 检查 scratchpad.resume<br/>(无 resume 值)
    Int-->>Node: 抛出 GraphInterrupt

    Graph->>CKP: put(checkpoint)<br/>保存中断状态 + interrupt 信息
    Graph-->>User: yield {"__interrupt__": (Interrupt(value="请确认是否继续?", id="xxx"),)}

    Note over User,CKP: === 用户审查并恢复 ===

    User->>Graph: stream(Command(resume="确认继续"), config)
    Graph->>CKP: get_tuple(config)<br/>恢复检查点
    Graph->>Node: 重新执行节点（从头开始）

    Node->>Int: interrupt("请确认是否继续?")
    Int->>Int: 检查 scratchpad.resume<br/>(找到 resume 值)
    Int-->>Node: 返回 "确认继续"

    Node->>Node: 继续执行后续逻辑
    Node-->>Graph: 返回结果
    Graph-->>User: yield {"node_name": result}
```

**说明**: `interrupt()` 的核心机制是：第一次调用时抛出 `GraphInterrupt` 异常中断执行，并将中断信息保存到 Checkpoint。恢复时，节点会**从头重新执行**，但 `interrupt()` 会检测到已有 resume 值，直接返回该值而不再抛异常。如果节点中有多个 `interrupt()` 调用，它们通过索引顺序与 resume 值一一匹配。

### 4.4 `Command` 跨图通信流程

```mermaid
sequenceDiagram
    participant User as 用户
    participant Parent as 父图 (Parent Graph)
    participant Sub as 子图 (Subgraph)
    participant SubNode as 子图节点

    User->>Parent: invoke(input)
    Parent->>Sub: 调用子图节点

    Sub->>SubNode: 执行子图节点
    SubNode->>SubNode: return Command(<br/>  graph=Command.PARENT,<br/>  update={"key": "value"},<br/>  goto="parent_node"<br/>)

    SubNode-->>Sub: ParentCommand 异常冒泡
    Sub-->>Parent: 捕获 ParentCommand

    Parent->>Parent: 应用 update 到父图状态
    Parent->>Parent: 导航到 goto 指定的节点

    Parent-->>User: 继续执行并返回结果
```

**说明**: `Command` 是 LangGraph 中最强大的控制流原语。当 `graph=Command.PARENT` 时，命令会通过 `ParentCommand` 异常从子图冒泡到父图。父图捕获后应用状态更新并执行导航。这使得子图可以直接影响父图的执行流程。

---

## 5. 数据流设计

### 5.1 Channel 状态数据流

```mermaid
flowchart TD
    subgraph "Node A 执行"
        NA["Node A<br/>return {'count': 1, 'items': ['a']}"]
    end

    subgraph "ChannelWrite 分发"
        CW["ChannelWrite<br/>按 key 分发到对应 Channel"]
    end

    subgraph "Channel 层"
        CH1["Channel 'count'<br/>(LastValue)<br/>直接覆盖: 1"]
        CH2["Channel 'items'<br/>(BinaryOperatorAggregate)<br/>reducer: operator.add<br/>['existing'] + ['a'] = ['existing', 'a']"]
    end

    subgraph "ChannelRead 聚合"
        CR["ChannelRead<br/>聚合所有 Channel 为完整 State"]
    end

    subgraph "Node B 接收"
        NB["Node B<br/>state = {'count': 1, 'items': ['existing', 'a']}"]
    end

    NA --> CW
    CW --> CH1 & CH2
    CH1 & CH2 --> CR
    CR --> NB

    style CH1 fill:#e3f2fd
    style CH2 fill:#fff3e0
```

**说明**: 节点返回的字典会被 `ChannelWrite` 按 key 分发到对应的 Channel。`LastValue` Channel 直接覆盖旧值；`BinaryOperatorAggregate` Channel 使用用户定义的 reducer 函数（如 `operator.add`）将新值与旧值聚合。`ChannelRead` 在下一步将所有 Channel 的值聚合为完整的 State 传递给下一个节点。

### 5.2 Checkpoint 持久化数据流

```mermaid
flowchart TD
    subgraph "执行步骤完成"
        STEP["超步完成<br/>所有节点执行完毕"]
    end

    subgraph "创建 Checkpoint"
        CC["create_checkpoint()<br/>收集所有 Channel 值"]
        META["CheckpointMetadata<br/>source, step, parents, run_id"]
    end

    subgraph "序列化"
        SERDE["SerializerProtocol"]
        JSON["JsonPlusSerializer<br/>(默认, JSON 兼容)"]
        MSGPACK["MsgPackSerializer<br/>(高性能, 二进制)"]
        ENC["EncryptedSerializer<br/>(加密包装)"]
    end

    subgraph "存储后端"
        MEM["InMemorySaver<br/>(开发/测试)"]
        PG["PostgresSaver<br/>(生产推荐)"]
        SQ["SQLiteSaver<br/>(轻量级)"]
    end

    subgraph "恢复流程"
        GET["get_tuple(config)<br/>按 thread_id + checkpoint_id 查询"]
        DESER["反序列化 Channel 值"]
        RESTORE["Channel.from_checkpoint(data)<br/>恢复 Channel 状态"]
    end

    STEP --> CC
    CC --> META
    CC --> SERDE
    SERDE --> JSON & MSGPACK & ENC
    JSON & MSGPACK & ENC --> MEM & PG & SQ

    MEM & PG & SQ --> GET
    GET --> DESER
    DESER --> RESTORE

    style CC fill:#e8f5e9
    style GET fill:#e3f2fd
```

**说明**: Checkpoint 是 LangGraph 实现持久化执行（Durable Execution）的核心机制。每个超步完成后，所有 Channel 的值被序列化并存储。恢复时，通过 `thread_id` 和 `checkpoint_id` 定位到具体的检查点，反序列化后恢复 Channel 状态。这使得图可以在任意步骤暂停和恢复，支持故障恢复和时间旅行调试。

---

## 6. 常见 Agent 架构模式

### 6.1 ReAct Agent（推理-行动循环）

```mermaid
graph TD
    START((START)) --> Agent
    Agent["Agent 节点<br/>(LLM 推理)"]
    Agent --> TC{"tools_condition()<br/>有工具调用?"}
    TC -->|"是"| Tools["ToolNode<br/>(执行工具)"]
    TC -->|"否"| END((END))
    Tools --> Agent

    style Agent fill:#e3f2fd
    style Tools fill:#fff3e0
```

**说明**: ReAct 是最经典的 Agent 模式。LLM 在每一步决定是调用工具还是直接回答。`create_react_agent()` 封装了这个模式，自动创建 Agent 节点、ToolNode 和条件路由。

### 6.2 Multi-Agent Supervisor（监督者模式）

```mermaid
graph TD
    START((START)) --> Supervisor
    Supervisor["Supervisor<br/>(路由决策)"]
    Supervisor -->|"分配给 A"| AgentA["Agent A<br/>(专业领域 1)"]
    Supervisor -->|"分配给 B"| AgentB["Agent B<br/>(专业领域 2)"]
    Supervisor -->|"分配给 C"| AgentC["Agent C<br/>(专业领域 3)"]
    Supervisor -->|"完成"| END((END))
    AgentA --> Supervisor
    AgentB --> Supervisor
    AgentC --> Supervisor

    style Supervisor fill:#fce4ec
    style AgentA fill:#e3f2fd
    style AgentB fill:#e8f5e9
    style AgentC fill:#fff3e0
```

**说明**: Supervisor 模式中，一个中心节点（Supervisor）负责将任务分配给专业的子 Agent。每个子 Agent 完成后将结果返回给 Supervisor，由其决定下一步行动。这种模式适合需要多种专业能力协作的复杂任务。

### 6.3 Map-Reduce（并行处理后聚合）

```mermaid
graph TD
    START((START)) --> Router
    Router["条件路由<br/>return [Send('worker', item)<br/>for item in items]"]
    Router -->|"Send(item1)"| W1["Worker 1"]
    Router -->|"Send(item2)"| W2["Worker 2"]
    Router -->|"Send(item3)"| W3["Worker 3"]
    W1 & W2 & W3 --> Aggregator["聚合节点<br/>(通过 reducer 自动聚合)"]
    Aggregator --> END((END))

    style Router fill:#fff3e0
    style W1 fill:#e3f2fd
    style W2 fill:#e3f2fd
    style W3 fill:#e3f2fd
    style Aggregator fill:#e8f5e9
```

**说明**: Map-Reduce 模式通过 `Send` 类型实现。条件路由函数返回多个 `Send` 对象，每个 `Send` 会创建一个独立的任务实例。所有任务并行执行，结果通过 `Annotated[list, operator.add]` 等 reducer 自动聚合到状态中。

### 6.4 Human-in-the-loop（人机交互审批）

```mermaid
graph TD
    START((START)) --> Draft
    Draft["起草节点<br/>(生成内容)"]
    Draft --> Review
    Review["审查节点<br/>interrupt('请审查')"]
    Review -->|"Command(resume='approved')"| Publish["发布节点"]
    Review -->|"Command(resume='rejected')"| Draft
    Publish --> END((END))

    style Draft fill:#e3f2fd
    style Review fill:#fff9c4
    style Publish fill:#e8f5e9
```

**说明**: Human-in-the-loop 模式通过 `interrupt()` 函数实现。当执行到需要人工审查的节点时，`interrupt()` 暂停执行并将审查请求发送给用户。用户通过 `Command(resume=...)` 提供反馈后，图从中断点恢复执行。

### 6.5 Subgraph（子图嵌套）

```mermaid
graph TD
    subgraph "父图"
        START((START)) --> NodeA["Node A"]
        NodeA --> SUB["子图节点"]
        SUB --> NodeB["Node B"]
        NodeB --> END((END))
    end

    subgraph "子图 (作为节点嵌入)"
        S_START((START)) --> S1["Sub Node 1"]
        S1 --> S2["Sub Node 2"]
        S2 --> S_END((END))
    end

    SUB -.->|"调用"| S_START
    S_END -.->|"返回"| SUB

    style SUB fill:#fff3e0
```

**说明**: 子图可以作为父图的一个节点嵌入。子图拥有独立的状态 schema，通过输入/输出 schema 与父图交互。子图可以选择继承父图的 checkpointer（`checkpointer=True`）或禁用（`checkpointer=False`）。

---

## 7. 部署架构

### 7.1 生产部署架构

```mermaid
graph TB
    subgraph "客户端"
        WEB["Web 应用"]
        MOB["移动端"]
        API_C["API 客户端"]
    end

    subgraph "LangGraph Server"
        LGS["LangGraph Server<br/>(langgraph-cli / LangSmith Deployment)"]
        REST["REST API<br/>/threads, /runs, /store"]
    end

    subgraph "LangGraph 执行引擎"
        ENGINE["Pregel 执行引擎"]
        AGENTS["Agent 图实例"]
    end

    subgraph "外部服务"
        LLM["LLM Provider<br/>(OpenAI / Anthropic / ...)"]
        TOOLS["外部工具 / API"]
    end

    subgraph "持久化"
        PG_DB["PostgreSQL<br/>(Checkpoint + Store)"]
        REDIS["Redis<br/>(缓存)"]
    end

    subgraph "可观测性"
        LS["LangSmith<br/>(Tracing + Eval)"]
    end

    WEB & MOB & API_C -->|"HTTP/WebSocket"| REST
    REST --> LGS
    LGS --> ENGINE
    ENGINE --> AGENTS
    AGENTS --> LLM & TOOLS
    ENGINE --> PG_DB & REDIS
    ENGINE -->|"Traces"| LS

    style LGS fill:#fff3e0
    style ENGINE fill:#e3f2fd
    style PG_DB fill:#e8f5e9
```

**说明**: 生产环境中，LangGraph 通过 LangGraph Server 提供 REST API 服务。客户端通过 HTTP/WebSocket 与服务端交互。执行引擎使用 PostgreSQL 进行状态持久化，Redis 进行缓存加速。LangSmith 提供全链路追踪和评估能力。

### 7.2 双 API 风格对比

| 特性 | 图式 API (StateGraph) | 函数式 API (@entrypoint + @task) |
|------|----------------------|----------------------------------|
| **定义方式** | 显式定义节点和边 | 装饰器 + 普通函数调用 |
| **状态管理** | TypedDict + Channel + Reducer | 函数参数 + `previous` + `entrypoint.final` |
| **并行执行** | 通过图结构自动并行 | 通过 `task()` 返回 Future 手动并行 |
| **条件路由** | `add_conditional_edges()` | 普通 if/else 控制流 |
| **适用场景** | 复杂的多步骤工作流 | 简单的线性/分支工作流 |
| **底层实现** | 直接构建 Pregel | 编译为单节点 Pregel |
| **子图支持** | 原生支持 | 通过嵌套 entrypoint |

---

## 附录：关键术语表

| 术语 | 英文 | 说明 |
|------|------|------|
| 超步 | Superstep | Pregel 计算模型中的一个执行步骤，所有就绪节点并行执行 |
| 通道 | Channel | 节点间通信的抽象，管理状态的读写和聚合 |
| 检查点 | Checkpoint | 图执行状态的快照，用于持久化和恢复 |
| 归约器 | Reducer | 用于聚合多个更新值的函数（如 `operator.add`） |
| 中断 | Interrupt | 暂停图执行以等待外部输入的机制 |
| 命令 | Command | 控制图执行流程的原语（更新状态、恢复中断、导航节点） |
| 发送 | Send | 动态创建任务实例的原语，用于 map-reduce 模式 |
| 线程 | Thread | 一个独立的执行上下文，通过 `thread_id` 标识 |
| 持久化执行 | Durable Execution | 图可以在任意步骤暂停、持久化并恢复的能力 |
