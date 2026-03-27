"""LangGraph 图构建 API 模块。

本模块是 LangGraph 图构建功能的主入口，导出了构建有状态图所需的所有核心组件。

核心组件:
    - `StateGraph`: 状态图构建器，用于定义节点、边和条件路由。
    - `START` / `END`: 图的虚拟起始/结束节点常量。
    - `add_messages`: 消息列表的归约函数（reducer），支持按 ID 合并和删除。
    - `MessagesState`: 预定义的消息状态 schema，包含 `messages` 字段。
    - `MessageGraph`: 已弃用，请使用带 `messages` 键的 `StateGraph` 替代。

Example:
    ```python
    from langgraph.graph import StateGraph, START, END, MessagesState

    graph = StateGraph(MessagesState)
    graph.add_node("chatbot", chatbot_func)
    graph.add_edge(START, "chatbot")
    graph.add_edge("chatbot", END)
    app = graph.compile()
    ```
"""

from langgraph.constants import END, START
from langgraph.graph.message import MessageGraph, MessagesState, add_messages
from langgraph.graph.state import StateGraph

__all__ = (
    "END",
    "START",
    "StateGraph",
    "add_messages",
    "MessagesState",
    "MessageGraph",
)
