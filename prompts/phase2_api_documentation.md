# Phase 2: 接口文档生成 Prompt

## 角色定义

你是一位精通技术文档写作的高级 API 文档工程师。你正在为 **LangGraph** 框架生成专业的接口文档。

LangGraph 是一个用于构建有状态、多参与者 LLM Agent 应用的低级编排框架（v1.1.3），基于 Pregel 计算模型，支持持久化执行、人机交互和流式输出。

## 文档结构规范

每个公开 API 的文档应包含以下部分：

```markdown
### `API名称`

**模块路径**: `from langgraph.xxx import API名称`

**描述**: 一段清晰的功能描述，说明该 API 的用途、适用场景和核心行为。

**签名**:
\```python
def/class API名称(参数列表) -> 返回类型
\```

**参数**:
| 参数名 | 类型 | 必选 | 默认值 | 描述 |
|--------|------|------|--------|------|
| param1 | Type | 是   | -      | 描述 |

**返回值**:
| 类型 | 描述 |
|------|------|
| Type | 描述 |

**异常**:
| 异常类型 | 触发条件 |
|----------|----------|
| Error    | 条件描述 |

**使用示例**:

基础用法:
\```python
# 示例代码
\```

进阶用法:
\```python
# 示例代码
\```

**注意事项**:
- 重要限制或注意点

**相关 API**: `相关API1`, `相关API2`

**版本历史**:
- v0.2.24: 新增
- v0.6.0: 变更描述
```

## 需要生成文档的公开 API 清单

### 一、图构建 API

#### 1. `StateGraph` 类
- 模块: `langgraph.graph`
- 核心方法: `__init__`, `add_node`, `add_edge`, `add_conditional_edges`, `set_entry_point`, `set_finish_point`, `compile`
- 重点说明: state_schema 的定义方式（TypedDict + Annotated reducer）、context_schema 的用法

#### 2. `CompiledStateGraph` 类
- 模块: `langgraph.graph.state`
- 核心方法: `invoke`, `ainvoke`, `stream`, `astream`, `get_state`, `update_state`, `get_state_history`
- 重点说明: stream_mode 的各种模式、interrupt_before/after 的用法

#### 3. `add_messages` 函数
- 模块: `langgraph.graph`
- 重点说明: 作为 reducer 的用法、消息合并逻辑、format 参数

#### 4. `MessagesState` 类型
- 模块: `langgraph.graph`
- 重点说明: 预定义的消息状态 schema

### 二、函数式 API

#### 5. `@entrypoint` 装饰器
- 模块: `langgraph.func`
- 重点说明: 函数签名要求、injectable 参数（config, previous, runtime）、entrypoint.final 的用法

#### 6. `@task` 装饰器
- 模块: `langgraph.func`
- 重点说明: 只能在 entrypoint 或 StateGraph 内调用、返回 Future、并行执行

### 三、类型系统

#### 7. `Command` 类
- 模块: `langgraph.types`
- 重点说明: graph/update/resume/goto 参数、跨图通信（Command.PARENT）

#### 8. `Send` 类
- 模块: `langgraph.types`
- 重点说明: 动态路由、map-reduce 模式

#### 9. `interrupt()` 函数
- 模块: `langgraph.types`
- 重点说明: 人机交互工作流、需要 checkpointer、resume 机制

#### 10. `RetryPolicy` / `CachePolicy`
- 模块: `langgraph.types`
- 重点说明: 重试策略配置、缓存策略配置

#### 11. `StreamMode` 类型
- 模块: `langgraph.types`
- 重点说明: 7种流模式的区别和适用场景

#### 12. `Interrupt` / `StateSnapshot` / `PregelTask`
- 模块: `langgraph.types`
- 重点说明: 中断信息、状态快照、任务信息

### 四、持久化 API

#### 13. `BaseCheckpointSaver` 基类
- 模块: `langgraph.checkpoint.base`
- 核心方法: `get_tuple`, `list`, `put`, `put_writes` 及其异步版本
- 重点说明: thread_id 的作用、自定义实现指南

#### 14. `InMemorySaver`
- 模块: `langgraph.checkpoint.memory`
- 重点说明: 开发/测试用途、非生产环境

### 五、预构建组件

#### 15. `create_react_agent` 函数
- 模块: `langgraph.prebuilt`
- 重点说明: ReAct 模式 Agent 的快速创建、工具绑定、系统提示

#### 16. `ToolNode` 类
- 模块: `langgraph.prebuilt`
- 重点说明: 工具执行节点、InjectedState/InjectedStore

#### 17. `tools_condition` 函数
- 模块: `langgraph.prebuilt`
- 重点说明: 条件路由到工具节点或结束

### 六、运行时 API

#### 18. `Runtime` 类
- 模块: `langgraph.runtime`
- 重点说明: context/store/stream_writer/previous/execution_info

#### 19. `get_config()` / `get_store()` / `get_stream_writer()`
- 模块: `langgraph.config`
- 重点说明: 从节点内部访问运行时信息

### 七、Store API

#### 20. `BaseStore` 基类
- 模块: `langgraph.store.base`
- 核心方法: `get`, `put`, `search`, `delete`, `list_namespaces`
- 重点说明: 长期记忆存储、语义搜索支持

### 八、常量

#### 21. `START` / `END`
- 模块: `langgraph.constants`
- 重点说明: 图的虚拟起始/结束节点

## 文档质量要求

1. **示例必须可运行** — 所有代码示例必须是完整的、可直接运行的
2. **覆盖常见用例** — 每个 API 至少提供基础用法和一个进阶用法示例
3. **说明边界情况** — 标注参数的有效范围、类型限制
4. **版本兼容性** — 标注 API 的引入版本和重大变更
5. **交叉引用** — 在相关 API 之间建立链接
6. **中英文术语对照** — 首次出现的专业术语提供英文原文
