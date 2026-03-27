# LangGraph API 接口文档

> 版本: v1.1.3 | 最后更新: 2026-03-27

## 目录

- [一、图构建 API](#一图构建-api)
- [二、函数式 API](#二函数式-api)
- [三、类型系统](#三类型系统)
- [四、持久化 API](#四持久化-api)
- [五、预构建组件](#五预构建组件)
- [六、运行时 API](#六运行时-api)
- [七、常量](#七常量)

---

## 一、图构建 API

### 1. `StateGraph`

**模块路径**: `from langgraph.graph import StateGraph`

**描述**: 状态图构建器。创建一个图，其中节点通过读写共享状态进行通信。每个节点的签名为 `State -> Partial<State>`，即接收完整状态，返回部分更新。状态的每个字段可以通过 `Annotated[type, reducer]` 注解指定归约函数（reducer），用于聚合来自多个节点的更新。

> ⚠️ `StateGraph` 是构建器类，不能直接执行。必须先调用 `.compile()` 获得可执行的 `CompiledStateGraph`。

**签名**:
```python
class StateGraph(Generic[StateT, ContextT, InputT, OutputT]):
    def __init__(
        self,
        state_schema: type[StateT] | None = None,
        context_schema: type[ContextT] | None = None,
        input_schema: type[InputT] | None = None,
        output_schema: type[OutputT] | None = None,
    ) -> None: ...
```

**参数**:
| 参数名 | 类型 | 必选 | 默认值 | 描述 |
|--------|------|------|--------|------|
| state_schema | `type` | 是 | - | 状态 schema 类（通常是 `TypedDict`），定义图的共享状态结构 |
| context_schema | `type` | 否 | `None` | 运行时上下文 schema，用于传递不可变的运行时依赖（如 `user_id`、`db_conn`） |
| input_schema | `type` | 否 | `None` | 输入 schema，默认与 `state_schema` 相同 |
| output_schema | `type` | 否 | `None` | 输出 schema，默认与 `state_schema` 相同 |

**核心方法**:

#### `add_node(node, action, *, retry_policy, cache_policy, metadata)`

添加一个节点到图中。

| 参数名 | 类型 | 必选 | 描述 |
|--------|------|------|------|
| node | `str` | 是 | 节点名称（唯一标识） |
| action | `Callable \| Runnable` | 是 | 节点函数，签名为 `(state) -> dict` 或 `(state, config) -> dict` |
| retry_policy | `RetryPolicy` | 否 | 重试策略 |
| cache_policy | `CachePolicy` | 否 | 缓存策略 |

#### `add_edge(start_key, end_key)`

添加一条从 `start_key` 到 `end_key` 的确定性边。

#### `add_conditional_edges(source, path, path_map, then)`

添加条件边。`path` 函数根据当前状态返回下一个节点的名称。

| 参数名 | 类型 | 必选 | 描述 |
|--------|------|------|------|
| source | `str` | 是 | 源节点名称 |
| path | `Callable` | 是 | 路由函数，接收 state 返回节点名或 `Send` 列表 |
| path_map | `dict` | 否 | 路由函数返回值到节点名的映射 |
| then | `str` | 否 | 条件边执行后的下一个节点 |

#### `compile(checkpointer, store, cache, interrupt_before, interrupt_after)`

编译图为可执行的 `CompiledStateGraph`（即 `Pregel` 实例）。

| 参数名 | 类型 | 必选 | 描述 |
|--------|------|------|------|
| checkpointer | `BaseCheckpointSaver \| bool \| None` | 否 | 检查点保存器，启用持久化执行 |
| store | `BaseStore` | 否 | 通用键值存储，用于长期记忆 |
| cache | `BaseCache` | 否 | 缓存后端 |
| interrupt_before | `list[str] \| All` | 否 | 在指定节点执行前中断 |
| interrupt_after | `list[str] \| All` | 否 | 在指定节点执行后中断 |

**使用示例**:

基础用法 — 简单的两节点图:
```python
from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph import StateGraph, START, END
import operator


class State(TypedDict):
    count: int
    items: Annotated[list[str], operator.add]


def node_a(state: State) -> dict:
    return {"count": state["count"] + 1, "items": ["from_a"]}


def node_b(state: State) -> dict:
    return {"count": state["count"] * 2, "items": ["from_b"]}


graph = StateGraph(State)
graph.add_node("a", node_a)
graph.add_node("b", node_b)
graph.add_edge(START, "a")
graph.add_edge("a", "b")
graph.add_edge("b", END)

app = graph.compile()
result = app.invoke({"count": 0, "items": []})
# {'count': 2, 'items': ['from_a', 'from_b']}
```

进阶用法 — 条件路由 + 持久化:
```python
from langgraph.checkpoint.memory import InMemorySaver


def router(state: State) -> str:
    if state["count"] > 5:
        return "end"
    return "continue"


graph = StateGraph(State)
graph.add_node("increment", node_a)
graph.add_conditional_edges("increment", router, {
    "continue": "increment",
    "end": END,
})
graph.add_edge(START, "increment")

app = graph.compile(checkpointer=InMemorySaver())
config = {"configurable": {"thread_id": "my-thread"}}
result = app.invoke({"count": 0, "items": []}, config)
```

**相关 API**: `CompiledStateGraph`, `START`, `END`, `add_messages`, `MessagesState`

---

### 2. `CompiledStateGraph` (执行方法)

**模块路径**: 通过 `StateGraph.compile()` 获得

**描述**: 编译后的状态图，是 `Pregel` 的子类。提供 `invoke()`、`stream()` 等执行方法。

#### `invoke(input, config, *, context, interrupt_before, interrupt_after)`

同步执行图，返回最终输出。

```python
def invoke(
    self,
    input: InputT | Command | None,
    config: RunnableConfig | None = None,
    *,
    context: ContextT | None = None,
    interrupt_before: All | Sequence[str] | None = None,
    interrupt_after: All | Sequence[str] | None = None,
) -> dict[str, Any] | Any
```

| 参数名 | 类型 | 必选 | 描述 |
|--------|------|------|------|
| input | `dict \| Command \| None` | 是 | 输入数据，或 `Command` 用于恢复中断 |
| config | `RunnableConfig` | 否 | 运行配置，包含 `thread_id`、`recursion_limit` 等 |
| context | `ContextT` | 否 | 运行时上下文数据 |
| interrupt_before | `list[str] \| All` | 否 | 在指定节点前中断 |
| interrupt_after | `list[str] \| All` | 否 | 在指定节点后中断 |

#### `stream(input, config, *, stream_mode, context, interrupt_before, interrupt_after, subgraphs)`

流式执行图，逐步产出结果。

```python
def stream(
    self,
    input: InputT | Command | None,
    config: RunnableConfig | None = None,
    *,
    stream_mode: StreamMode | list[StreamMode] | None = None,
    context: ContextT | None = None,
    interrupt_before: All | Sequence[str] | None = None,
    interrupt_after: All | Sequence[str] | None = None,
    subgraphs: bool = False,
) -> Iterator[dict[str, Any] | Any]
```

| 参数名 | 类型 | 必选 | 描述 |
|--------|------|------|------|
| stream_mode | `StreamMode \| list[StreamMode]` | 否 | 流式输出模式，支持 7 种模式 |
| subgraphs | `bool` | 否 | 是否包含子图的流式输出 |

**stream_mode 详解**:

| 模式 | 描述 | 输出格式 |
|------|------|----------|
| `"values"` | 每步后输出完整状态 | `State` |
| `"updates"` | 每步后输出节点更新（默认） | `{node_name: update_dict}` |
| `"messages"` | LLM 逐 token 输出 | `(BaseMessage, metadata)` |
| `"custom"` | 通过 `StreamWriter` 自定义输出 | `Any` |
| `"checkpoints"` | 检查点创建事件 | `CheckpointPayload` |
| `"tasks"` | 任务开始/结束事件 | `TaskPayload \| TaskResultPayload` |
| `"debug"` | 调试模式（checkpoints + tasks） | `DebugPayload` |

#### `get_state(config, *, subgraphs)`

获取图的当前状态快照。

```python
def get_state(
    self,
    config: RunnableConfig,
    *,
    subgraphs: bool = False,
) -> StateSnapshot
```

#### `update_state(config, values, as_node)`

手动更新图的状态。

```python
def update_state(
    self,
    config: RunnableConfig,
    values: dict[str, Any] | Any | None,
    as_node: str | None = None,
) -> RunnableConfig
```

#### `get_state_history(config, *, filter, before, limit)`

获取状态历史记录，支持时间旅行调试。

**使用示例**:

流式输出:
```python
for chunk in app.stream({"count": 0, "items": []}, stream_mode="updates"):
    print(chunk)
# {'a': {'count': 1, 'items': ['from_a']}}
# {'b': {'count': 2, 'items': ['from_b']}}
```

多种流模式同时使用:
```python
for chunk in app.stream(input, stream_mode=["values", "updates"]):
    print(chunk)
```

---

### 3. `add_messages`

**模块路径**: `from langgraph.graph import add_messages`

**描述**: 消息列表的归约函数（reducer）。将新消息合并到现有消息列表中，支持按 ID 更新和删除消息。通常与 `Annotated[list, add_messages]` 一起使用来定义消息状态字段。

**签名**:
```python
def add_messages(
    left: Messages,
    right: Messages,
    *,
    format: Literal["langchain-openai"] | None = None,
) -> Messages
```

**参数**:
| 参数名 | 类型 | 必选 | 描述 |
|--------|------|------|------|
| left | `Messages` | 是 | 现有消息列表 |
| right | `Messages` | 是 | 要合并的新消息 |
| format | `str \| None` | 否 | 输出格式，`"langchain-openai"` 转换为 OpenAI 格式 |

**合并规则**:
1. 新消息 ID 不存在 → 追加到列表末尾
2. 新消息 ID 已存在 → 替换对应消息
3. `RemoveMessage` → 删除指定 ID 的消息
4. `RemoveMessage(id="__remove_all__")` → 清空所有消息

**使用示例**:
```python
from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph import add_messages


class State(TypedDict):
    messages: Annotated[list, add_messages]
```

---

### 4. `MessagesState`

**模块路径**: `from langgraph.graph import MessagesState`

**描述**: 预定义的状态 schema，包含一个使用 `add_messages` 作为 reducer 的 `messages` 字段。等价于手动定义 `Annotated[list[AnyMessage], add_messages]`。

**签名**:
```python
class MessagesState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
```

**使用示例**:
```python
from langgraph.graph import StateGraph, MessagesState, START, END


def chatbot(state: MessagesState) -> dict:
    return {"messages": [("assistant", "Hello!")]}


graph = StateGraph(MessagesState)
graph.add_node("chatbot", chatbot)
graph.add_edge(START, "chatbot")
graph.add_edge("chatbot", END)
app = graph.compile()

result = app.invoke({"messages": [("user", "Hi")]})
```

---

## 二、函数式 API

### 5. `@entrypoint`

**模块路径**: `from langgraph.func import entrypoint`

**描述**: 将普通函数转换为 LangGraph 工作流的装饰器。被装饰的函数必须接受**单个参数**作为输入。支持通过参数注入访问 `config`、`previous`（上次返回值）和 `runtime`（运行时上下文）。

**签名**:
```python
class entrypoint(Generic[ContextT]):
    def __init__(
        self,
        checkpointer: BaseCheckpointSaver | None = None,
        store: BaseStore | None = None,
        cache: BaseCache | None = None,
        context_schema: type[ContextT] | None = None,
        cache_policy: CachePolicy | None = None,
        retry_policy: RetryPolicy | Sequence[RetryPolicy] | None = None,
    ) -> None: ...

    def __call__(self, func: Callable[..., Any]) -> Pregel: ...
```

**可注入参数**:
| 参数名 | 类型 | 描述 |
|--------|------|------|
| `config` | `RunnableConfig` | 运行时配置 |
| `previous` | `Any` | 上次在同一 thread 上的返回值（需要 checkpointer） |
| `runtime` | `Runtime` | 运行时对象，包含 context、store、stream_writer 等 |

**使用示例**:

基础用法:
```python
from langgraph.func import entrypoint, task
from langgraph.checkpoint.memory import InMemorySaver


@task
def add_one(x: int) -> int:
    return x + 1


@entrypoint(checkpointer=InMemorySaver())
def my_workflow(numbers: list[int]) -> list[int]:
    futures = [add_one(n) for n in numbers]
    return [f.result() for f in futures]


config = {"configurable": {"thread_id": "t1"}}
result = my_workflow.invoke([1, 2, 3], config)
# [2, 3, 4]
```

使用 `entrypoint.final` 分离返回值和保存值:
```python
from typing import Any


@entrypoint(checkpointer=InMemorySaver())
def counter(
    increment: int,
    *,
    previous: Any = None,
) -> entrypoint.final[int, int]:
    current = (previous or 0) + increment
    # 返回 current 给调用者，保存 current 到 checkpoint
    return entrypoint.final(value=current, save=current)


config = {"configurable": {"thread_id": "t1"}}
counter.invoke(5, config)   # 5
counter.invoke(3, config)   # 8
counter.invoke(2, config)   # 10
```

**相关 API**: `@task`, `entrypoint.final`, `Runtime`

---

### 6. `@task`

**模块路径**: `from langgraph.func import task`

**描述**: 定义一个 LangGraph 任务。任务只能在 `@entrypoint` 或 `StateGraph` 内部调用。调用任务返回一个 `Future` 对象，通过 `.result()` 获取结果。多个任务可以并行执行。

**签名**:
```python
def task(
    __func_or_none__: Callable | None = None,
    *,
    name: str | None = None,
    retry_policy: RetryPolicy | Sequence[RetryPolicy] | None = None,
    cache_policy: CachePolicy | None = None,
) -> _TaskFunction | Callable
```

**参数**:
| 参数名 | 类型 | 必选 | 描述 |
|--------|------|------|------|
| name | `str` | 否 | 任务名称，默认使用函数名 |
| retry_policy | `RetryPolicy` | 否 | 重试策略 |
| cache_policy | `CachePolicy` | 否 | 缓存策略 |

**使用示例**:

并行执行:
```python
@task
def fetch_data(url: str) -> dict:
    # 模拟网络请求
    return {"url": url, "data": "..."}


@entrypoint()
def pipeline(urls: list[str]) -> list[dict]:
    # 所有任务并行执行
    futures = [fetch_data(url) for url in urls]
    return [f.result() for f in futures]
```

带重试和缓存:
```python
from langgraph.types import RetryPolicy, CachePolicy


@task(
    retry_policy=RetryPolicy(max_attempts=3, initial_interval=1.0),
    cache_policy=CachePolicy(ttl=3600),
)
def expensive_computation(data: str) -> str:
    return f"processed: {data}"
```

**注意事项**:
- 任务函数的输入和输出必须可序列化（当启用 checkpointer 时）
- 任务只能在 `@entrypoint` 或 `StateGraph` 节点内部调用
- 调用任务返回 `SyncAsyncFuture`，需要 `.result()` 获取值

**相关 API**: `@entrypoint`, `RetryPolicy`, `CachePolicy`

---

## 三、类型系统

### 7. `Command`

**模块路径**: `from langgraph.types import Command`

**描述**: 控制图执行流程的命令原语。可以同时更新状态、恢复中断和导航到指定节点。支持跨图通信（通过 `Command.PARENT`）。

**签名**:
```python
@dataclass(kw_only=True, slots=True, frozen=True)
class Command(Generic[N]):
    graph: str | None = None
    update: Any | None = None
    resume: dict[str, Any] | Any | None = None
    goto: Send | Sequence[Send | N] | N = ()
```

**参数**:
| 参数名 | 类型 | 描述 |
|--------|------|------|
| graph | `str \| None` | 目标图。`None` = 当前图，`Command.PARENT` = 父图 |
| update | `Any` | 要应用到图状态的更新 |
| resume | `Any` | 用于恢复 `interrupt()` 的值 |
| goto | `str \| Send \| Sequence` | 导航到指定节点或发送 `Send` |

**使用示例**:

恢复中断:
```python
# 恢复中断并提供值
for chunk in graph.stream(Command(resume="user input"), config):
    print(chunk)
```

在节点内导航:
```python
def my_node(state: State) -> Command:
    if state["should_skip"]:
        return Command(goto="final_node", update={"skipped": True})
    return Command(goto="next_node")
```

跨图通信:
```python
def subgraph_node(state: SubState) -> Command:
    return Command(
        graph=Command.PARENT,
        update={"result": "from subgraph"},
        goto="parent_next_node",
    )
```

**相关 API**: `interrupt()`, `Send`, `StateGraph`

---

### 8. `Send`

**模块路径**: `from langgraph.types import Send`

**描述**: 向图中的指定节点发送消息/状态的原语。用于在条件边中动态创建多个任务实例，实现 map-reduce 模式。发送的状态可以与图的核心状态不同。

**签名**:
```python
class Send:
    node: str  # 目标节点名称
    arg: Any   # 发送的状态/数据

    def __init__(self, node: str, arg: Any) -> None: ...
```

**使用示例**:

Map-Reduce 模式:
```python
from typing import Annotated
from typing_extensions import TypedDict
from langgraph.types import Send
from langgraph.graph import StateGraph, START, END
import operator


class OverallState(TypedDict):
    subjects: list[str]
    jokes: Annotated[list[str], operator.add]


def scatter(state: OverallState):
    """将每个主题分发到独立的 worker 节点"""
    return [Send("generate_joke", {"subject": s}) for s in state["subjects"]]


def generate_joke(state: dict) -> dict:
    return {"jokes": [f"Joke about {state['subject']}"]}


graph = StateGraph(OverallState)
graph.add_node("generate_joke", generate_joke)
graph.add_conditional_edges(START, scatter)
graph.add_edge("generate_joke", END)
app = graph.compile()

result = app.invoke({"subjects": ["cats", "dogs", "birds"]})
# {'subjects': [...], 'jokes': ['Joke about cats', 'Joke about dogs', 'Joke about birds']}
```

**相关 API**: `Command`, `StateGraph.add_conditional_edges()`

---

### 9. `interrupt()`

**模块路径**: `from langgraph.types import interrupt`

**描述**: 在节点内部中断图的执行，将一个值发送给客户端以请求人工输入。第一次调用时抛出 `GraphInterrupt` 异常；恢复后重新执行节点时，返回 `Command(resume=...)` 中提供的值。

> ⚠️ 使用 `interrupt()` 必须启用 checkpointer。

**签名**:
```python
def interrupt(value: Any) -> Any
```

**参数**:
| 参数名 | 类型 | 描述 |
|--------|------|------|
| value | `Any` | 发送给客户端的值（如问题、表单、确认请求等） |

**返回值**: 恢复时返回客户端通过 `Command(resume=...)` 提供的值。

**使用示例**:
```python
from langgraph.types import interrupt, Command
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph, START
from typing_extensions import TypedDict
import uuid


class State(TypedDict):
    question: str
    answer: str


def ask_human(state: State) -> dict:
    # 第一次执行：抛出 GraphInterrupt，暂停执行
    # 恢复后：返回用户提供的答案
    answer = interrupt({"question": state["question"], "options": ["yes", "no"]})
    return {"answer": answer}


graph = StateGraph(State)
graph.add_node("ask", ask_human)
graph.add_edge(START, "ask")
app = graph.compile(checkpointer=InMemorySaver())

config = {"configurable": {"thread_id": str(uuid.uuid4())}}

# 第一次调用 — 触发中断
for chunk in app.stream({"question": "Continue?", "answer": ""}, config):
    print(chunk)
# {'__interrupt__': (Interrupt(value={'question': 'Continue?', 'options': ['yes', 'no']}, id='...'),)}

# 恢复 — 提供答案
for chunk in app.stream(Command(resume="yes"), config):
    print(chunk)
# {'ask': {'answer': 'yes'}}
```

**注意事项**:
- 恢复时节点会**从头重新执行**，`interrupt()` 通过索引匹配 resume 值
- 一个节点中可以有多个 `interrupt()` 调用，按顺序匹配
- 必须启用 checkpointer 才能使用

**相关 API**: `Command`, `Interrupt`, `BaseCheckpointSaver`

---

### 10. `RetryPolicy` / `CachePolicy`

**模块路径**: `from langgraph.types import RetryPolicy, CachePolicy`

#### `RetryPolicy`

**描述**: 节点重试策略配置。当节点执行失败时，按照指定策略自动重试。

```python
class RetryPolicy(NamedTuple):
    initial_interval: float = 0.5      # 首次重试等待时间（秒）
    backoff_factor: float = 2.0        # 退避因子
    max_interval: float = 128.0        # 最大等待时间（秒）
    max_attempts: int = 3              # 最大尝试次数（含首次）
    jitter: bool = True                # 是否添加随机抖动
    retry_on: type[Exception] | ... = default_retry_on  # 触发重试的异常类型
```

#### `CachePolicy`

**描述**: 节点缓存策略配置。缓存节点的执行结果，避免重复计算。

```python
@dataclass
class CachePolicy(Generic[KeyFuncT]):
    key_func: KeyFuncT = default_cache_key  # 缓存键生成函数
    ttl: int | None = None                   # 过期时间（秒），None 表示永不过期
```

---

### 11. `StreamMode`

**模块路径**: `from langgraph.types import StreamMode`

**描述**: 流式输出模式的类型别名。

```python
StreamMode = Literal["values", "updates", "checkpoints", "tasks", "debug", "messages", "custom"]
```

| 模式 | 触发时机 | 输出内容 | 适用场景 |
|------|----------|----------|----------|
| `"values"` | 每步完成后 | 完整状态 | 监控完整状态变化 |
| `"updates"` | 每步完成后 | `{节点名: 更新}` | 追踪每个节点的输出（默认） |
| `"messages"` | LLM 生成时 | `(消息, 元数据)` | 实时显示 LLM 回复 |
| `"custom"` | 手动触发 | 任意数据 | 自定义进度/中间结果 |
| `"checkpoints"` | 检查点创建时 | 检查点信息 | 调试持久化 |
| `"tasks"` | 任务开始/结束 | 任务信息 | 监控任务执行 |
| `"debug"` | 综合 | checkpoints + tasks | 全面调试 |

---

### 12. `Interrupt` / `StateSnapshot` / `PregelTask`

#### `Interrupt`

**描述**: 中断信息对象，包含中断值和唯一 ID。

```python
@dataclass
class Interrupt:
    value: Any   # 中断携带的值
    id: str      # 中断的唯一标识符
```

#### `StateSnapshot`

**描述**: 图在某一步开始时的状态快照。

```python
class StateSnapshot(NamedTuple):
    values: dict[str, Any] | Any     # 当前状态值
    next: tuple[str, ...]            # 下一步要执行的节点
    config: RunnableConfig           # 获取此快照的配置
    metadata: CheckpointMetadata     # 元数据（step、source 等）
    created_at: str | None           # 创建时间戳
    parent_config: RunnableConfig    # 父检查点配置
    tasks: tuple[PregelTask, ...]    # 此步骤的任务列表
    interrupts: tuple[Interrupt, ...]# 待处理的中断
```

#### `PregelTask`

**描述**: Pregel 执行中的一个任务。

```python
class PregelTask(NamedTuple):
    id: str                              # 任务唯一 ID
    name: str                            # 节点名称
    path: tuple[str | int | tuple, ...]  # 任务路径
    error: Exception | None = None       # 错误信息
    interrupts: tuple[Interrupt, ...] = ()  # 中断列表
    state: None | RunnableConfig | StateSnapshot = None  # 子图状态
    result: Any | None = None            # 任务结果
```

---

## 四、持久化 API

### 13. `BaseCheckpointSaver`

**模块路径**: `from langgraph.checkpoint.base import BaseCheckpointSaver`

**描述**: 检查点保存器的抽象基类。所有自定义检查点实现都应继承此类。检查点使 LangGraph Agent 能够在多次交互中持久化其状态。

> 使用检查点时，必须在 config 中传递 `thread_id`：
> ```python
> config = {"configurable": {"thread_id": "my-thread"}}
> ```

**核心方法**:

| 方法 | 描述 |
|------|------|
| `get_tuple(config)` | 获取检查点元组 |
| `list(config, *, filter, before, limit)` | 列出匹配的检查点 |
| `put(config, checkpoint, metadata, new_versions)` | 存储检查点 |
| `put_writes(config, writes, task_id)` | 存储中间写入 |
| `delete_thread(thread_id)` | 删除线程的所有检查点 |
| `copy_thread(source, target)` | 复制线程 |
| `prune(thread_ids, *, strategy)` | 修剪检查点 |

所有方法都有对应的异步版本（前缀 `a`）。

**自定义实现指南**:
```python
from langgraph.checkpoint.base import BaseCheckpointSaver, CheckpointTuple


class MyCheckpointSaver(BaseCheckpointSaver):
    def get_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        # 实现检查点读取逻辑
        ...

    def put(self, config, checkpoint, metadata, new_versions) -> RunnableConfig:
        # 实现检查点写入逻辑
        ...

    def list(self, config, *, filter=None, before=None, limit=None):
        # 实现检查点列表逻辑
        ...

    def put_writes(self, config, writes, task_id, task_path=""):
        # 实现中间写入逻辑
        ...
```

---

### 14. `InMemorySaver`

**模块路径**: `from langgraph.checkpoint.memory import InMemorySaver`

**描述**: 基于内存的检查点保存器。数据存储在 Python 字典中，进程结束后丢失。**仅用于开发和测试**，生产环境请使用 `PostgresSaver`。

**使用示例**:
```python
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import StateGraph

checkpointer = InMemorySaver()
graph = StateGraph(State)
# ... 添加节点和边 ...
app = graph.compile(checkpointer=checkpointer)

config = {"configurable": {"thread_id": "test-thread"}}
app.invoke(input_data, config)
```

---

## 五、预构建组件

### 15. `create_react_agent`

**模块路径**: `from langgraph.prebuilt import create_react_agent`

**描述**: 快速创建一个 ReAct（Reasoning + Acting）模式的 Agent。Agent 在每一步使用 LLM 决定是调用工具还是直接回答。这是创建工具调用 Agent 的最简方式。

**签名**:
```python
def create_react_agent(
    model: BaseChatModel,
    tools: list[BaseTool | Callable],
    *,
    prompt: str | SystemMessage | None = None,
    checkpointer: BaseCheckpointSaver | None = None,
    store: BaseStore | None = None,
    interrupt_before: list[str] | None = None,
    interrupt_after: list[str] | None = None,
    ...
) -> CompiledStateGraph
```

**使用示例**:
```python
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent


def search(query: str) -> str:
    """搜索互联网"""
    return f"搜索结果: {query}"


model = ChatOpenAI(model="gpt-4o")
agent = create_react_agent(model, [search])

result = agent.invoke({"messages": [("user", "今天天气怎么样?")]})
```

**相关 API**: `ToolNode`, `tools_condition`, `MessagesState`

---

### 16. `ToolNode`

**模块路径**: `from langgraph.prebuilt import ToolNode`

**描述**: 执行工具调用的节点。接收包含工具调用的 AI 消息，执行对应的工具，返回 `ToolMessage`。

**使用示例**:
```python
from langgraph.prebuilt import ToolNode


def calculator(expression: str) -> str:
    """计算数学表达式"""
    return str(eval(expression))


tool_node = ToolNode([calculator])
```

---

### 17. `tools_condition`

**模块路径**: `from langgraph.prebuilt import tools_condition`

**描述**: 条件路由函数。检查最后一条 AI 消息是否包含工具调用，如果有则路由到工具节点，否则路由到 `END`。

**使用示例**:
```python
from langgraph.prebuilt import tools_condition

graph.add_conditional_edges("agent", tools_condition)
# 等价于:
# graph.add_conditional_edges("agent", tools_condition, {"tools": "tools", "__end__": END})
```

---

## 六、运行时 API

### 18. `Runtime`

**模块路径**: `from langgraph.runtime import Runtime`

**描述**: 运行时上下文对象，在图节点和中间件中自动注入。提供对 `context`（上下文）、`store`（存储）、`stream_writer`（流写入器）、`previous`（上次返回值）和 `execution_info`（执行信息）的访问。

**属性**:
| 属性 | 类型 | 描述 |
|------|------|------|
| context | `ContextT` | 运行时上下文（如 user_id、db_conn） |
| store | `BaseStore \| None` | 键值存储 |
| stream_writer | `StreamWriter` | 自定义流写入器 |
| previous | `Any` | 上次返回值（仅函数式 API） |
| execution_info | `ExecutionInfo` | 执行信息（尝试次数、首次尝试时间） |

**使用示例**:
```python
from langgraph.runtime import Runtime
from dataclasses import dataclass


@dataclass
class Context:
    user_id: str


def my_node(state: State, runtime: Runtime[Context]) -> dict:
    user_id = runtime.context.user_id
    if runtime.store:
        data = runtime.store.get(("users",), user_id)
    return {"result": f"Hello, {user_id}"}
```

---

### 19. `get_config()` / `get_store()` / `get_stream_writer()`

**模块路径**: `from langgraph.config import get_config, get_store, get_stream_writer`

**描述**: 从节点内部访问运行时信息的工具函数。可以在任何 `StateGraph` 节点或 `@task` 函数内部调用。

> ⚠️ Python < 3.11 的异步环境中不可用。

**使用示例**:
```python
from langgraph.config import get_store, get_stream_writer


def my_node(state: State) -> dict:
    store = get_store()
    writer = get_stream_writer()

    data = store.get(("namespace",), "key")
    writer({"progress": 50})

    return {"result": data}
```

---

## 七、常量

### 20. `START` / `END`

**模块路径**: `from langgraph.constants import START, END`（或 `from langgraph.graph import START, END`）

**描述**:
- `START` — 图的虚拟起始节点，值为 `"__start__"`。用于定义图的入口边。
- `END` — 图的虚拟结束节点，值为 `"__end__"`。用于定义图的出口边。

**使用示例**:
```python
from langgraph.graph import StateGraph, START, END

graph = StateGraph(State)
graph.add_node("my_node", my_func)
graph.add_edge(START, "my_node")
graph.add_edge("my_node", END)
```

等价于:
```python
graph.set_entry_point("my_node")
graph.set_finish_point("my_node")
```

### 21. `Overwrite`

**模块路径**: `from langgraph.types import Overwrite`

**描述**: 绕过 reducer 直接写入 Channel 的包装类型。当节点返回 `Overwrite(value)` 时，该值会直接替换 Channel 中的现有值，而不经过 reducer 聚合。

**使用示例**:
```python
from langgraph.types import Overwrite


def reset_node(state: State) -> dict:
    # 绕过 operator.add reducer，直接将 messages 设为空列表
    return {"messages": Overwrite(value=[])}
```
