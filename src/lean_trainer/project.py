"""检查 lean_project 是否是一个可用的、依赖 Mathlib 的 Lake 项目。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

LAKEFILES = ("lakefile.toml", "lakefile.lean")
_SKIP_DIRS = {".lake", ".git", "node_modules", "__pycache__", ".venv"}

# 这类报错说明是环境问题（项目/Mathlib 没配好），而不是题目写错
ENV_ERROR_RE = re.compile(
    r"unknown module prefix|object file .* does not exist|unknown package|could not resolve|"
    r"no such file or directory.*lakefile|failed to load|lakefile",
    re.I | re.S,
)


@dataclass
class ProjectInfo:
    path: Path
    exists: bool
    lakefile: Path | None
    toolchain: str | None
    requires_mathlib: bool
    mathlib_downloaded: bool
    mathlib_built: bool

    @property
    def ok(self) -> bool:
        return self.exists and self.lakefile is not None and self.requires_mathlib and self.mathlib_downloaded


def inspect(path: Path) -> ProjectInfo:
    exists = path.is_dir()
    lakefile = next((path / n for n in LAKEFILES if (path / n).is_file()), None) if exists else None
    toolchain = None
    if exists and (path / "lean-toolchain").is_file():
        toolchain = (path / "lean-toolchain").read_text(encoding="utf-8", errors="replace").strip()
    requires = False
    if lakefile:
        requires = "mathlib" in lakefile.read_text(encoding="utf-8", errors="replace").lower()
    pkg = path / ".lake" / "packages" / "mathlib"
    downloaded = pkg.is_dir()
    build = pkg / ".lake" / "build" / "lib"
    built = downloaded and any((build / sub / "Mathlib.olean").is_file() for sub in ("lean", "."))
    return ProjectInfo(path, exists, lakefile, toolchain, requires, downloaded, built)


def find_candidates(root: Path, max_depth: int = 3, limit: int = 8) -> list[Path]:
    """在 root 及其子目录中找含 lakefile 且依赖 Mathlib 的目录。"""
    out: list[Path] = []
    if not root.is_dir():
        return out

    def walk(d: Path, depth: int) -> None:
        if len(out) >= limit:
            return
        info = inspect(d)
        if info.lakefile and info.requires_mathlib:
            out.append(d)
            return  # 项目内部不再往下找
        if depth >= max_depth:
            return
        try:
            subs = sorted(p for p in d.iterdir() if p.is_dir() and p.name not in _SKIP_DIRS and not p.name.startswith("."))
        except OSError:
            return
        for s in subs:
            walk(s, depth + 1)

    walk(root, 0)
    return out


def describe_problems(info: ProjectInfo) -> list[str]:
    """返回给用户看的问题说明（为空表示没问题）。"""
    msgs: list[str] = []
    if not info.exists:
        return [f"目录不存在：{info.path}"]
    if info.lakefile is None:
        msgs.append(
            f"{info.path} 下没有 lakefile.toml / lakefile.lean，它不是 Lake 项目。"
            "lean_project 必须指向 `lake new 名字 math` 生成的那个项目文件夹本身，而不是它的上一级目录。"
        )
        return msgs
    if not info.requires_mathlib:
        msgs.append(f"{info.lakefile.name} 里没有声明依赖 Mathlib。请用 `lake new 名字 math`（math 模板）创建项目。")
    if not info.mathlib_downloaded:
        msgs.append("还没有下载 Mathlib（缺少 .lake/packages/mathlib）。在项目目录运行：lake exe cache get")
    elif not info.mathlib_built:
        msgs.append("Mathlib 已下载但没有编译缓存。在项目目录运行：lake exe cache get，然后 lake build")
    return msgs
