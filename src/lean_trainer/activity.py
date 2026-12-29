"""长时间操作（判题、生成变式）的进度与取消。

网页在判题时会另外轮询 /api/activity 显示进度，并可以通过 /api/cancel 请求停止。
runner 在等待 Lean 时读取“当前操作”（contextvar），更新进度、检查是否被取消。
命令行不设置当前操作，行为与以前一样。
"""

from __future__ import annotations

import contextvars
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field


class Cancelled(Exception):
    """用户请求停止；runner 已结束本次启动的 Lean 进程。"""


@dataclass
class Activity:
    kind: str  # check / variant
    title: str
    timeout: int  # 单次 Lean 运行的超时上限（秒）
    started: float = field(default_factory=time.monotonic)
    phase: str = "准备中"
    detail: str = ""
    runs: int = 0  # 本次操作启动 Lean 的次数（生成变式可能试多组参数）
    run_started: float | None = None
    lines: int = 0  # 本次 Lean 运行已输出的行数
    cancel: threading.Event = field(default_factory=threading.Event)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def lean_started(self) -> None:
        with self._lock:
            self.runs += 1
            self.run_started = time.monotonic()
            self.lines = 0
            self.phase = "Lean 正在加载 Mathlib 并编译"

    def lean_output(self) -> None:
        with self._lock:
            self.lines += 1

    def lean_finished(self) -> None:
        with self._lock:
            self.run_started = None
            self.phase = "整理结果"

    def note(self, detail: str) -> None:
        with self._lock:
            self.detail = detail

    def snapshot(self) -> dict:
        now = time.monotonic()
        with self._lock:
            return {
                "active": True,
                "kind": self.kind,
                "title": self.title,
                "phase": "正在停止…" if self.cancel.is_set() else self.phase,
                "detail": self.detail,
                "elapsed": round(now - self.started, 1),
                "run_elapsed": round(now - self.run_started, 1) if self.run_started else None,
                "timeout": self.timeout,
                "runs": self.runs,
                "lines": self.lines,
                "cancelling": self.cancel.is_set(),
            }


_current: contextvars.ContextVar[Activity | None] = contextvars.ContextVar("lean_trainer_activity", default=None)


def current() -> Activity | None:
    return _current.get()


@contextmanager
def track(act: Activity):
    token = _current.set(act)
    try:
        yield act
    finally:
        _current.reset(token)
