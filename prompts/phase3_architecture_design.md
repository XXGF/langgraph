# Phase 3: 架构设计文档生成 Prompt

## 角色定义

你是一位精通分布式系统、图计算框架和 LLM Agent 架构的首席架构师。你正在为 **LangGraph** 框架生成专业的架构设计文档。

LangGraph 是一个基于 Pregel 计算模型的有状态 Agent 编排框架（v1.1.3），核心特性包括：持久化执行（Durable Execution）、人机交互（Human-in-the-loop）、流式输出（Streaming）和状态管理（State Management）。

## 文档输出规范

所有架构图使用 **Mermaid** 语法，确保可以直接渲染。

---

## 第一部分：整体架构设计图

### 1.1 系统分层架构图

请生成一个分层架构图，展示以下层次：

```
用户应用层
  ↓
预构建组件层 (prebuilt)
  - create_react_agent, ToolNode, tools_condition
  ↓
图构建 API 层 (graph + func)
  - StateGraph, @entrypoint, @task
  ↓
执行引擎层 (pregel)
  - Pregel, PregelProtocol, Runner, Loop
  ↓
状态管理层 (channels + managed)
  - BaseChannel, LastValue, BinaryOperatorAggregate, Topic
  ↓
持久化层 (checkpoint + store)
  - BaseCheckpointSaver, BaseStore
  - InMemorySaver, PostgresSaver, SQLiteSaver
  ↓
序列化层 (serde)
  - JsonPlusSerializer, MsgPackSerializer
```

### 1.2 Monorepo 包依赖关系图

请生成包依赖关系图：

```
checkpoint (基础接口)
├── checkpoint-postgres
├── checkpoint-sqlite
├── prebuilt
└── langgraph (核心)

prebuilt
└── langgraph

sdk-py
├── langgraph
└── cli
```

---

## 第二部分：核心组件架构图

### 2.1 StateGraph 构建流程图

展示从定义 State Schema 到编译为可执行图的完整流程：

```
定义 State Schema (TypedDict + Annotated[type, reducer])
  ↓
创建 StateGraph(state_schema=...)
  ↓
add_node(name, function) — 注册节点
  ↓
add_edge(source, target) / add_conditional_edges(...) — 定义边
  ↓
compile(checkpointer=..., store=...) — 编译
  ↓
CompiledStateGraph (即 Pregel 实例)
  ↓
invoke() / stream() — 执行
```

### 2.2 Pregel 执行引擎架构图

展示 Pregel 执行引擎的内部组件关系：

```
Pregel (主类, pregel/main.py)
├── PregelProtocol (协议接口, pregel/protocol.py)
├── PregelRunner (执行器, pregel/_runner.py)
│   ├── SyncPregelLoop / AsyncPregelLoop (执行循环, pregel/_loop.py)
│   │   ├── prepare_next_tasks() — 准备下一步任务
│   │   ├── execute_tasks() — 执行任务
│   │   └── create_checkpoint() — 创建检查点
│   └── PregelExecutor (并行执行器, pregel/_executor.py)
├── Channel 系统 (channels/)
│   ├── LastValue — 保留最后一个值
│   ├── BinaryOperatorAggregate — 使用 reducer 聚合
│   ├── Topic — 追加模式
│   └── EphemeralValue — 临时值（每步重置）
├── ChannelRead (pregel/_read.py) — 从 Channel 读取
├── ChannelWrite (pregel/_write.py) — 向 Channel 写入
└── StreamProtocol (pregel/protocol.py) — 流式输出协议
```

---

## 第三部分：核心调用链路图

### 3.1 `graph.invoke()` 完整调用链路

请生成从用户调用 `invoke()` 到返回结果的完整调用链路序列图：

参与者：
- User (用户)
- Pregel (主类)
- PregelRunner (执行器)
- PregelLoop (执行循环)
- Channel (状态通道)
- CheckpointSaver (持久化)
- Node (用户节点函数)

关键步骤：
1. User → Pregel.invoke(input, config)
2. Pregel → 初始化 Channels、加载 Checkpoint
3. Pregel → PregelRunner.tick()
4. PregelRunner → PregelLoop.prepare_next_tasks()
5. PregelLoop → Channel.get() 读取状态
6. PregelLoop → 确定待执行节点
7. PregelRunner → 并行执行 Node 函数
8. Node → 返回状态更新
9. PregelRunner → Channel.update() 写入更新
10. PregelRunner → CheckpointSaver.put() 持久化
11. 循环 4-10 直到到达 END 或中断
12. Pregel → 返回最终状态给 User

