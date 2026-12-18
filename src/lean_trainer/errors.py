"""把 Lean 报错原文映射为中文解释与建议（规则来自 data/errors.toml，可自行扩展）。"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path


@dataclass
class ErrorRule:
    id: str
    pattern: re.Pattern
    explain: str
    suggest: str


def load_rules(extra: Path | None = None) -> list[ErrorRule]:
    texts = [resources.files("lean_trainer").joinpath("data/errors.toml").read_text(encoding="utf-8")]
    if extra and extra.is_file():
        texts.insert(0, extra.read_text(encoding="utf-8"))  # 用户规则优先
    rules: list[ErrorRule] = []
    for t in texts:
        for r in tomllib.loads(t).get("rule", []):
            rules.append(ErrorRule(r["id"], re.compile(r["pattern"], re.S | re.I), r["explain"], r.get("suggest", "")))
    return rules


def explain(message: str, rules: list[ErrorRule]) -> ErrorRule | None:
    for r in rules:
        if r.pattern.search(message):
            return r
    return None
