"""定位随程序附带的题库（problems/）与示例（examples/）。

- 打包成 exe（PyInstaller）后：位于解包目录 sys._MEIPASS 下；
- 源码目录里运行（pip install -e .）：位于仓库根目录下；
- 普通 pip 安装：没有附带，返回 None。
"""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def _roots() -> list[Path]:
    roots = []
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        roots.append(Path(sys._MEIPASS))  # type: ignore[attr-defined]
    roots.append(Path(__file__).resolve().parents[2])  # src/lean_trainer/ → 仓库根
    return roots


def builtin_dir(name: str = "problems") -> Path | None:
    for r in _roots():
        d = r / name
        if d.is_dir():
            return d
    return None


def builtin_problem_sets() -> list[Path]:
    d = builtin_dir("problems")
    return sorted(p for p in d.iterdir() if p.is_dir()) if d else []
