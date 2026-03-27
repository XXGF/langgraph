"""LangGraph 公开常量定义模块。

本模块定义了 LangGraph 图构建和执行过程中使用的核心常量，
包括图的虚拟起始/结束节点标识符和流式输出控制标签。

核心常量:
    START: 图的虚拟起始节点，值为 ``"__start__"``。
    END: 图的虚拟结束节点，值为 ``"__end__"``。
    TAG_NOSTREAM: 禁用流式输出的标签。
    TAG_HIDDEN: 在追踪/流式环境中隐藏节点的标签。

Example:
    ```python
    from langgraph.graph import StateGraph, START, END

    graph = StateGraph(State)
    graph.add_node("my_node", my_func)
    graph.add_edge(START, "my_node")
    graph.add_edge("my_node", END)
    ```
"""

import sys
from typing import Any
from warnings import warn

from langgraph._internal._constants import (
    CONF,
    CONFIG_KEY_CHECKPOINTER,
    TASKS,
)
from langgraph.warnings import LangGraphDeprecatedSinceV10

__all__ = (
    "TAG_NOSTREAM",
    "TAG_HIDDEN",
    "START",
    "END",
    # retained for backwards compatibility (mostly langgraph-api), should be removed in v2 (or earlier)
    "CONF",
    "TASKS",
    "CONFIG_KEY_CHECKPOINTER",
)

# --- 公开常量 ---
# [性能] 使用 sys.intern() 对常量字符串进行驻留（intern），
# 使得字符串比较可以通过指针比较（is）而非逐字符比较（==）完成，
# 在图执行的热路径中（如 Channel 版本检查、节点调度）显著提升性能。
TAG_NOSTREAM = sys.intern("nostream")
"""禁用聊天模型流式输出的标签。

将此标签添加到 LLM 调用的 tags 中，可以阻止该调用的 token
出现在 ``stream_mode="messages"`` 的流式输出中。"""

TAG_HIDDEN = sys.intern("langsmith:hidden")
"""在 LangSmith 追踪和流式环境中隐藏节点/边的标签。

用于隐藏内部实现细节，使追踪输出更加清晰。"""

END = sys.intern("__end__")
"""图的虚拟结束节点。

在图式 Pregel 中表示执行流程的终点。当节点的出边指向 END 时，
表示该节点执行完毕后图的执行结束。值为 ``"__end__"``。"""

START = sys.intern("__start__")
"""图的虚拟起始节点。

在图式 Pregel 中表示执行流程的起点。用户输入通过 START 节点
注入到图中。值为 ``"__start__"``。"""


def __getattr__(name: str) -> Any:
    """模块级 __getattr__，处理已弃用常量的向后兼容导入。

    支持两类弃用导入：
    1. ``Send`` 和 ``Interrupt`` 已迁移到 ``langgraph.types`` 模块。
    2. 内部常量（如 ``CONFIG_KEY_*``）已迁移到 ``langgraph._internal._constants``。

    所有弃用导入都会发出 ``DeprecationWarning``，引导用户使用新的导入路径。
    """
    if name in ["Send", "Interrupt"]:
        warn(
            f"Importing {name} from langgraph.constants is deprecated. "
            f"Please use 'from langgraph.types import {name}' instead.",
            LangGraphDeprecatedSinceV10,
            stacklevel=2,
        )

        from importlib import import_module

        module = import_module("langgraph.types")
        return getattr(module, name)

    try:
        from importlib import import_module

        private_constants = import_module("langgraph._internal._constants")
        attr = getattr(private_constants, name)
        warn(
            f"Importing {name} from langgraph.constants is deprecated. "
            f"This constant is now private and should not be used directly. "
            "Please let the LangGraph team know if you need this value.",
            LangGraphDeprecatedSinceV10,
            stacklevel=2,
        )
        return attr
    except AttributeError:
        pass

    raise AttributeError(f"module has no attribute '{name}'")
