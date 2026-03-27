"""LangGraph Channel 基类模块。

本模块定义了 `BaseChannel` 抽象基类，它是 LangGraph 状态管理的核心抽象。

Channel 是节点间通信的媒介。当用户定义 `State(TypedDict)` 时，每个字段
会被映射为一个 Channel：
- 普通字段 → `LastValue`（保留最后值）
- `Annotated[type, reducer]` 字段 → `BinaryOperatorAggregate`（使用 reducer 聚合）

Channel 的生命周期:
    1. 初始化: 通过 `__init__()` 或 `from_checkpoint()` 创建。
    2. 更新: 通过 `update(values)` 接收节点的写入。
    3. 读取: 通过 `get()` 获取当前值，传递给下一个节点。
    4. 持久化: 通过 `checkpoint()` 序列化状态。
    5. 恢复: 通过 `from_checkpoint()` 反序列化状态。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import Any, Generic, TypeVar

from typing_extensions import Self

from langgraph._internal._typing import MISSING
from langgraph.errors import EmptyChannelError

Value = TypeVar("Value")
Update = TypeVar("Update")
Checkpoint = TypeVar("Checkpoint")

__all__ = ("BaseChannel",)


class BaseChannel(Generic[Value, Update, Checkpoint], ABC):
    """Channel 抽象基类。

    所有 Channel 实现都必须继承此类并实现抽象方法。

    泛型参数:
        Value: Channel 存储的值类型（通过 `get()` 返回）。
        Update: Channel 接收的更新类型（通过 `update()` 接收）。
        Checkpoint: Channel 的序列化表示类型（通过 `checkpoint()` 返回）。

    Attributes:
        key: Channel 的唯一标识符，对应 State 中的字段名。
        typ: Channel 存储的值的 Python 类型。

    子类实现:
        - `LastValue`: 保留最后写入的值，每步最多接收一个值。
        - `BinaryOperatorAggregate`: 使用 reducer 函数聚合值。
        - `Topic`: 追加模式，收集所有写入的值。
        - `EphemeralValue`: 临时值，每步重置。
        - `NamedBarrierValue`: 命名屏障，等待所有指定节点完成。
    """

    __slots__ = ("key", "typ")

    def __init__(self, typ: Any, key: str = "") -> None:
        self.typ = typ
        self.key = key

    @property
    @abstractmethod
    def ValueType(self) -> Any:
        """The type of the value stored in the channel."""

    @property
    @abstractmethod
    def UpdateType(self) -> Any:
        """The type of the update received by the channel."""

    # serialize/deserialize methods

    def copy(self) -> Self:
        """Return a copy of the channel.

        By default, delegates to `checkpoint()` and `from_checkpoint()`.

        Subclasses can override this method with a more efficient implementation.
        """
        return self.from_checkpoint(self.checkpoint())

    def checkpoint(self) -> Checkpoint | Any:
        """Return a serializable representation of the channel's current state.

        Raises `EmptyChannelError` if the channel is empty (never updated yet),
        or doesn't support checkpoints.
        """
        try:
            return self.get()
        except EmptyChannelError:
            return MISSING

    @abstractmethod
    def from_checkpoint(self, checkpoint: Checkpoint | Any) -> Self:
        """Return a new identical channel, optionally initialized from a checkpoint.

        If the checkpoint contains complex data structures, they should be copied.
        """

    # read methods

    @abstractmethod
    def get(self) -> Value:
        """Return the current value of the channel.

        Raises `EmptyChannelError` if the channel is empty (never updated yet)."""

    def is_available(self) -> bool:
        """Return `True` if the channel is available (not empty), `False` otherwise.

        Subclasses should override this method to provide a more efficient
        implementation than calling `get()` and catching `EmptyChannelError`.
        """
        try:
            self.get()
            return True
        except EmptyChannelError:
            return False

    # write methods

    @abstractmethod
    def update(self, values: Sequence[Update]) -> bool:
        """Update the channel's value with the given sequence of updates.
        The order of the updates in the sequence is arbitrary.
        This method is called by Pregel for all channels at the end of each step.

        If there are no updates, it is called with an empty sequence.

        Raises `InvalidUpdateError` if the sequence of updates is invalid.

        Returns `True` if the channel was updated, `False` otherwise."""

    def consume(self) -> bool:
        """Notify the channel that a subscribed task ran.

        By default, no-op.

        A channel can use this method to modify its state, preventing the value from being consumed again.

        Returns `True` if the channel was updated, `False` otherwise.
        """
        return False

    def finish(self) -> bool:
        """Notify the channel that the Pregel run is finishing.

        By default, no-op.

        A channel can use this method to modify its state, preventing finish.

        Returns `True` if the channel was updated, `False` otherwise.
        """
        return False
