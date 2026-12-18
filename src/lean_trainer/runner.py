"""调用本机 Lean：在 lean_project 目录下执行 `lake env lean <文件>`，解析输出。"""

from __future__ import annotations

import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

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


def run_file(cfg: Config, file: Path) -> LeanResult:
    lake = cfg.require_lake()
    cwd = cfg.lean_project or file.parent
    try:
        proc = subprocess.run(
            [*lake, "env", "lean", str(file)],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=cfg.timeout_sec,
        )
    except subprocess.TimeoutExpired as e:
        out = e.stdout if isinstance(e.stdout, str) else (e.stdout or b"").decode("utf-8", "replace")
        return LeanResult(-1, out, "", parse_output(out), timed_out=True)
    except FileNotFoundError:
        return LeanResult(-1, "", f"无法启动 lake：{lake[0]}", [LeanMessage("error", 0, 0, f"无法启动 lake：{lake[0]}")])
    combined = proc.stdout + ("\n" + proc.stderr if proc.stderr else "")
    msgs = parse_output(combined)
    if proc.returncode != 0 and not msgs:
        # 比如 lake 本身报错（不在 Lean 项目里、找不到 Mathlib）
        detail = (proc.stderr or proc.stdout).strip()[:2000]
        msgs.append(LeanMessage("error", 0, 0, detail or f"lake 退出码 {proc.returncode}"))
    return LeanResult(proc.returncode, combined, proc.stderr, msgs)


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
