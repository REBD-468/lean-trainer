"""题目导入器。按扩展名分派：.lean → 格式 1，.json/.yaml/.yml → 格式 2，.md/.markdown → 格式 3。"""

from __future__ import annotations

from pathlib import Path

from ..model import Problem
from . import lean_annotated, markdown, structured

SUPPORTED = {
    ".lean": lean_annotated.load_file,
    ".json": structured.load_file,
    ".yaml": structured.load_file,
    ".yml": structured.load_file,
    ".md": markdown.load_file,
    ".markdown": markdown.load_file,
}


def load_any(path: Path, problem_set: str | None = None) -> tuple[list[Problem], list[str]]:
    loader = SUPPORTED.get(path.suffix.lower())
    if loader is None:
        return [], [f"{path}: 不支持的文件类型（支持 .lean / .json / .yaml / .md）"]
    return loader(path, problem_set)


def expand_paths(paths: list[Path]) -> list[Path]:
    out: list[Path] = []
    for p in paths:
        if p.is_dir():
            out += sorted(q for q in p.rglob("*") if q.suffix.lower() in SUPPORTED)
        else:
            out.append(p)
    return out
