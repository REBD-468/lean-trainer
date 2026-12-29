"""调用本机 Lean：在 lean_project 目录下执行 `lake env lean <文件>`，解析输出。"""

from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import activity
from .config import Config

# 例：Foo.lean:3:8: warning: declaration uses 'sorry'
#     Foo.lean:5:2: error(lean.unknownIdentifier): unknown identifier 'x'
_MSG_RE = re.compile(r"^(?P<file>.*?):(?P<line>\d+):(?P<col>\d+):\s*(?P<sev>error|warning|info)(?:\([^)]*\))?:\s?(?P<msg>.*)$")
_AXIOMS_RE = re.compile(r"'(?P<name>[^']+)' depends on axioms:\s*\[(?P<ax>[^\]]*)\]", re.S)
_AXIOM_LINE_RE = re.compile(r"^'[^']+' (?:depends on axioms|does not depend on any axioms)")
_NO_AXIOMS_RE = re.compile(r"'(?P<name>[^']+)' does not depend on any axioms")


@dataclass
class LeanMessage:
    severity: str  # error / warning / info
    line: int
    col: int
    text: str

    def short(self) -> str:
        return f"第 {self.line} 行第 {self.col + 1} 列 [{self.severity}] {self.text}"


@dataclass
class LeanResult:
    returncode: int
    stdout: str
    stderr: str
    messages: list[LeanMessage] = field(default_factory=list)
    timed_out: bool = False
    elapsed: float = 0.0  # 秒

    @property
    def errors(self) -> list[LeanMessage]:
        return [m for m in self.messages if m.severity == "error"]

    @property
    def uses_sorry(self) -> bool:
        return any("declaration uses 'sorry'" in m.text for m in self.messages)

    def axioms_of(self, name: str) -> list[str] | None:
        """解析 `#print axioms name` 的输出。返回公理列表；找不到输出则返回 None。"""
        text = self.stdout
        for m in _AXIOMS_RE.finditer(text):
            if m.group("name").split(".")[-1] == name.split(".")[-1]:
                return [a.strip() for a in m.group("ax").replace("\n", " ").split(",") if a.strip()]
        for m in _NO_AXIOMS_RE.finditer(text):
            if m.group("name").split(".")[-1] == name.split(".")[-1]:
                return []
        return None


def parse_output(out: str) -> list[LeanMessage]:
    msgs: list[LeanMessage] = []
    cur: LeanMessage | None = None
    for raw in out.splitlines():
        m = _MSG_RE.match(raw)
        if m:
            cur = LeanMessage(m.group("sev"), int(m.group("line")), int(m.group("col")), m.group("msg"))
            msgs.append(cur)
        elif _AXIOM_LINE_RE.match(raw):
            cur = None  # #print axioms 的输出不属于任何报错
        elif cur is not None and raw.strip():
            cur.text += "\n" + raw
    return msgs


def _kill_tree(proc: subprocess.Popen) -> None:
    """结束 lake 以及它启动的 lean 子进程。

    只结束 lake.exe 的话，Windows 上 lean.exe 会留在后台继续占用内存和 CPU，
    让下一次判题更慢。
    """
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=30)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
    except OSError:
        pass


def _pump(stream, sink: list[str], act) -> None:
    """后台线程：逐行读取输出，避免管道写满卡住 Lean，同时更新进度。"""
    try:
        for line in stream:
            sink.append(line)
            if act is not None:
                act.lean_output()
    except (OSError, ValueError):
        pass


def run_file(cfg: Config, file: Path) -> LeanResult:
    """编译一个文件。超时或被取消（网页“停止”）时结束整棵进程树；取消时抛出 Cancelled。"""
    lake = cfg.require_lake()
    cwd = cfg.lean_project or file.parent
    act = activity.current()
    if act is not None and act.cancel.is_set():
        raise activity.Cancelled()
    kwargs: dict = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True  # 自成进程组，超时时整组结束
    t0 = time.monotonic()
    try:
        proc = subprocess.Popen(
            [*lake, "env", "lean", str(file)],
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            **kwargs,
        )
    except FileNotFoundError:
        return LeanResult(-1, "", f"无法启动 lake：{lake[0]}", [LeanMessage("error", 0, 0, f"无法启动 lake：{lake[0]}")])
    if act is not None:
        act.lean_started()
    out_parts: list[str] = []
    err_parts: list[str] = []
    pumps = [
        threading.Thread(target=_pump, args=(proc.stdout, out_parts, act), daemon=True),
        threading.Thread(target=_pump, args=(proc.stderr, err_parts, None), daemon=True),
    ]
    for t in pumps:
        t.start()
    timed_out = cancelled = False
    while True:
        # 等输出管道关闭（进程结束时立即返回），比轮询 proc.wait 反应快
        pumps[0].join(timeout=0.2)
        if not pumps[0].is_alive():
            try:
                proc.wait(timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                pass
        if time.monotonic() - t0 > cfg.timeout_sec:
            timed_out = True
        elif act is not None and act.cancel.is_set():
            cancelled = True
        if timed_out or cancelled:
            _kill_tree(proc)
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                pass
            break
    for t in pumps:  # 被结束的孙进程可能还占着管道，不无限等待
        t.join(timeout=5 if (timed_out or cancelled) else 60)
    elapsed = time.monotonic() - t0
    if act is not None:
        act.lean_finished()
    stdout, stderr = "".join(out_parts), "".join(err_parts)
    if cancelled:
        raise activity.Cancelled()
    if timed_out:
        return LeanResult(-1, stdout, stderr, parse_output(stdout), timed_out=True, elapsed=elapsed)
    combined = stdout + ("\n" + stderr if stderr else "")
    msgs = parse_output(combined)
    if proc.returncode != 0 and not msgs:
        # 比如 lake 本身报错（不在 Lean 项目里、找不到 Mathlib）
        detail = (stderr or stdout).strip()[:2000]
        msgs.append(LeanMessage("error", 0, 0, detail or f"lake 退出码 {proc.returncode}"))
    return LeanResult(proc.returncode, combined, stderr, msgs, elapsed=elapsed)


def run_source(cfg: Config, source: str, stem: str = "LeanTrainerCheck") -> LeanResult:
    """把源码写到 lean_project 下的临时文件并编译。"""
    base = cfg.exercise_path() / ".check"
    base.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=stem + "_", suffix=".lean", dir=base)
    path = Path(name)
    try:
        with open(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(source)
        return run_file(cfg, path)
    finally:
        try:
            path.unlink()
        except OSError:
            pass
