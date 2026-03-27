"""LangGraph 异常类型定义模块。

本模块定义了 LangGraph 框架中所有公开的异常类型。这些异常分为以下几类：

执行错误:
    - `GraphRecursionError`: 图执行超过最大步数限制（防止无限循环）。
    - `InvalidUpdateError`: 节点返回了无效的状态更新。
    - `EmptyInputError`: 图接收到空输入。
    - `TaskNotFound`: 分布式模式下找不到任务。

控制流异常（内部使用）:
    - `GraphBubbleUp`: 控制流异常基类，用于在图层次间传递信号。
    - `GraphInterrupt`: 图中断异常，由 `interrupt()` 触发。
    - `ParentCommand`: 子图向父图发送 `Command` 的异常。

错误码:
    - `ErrorCode`: 枚举类，定义所有错误码，用于链接到文档排查指南。
"""

from __future__ import annotations

from collections.abc import Sequence
from enum import Enum
from typing import Any
from warnings import warn

# EmptyChannelError is re-exported from langgraph.channels.base
from langgraph.checkpoint.base import EmptyChannelError  # noqa: F401
from typing_extensions import deprecated

from langgraph.types import Command, Interrupt
from langgraph.warnings import LangGraphDeprecatedSinceV10

__all__ = (
    "EmptyChannelError",
    "ErrorCode",
    "GraphRecursionError",
    "InvalidUpdateError",
    "GraphBubbleUp",
    "GraphInterrupt",
    "NodeInterrupt",
    "ParentCommand",
    "EmptyInputError",
    "TaskNotFound",
)


class ErrorCode(Enum):
    """LangGraph 错误码枚举。

    每个错误码对应一个在线排查指南，通过 `create_error_message()` 函数
    自动生成包含排查链接的错误消息。
    """
    GRAPH_RECURSION_LIMIT = "GRAPH_RECURSION_LIMIT"
    INVALID_CONCURRENT_GRAPH_UPDATE = "INVALID_CONCURRENT_GRAPH_UPDATE"
    INVALID_GRAPH_NODE_RETURN_VALUE = "INVALID_GRAPH_NODE_RETURN_VALUE"
    MULTIPLE_SUBGRAPHS = "MULTIPLE_SUBGRAPHS"
    INVALID_CHAT_HISTORY = "INVALID_CHAT_HISTORY"


def create_error_message(*, message: str, error_code: ErrorCode) -> str:
    """创建带有排查指南链接的错误消息。

    Args:
        message: 原始错误消息。
        error_code: 错误码枚举值，用于生成对应的文档链接。

    Returns:
        包含原始消息和排查指南 URL 的格式化字符串。
    """
    return (
        f"{message}\n"
        "For troubleshooting, visit: https://docs.langchain.com/oss/python/langgraph/"
        f"errors/{error_code.value}"
    )


class GraphRecursionError(RecursionError):
    """Raised when the graph has exhausted the maximum number of steps.

    This prevents infinite loops. To increase the maximum number of steps,
    run your graph with a config specifying a higher `recursion_limit`.

    Troubleshooting guides:

    - [`GRAPH_RECURSION_LIMIT`](https://docs.langchain.com/oss/python/langgraph/GRAPH_RECURSION_LIMIT)

    Examples:

        graph = builder.compile()
        graph.invoke(
            {"messages": [("user", "Hello, world!")]},
            # The config is the second positional argument
            {"recursion_limit": 1000},
        )
    """

    pass


class InvalidUpdateError(Exception):
    """Raised when attempting to update a channel with an invalid set of updates.

    Troubleshooting guides:

    - [`INVALID_CONCURRENT_GRAPH_UPDATE`](https://docs.langchain.com/oss/python/langgraph/INVALID_CONCURRENT_GRAPH_UPDATE)
    - [`INVALID_GRAPH_NODE_RETURN_VALUE`](https://docs.langchain.com/oss/python/langgraph/INVALID_GRAPH_NODE_RETURN_VALUE)
    """

    pass


class GraphBubbleUp(Exception):
    """[内部] 控制流异常基类，用于在图层次间向上传递信号。

    这不是真正的错误，而是一种控制流机制。子类包括：
    - `GraphInterrupt`: 图中断（由 `interrupt()` 触发）
    - `ParentCommand`: 子图向父图发送命令（由 `Command(graph=Command.PARENT)` 触发）

    Note:
        此异常不会直接暴露给用户，而是由 Pregel 执行引擎内部捕获和处理。
    """


class GraphInterrupt(GraphBubbleUp):
    """[内部] 图中断异常，由 `interrupt()` 函数触发。

    当节点内部调用 `interrupt(value)` 时，会抛出此异常以暂停图的执行。
    Pregel 执行引擎会捕获此异常，保存当前状态到 Checkpoint，
    并将中断信息返回给客户端。

    客户端可以通过 `Command(resume=value)` 恢复执行。

    Note:
        此异常不会直接暴露给用户。在流式输出中，中断信息会以
        ``{"__interrupt__": (Interrupt(...),)}`` 的形式返回。

    Args:
        interrupts: 中断信息列表，每个元素是一个 `Interrupt` 对象。
    """

    def __init__(self, interrupts: Sequence[Interrupt] = ()) -> None:
        super().__init__(interrupts)


@deprecated(
    "NodeInterrupt is deprecated. Please use [`interrupt`][langgraph.types.interrupt] instead.",
    category=None,
)
class NodeInterrupt(GraphInterrupt):
    """已弃用。节点中断异常，请使用 `interrupt()` 函数替代。

    .. deprecated:: 1.0.0
        请使用 `langgraph.types.interrupt` 函数替代。
    """

    def __init__(self, value: Any, id: str | None = None) -> None:
        warn(
            "NodeInterrupt is deprecated. Please use `langgraph.types.interrupt` instead.",
            LangGraphDeprecatedSinceV10,
            stacklevel=2,
        )
        if id is None:
            super().__init__([Interrupt(value=value)])
        else:
            super().__init__([Interrupt(value=value, id=id)])


class ParentCommand(GraphBubbleUp):
    """[内部] 子图向父图发送 Command 的异常。

    当子图节点返回 ``Command(graph=Command.PARENT, ...)`` 时，
    框架会抛出此异常，使命令从子图“冒泡”到父图。
    父图捕获后会应用状态更新并执行导航。

    Attributes:
        args: 包含单个 `Command` 对象的元组。
    """

    def __init__(self, command: Command) -> None:
        super().__init__(command)


class EmptyInputError(Exception):
    """图接收到空输入时抛出。

    当调用 `invoke()` 或 `stream()` 时传入空输入（如空字典、None），
    且图无法从中提取有效的初始状态时抛出。
    """

    pass


class TaskNotFound(Exception):
    """分布式模式下找不到指定任务时抛出。

    在分布式执行环境中，当执行器无法找到与给定 ID 匹配的任务时抛出。
    这通常表示任务已被其他执行器领取或已过期。
    """

    pass
