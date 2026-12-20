"""题库与练习进度的本地存储（JSON 文件）。"""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .model import Problem


def _atomic_write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


class Bank:
    def __init__(self, path: Path):
        self.path = path
        self.problems: dict[str, Problem] = {}
        self.order: list[str] = []
        if path.is_file():
            raw = json.loads(path.read_text(encoding="utf-8"))
            for d in raw.get("problems", []):
                p = Problem.from_dict(d)
                self.problems[p.key] = p
                self.order.append(p.key)

    def add(self, p: Problem, replace: bool = False) -> bool:
        if p.key in self.problems and not replace:
            return False
        if p.key not in self.problems:
            self.order.append(p.key)
        self.problems[p.key] = p
        return True

    def remove_set(self, set_name: str) -> int:
        keys = [k for k in self.order if self.problems[k].problem_set == set_name]
        for k in keys:
            del self.problems[k]
            self.order.remove(k)
        return len(keys)

    def find(self, ref: str) -> Problem | None:
        """ref 可以是 `集合/编号` 或只写编号（唯一时）。"""
        if ref in self.problems:
            return self.problems[ref]
        hits = [p for p in self.ordered() if p.id == ref]
        return hits[0] if len(hits) == 1 else None

    def ambiguous(self, ref: str) -> list[str]:
        return [p.key for p in self.ordered() if p.id == ref]

    def bases(self) -> list[Problem]:
        """不含变式题的题目列表。"""
        return [p for p in self.ordered() if not p.variant_of]

    def variants_of(self, base_key: str) -> list[Problem]:
        return [p for p in self.ordered() if p.variant_of == base_key]

    def remove_variants(self, base_key: str) -> int:
        keys = [p.key for p in self.variants_of(base_key)]
        for k in keys:
            del self.problems[k]
            self.order.remove(k)
        return len(keys)

    def ordered(self) -> list[Problem]:
        return [self.problems[k] for k in self.order]

    def sets(self) -> list[str]:
        seen: list[str] = []
        for p in self.ordered():
            if p.problem_set not in seen:
                seen.append(p.problem_set)
        return seen

    def save(self) -> None:
        _atomic_write(self.path, {"version": 1, "problems": [p.to_dict() for p in self.ordered()]})


@dataclass
class Record:
    status: str = "new"  # new / started / passed
    attempts: int = 0
    hints_shown: int = 0
    viewed_solution: bool = False
    first_passed: float | None = None
    last_error_kinds: list[str] = field(default_factory=list)
    file: str = ""


class Progress:
    def __init__(self, path: Path):
        self.path = path
        self.current: str | None = None
        self.records: dict[str, Record] = {}
        self.error_counts: dict[str, int] = {}
        self.variants_used: dict[str, list[str]] = {}
        if path.is_file():
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.current = raw.get("current")
            self.variants_used = raw.get("variants_used", {})
            self.error_counts = raw.get("error_counts", {})
            for k, v in raw.get("records", {}).items():
                self.records[k] = Record(**{f: v[f] for f in Record.__dataclass_fields__ if f in v})

    def get(self, key: str) -> Record:
        return self.records.setdefault(key, Record())

    def note_errors(self, key: str, kinds: list[str]) -> None:
        rec = self.get(key)
        rec.last_error_kinds = kinds
        for k in kinds:
            self.error_counts[k] = self.error_counts.get(k, 0) + 1

    def mark_passed(self, key: str) -> None:
        rec = self.get(key)
        if rec.status != "passed":
            rec.first_passed = time.time()
        rec.status = "passed"

    def save(self) -> None:
        _atomic_write(
            self.path,
            {
                "version": 1,
                "current": self.current,
                "error_counts": self.error_counts,
                "variants_used": self.variants_used,
                "records": {k: asdict(v) for k, v in self.records.items()},
            },
        )