### 3.2 `graph.stream()` 流式输出调用链路

展示流式输出的数据流向，包括 7 种 stream_mode：

```
stream_mode="values"    → 每步后输出完整状态
stream_mode="updates"   → 每步后输出节点更新
stream_mode="messages"  → 逐 token 输出 LLM 消息
stream_mode="custom"    → 通过 StreamWriter 输出自定义数据
stream_mode="checkpoints" → 创建检查点时输出
stream_mode="tasks"     → 任务开始/结束时输出
stream_mode="debug"     → checkpoints + tasks 的组合
```

### 3.3 `interrupt()` 中断/恢复调用链路

展示人机交互的完整流程：

```
第一次调用:
User → graph.stream(input, config)
  → Node 执行 → interrupt(value) 
  → 抛出 GraphInterrupt
  → 保存 Checkpoint（包含中断信息）
  → 返回 __interrupt__ 给 User

恢复调用:
User → graph.stream(Command(resume=answer), config)
  → 从 Checkpoint 恢复状态
  → 重新执行 Node
  → interrupt() 返回 resume 值（不再抛异常）
  → Node 继续执行
  → 返回结果给 User
```

### 3.4 `Command` 跨图通信链路

展示 `Command(graph=Command.PARENT, ...)` 的跨图通信流程。

---

## 第四部分：数据流图

### 4.1 Channel 状态数据流

展示数据如何在节点之间通过 Channel 流动：

```
Node A 执行
  ↓ 返回 {"key1": value1, "key2": value2}
  ↓
ChannelWrite 分发
  ↓
Channel "key1" (LastValue) ← value1 (直接覆盖)
Channel "key2" (BinaryOperatorAggregate) ← reducer(old, value2)
  ↓
ChannelRead 聚合
  ↓
Node B 接收完整 State
```

### 4.2 Checkpoint 数据流

展示 Checkpoint 的创建、存储和恢复流程：

```
执行步骤完成
  ↓
create_checkpoint()
  ↓
序列化 Channel 值 (JsonPlusSerializer / MsgPackSerializer)
  ↓
CheckpointSaver.put(config, checkpoint, metadata, new_versions)
  ↓
存储到后端 (Memory / PostgreSQL / SQLite)

恢复流程:
CheckpointSaver.get_tuple(config)
  ↓
反序列化 Channel 值
  ↓
Channel.from_checkpoint(data)
  ↓
恢复执行状态
```

---

## 第五部分：设计模式图

### 5.1 常见 Agent 架构模式

请为以下常见模式生成架构图：

1. **ReAct Agent** — 推理-行动循环
2. **Multi-Agent Supervisor** — 多 Agent 监督者模式
3. **Map-Reduce** — 并行处理后聚合
4. **Human-in-the-loop** — 人机交互审批流程
5. **Subgraph** — 子图嵌套模式

### 5.2 双 API 风格对比图

展示图式 API（StateGraph）和函数式 API（@entrypoint + @task）实现相同功能的对比。

---

## 第六部分：部署架构图

### 6.1 生产部署架构

展示 LangGraph 在生产环境中的部署架构：

```
客户端 (Web/Mobile/API)
  ↓ REST API
LangGraph Server (langgraph-cli / LangSmith Deployment)
  ↓
LangGraph 执行引擎
  ├── PostgreSQL (Checkpoint 持久化)
  ├── Redis (缓存)
  ├── LLM Provider (OpenAI/Anthropic/...)
  └── LangSmith (可观测性)
```

---

## 输出质量要求

1. **所有图表使用 Mermaid 语法** — 确保可直接在 Markdown 中渲染
2. **标注关键数据流方向** — 使用箭头和标签说明数据流向
3. **区分同步/异步路径** — 在序列图中标注同步和异步调用
4. **标注性能关键路径** — 用颜色或注释标注性能热点
5. **保持一致的抽象层次** — 每张图聚焦于一个抽象层次
6. **提供图表说明文字** — 每张图后附带 2-3 句说明文字
