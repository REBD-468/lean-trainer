"""格式 1：带注释标记的 Lean 脚本（文件本身就是合法、可编译的 Lean）。

    import Mathlib                      -- 可选，作为本文件所有题目的 header

    /-! @shared seq_limit -/            -- 共享定义，被引用时自动带入题目
    def seq_limit ... := ...

    /-! @problem 2.3
    @title 从 4 开始的归纳
    @level 2
    @tags 归纳, Nat.le_induction
    @desc 对所有 n ≥ 4，n² ≤ 2ⁿ。
    @hint1 ...
    @hint2 ...
    -/
    theorem ex_sq_le_two_pow (n : ℕ) (hn : 4 ≤ n) : n^2 ≤ 2^n := by
      induction n, hn using Nat.le_induction with   -- 写完整证明 = 参考证明
      ...                                            -- 只写 sorry = 没有参考证明

陈述 = 最后一个 theorem 到 `:= by` 为止（含前面的 def）；`:= by` 之后是参考证明。
兼容写法：证明写 sorry，另起 `/-! @solution -/` 块放证明体。完整说明见 docs/FORMAT.md。
"""

from __future__ import annotations

import re
from pathlib import Path

from ..model import (
    DEFAULT_HEADER,
    Problem,
    SharedBlock,
    name_examples,
    is_sorry,
    select_shared,
    split_statement,
    theorem_name_of,
)


class ParseError(Exception):
    pass


_BLOCK_RE = re.compile(r"/-!(.*?)-/", re.S)


_MULTI = ("param", "where")


def _parse_meta(text: str) -> tuple[str, str, dict]:
    """返回 (指令, 指令参数, 其余字段)。多行字段：后续不以 @ 开头的行接到上一个字段。"""
    fields: dict[str, str] = {}
    directive, arg = "", ""
    current: str | None = None
    for raw in text.strip().splitlines():
        line = raw.strip()
        m = re.match(r"@(\w+)\s*(.*)$", line)
        if m:
            key, val = m.group(1), m.group(2).strip()
            if not directive and key in ("problem", "shared", "solution", "set", "header"):
                directive, arg = key, val
                current = None
                continue
            if key in _MULTI:
                fields.setdefault(key, []).append(val)
                current = None
                continue
            fields[key] = val
            current = key
        elif current and line:
            fields[current] = (fields[current] + "\n" + line).strip()
    return directive, arg, fields


def parse_lean_annotated(
    text: str, source: str = "", problem_set: str | None = None, default_set: str = "default"
) -> tuple[list[Problem], list[str]]:
    """解析格式 1 文本。返回 (题目列表, 警告列表)。"""
    warnings: list[str] = []
    blocks = list(_BLOCK_RE.finditer(text))

    # 文件开头（第一个 /-! 之前）的 import 行作为 header
    head = text[: blocks[0].start()] if blocks else text
    imports = [ln for ln in head.splitlines() if ln.strip().startswith("import ")]
    header = "\n".join(imports) if imports else DEFAULT_HEADER
    set_name = problem_set

    shared: list[SharedBlock] = []
    problems: list[Problem] = []
    pending: Problem | None = None

    for i, m in enumerate(blocks):
        directive, arg, fields = _parse_meta(m.group(1))
        end = blocks[i + 1].start() if i + 1 < len(blocks) else len(text)
        code = text[m.end() : end].strip("\n")

        if directive == "set":
            if problem_set is None and arg:
                set_name = arg
            continue
        if directive == "header":
            header = code.strip() or header
            continue
        if directive == "shared":
            shared.append(SharedBlock(name=arg or f"shared{len(shared)}", code=code.strip()))
            continue
        if directive == "solution":
            if pending is None:
                warnings.append(f"{source}: 第 {i + 1} 个标记块是 @solution，但前面没有题目，已忽略")
            else:
                pending.solution = code.rstrip() or None
            continue
        if directive == "problem":
            pid = arg.split()[0] if arg else f"p{len(problems) + 1}"
            full = name_examples(code.strip(), pid)
            name = theorem_name_of(full)
            parts = split_statement(full) if name else None
            if not name or not parts:
                warnings.append(f"{source}: 题目 {pid} 找不到 `theorem 名字 ... := by` 形式的声明，已跳过")
                pending = None
                continue
            stmt_code, proof = parts
            hints = [fields[k] for k in sorted((k for k in fields if re.fullmatch(r"hint\d+", k)), key=lambda k: int(k[4:]))]
            uses = [u.strip() for u in fields.get("uses", "").split(",") if u.strip()]
            try:
                level = int(fields.get("level", "1"))
            except ValueError:
                level = 1
            pending = Problem(
                id=pid,
                title=fields.get("title", pid),
                statement=stmt_code,
                solution=None if is_sorry(proof) else proof.rstrip(),
                theorem_name=name,
                level=max(1, min(3, level)),
                desc=fields.get("desc", ""),
                tags=[t.strip() for t in re.split(r"[,，]", fields.get("tags", "")) if t.strip()],
                hints=hints,
                shared=select_shared(stmt_code, shared, uses),
                header=header,
                problem_set=set_name or default_set,
                source=source,
                notes=fields.get("notes", ""),
                params=list(fields.get("param", [])),
                where=list(fields.get("where", [])),
            )
            problems.append(pending)
            continue
        # 普通文档注释：忽略
    if not problems:
        warnings.append(f"{source}: 没有找到任何 @problem 标记")
    return problems, warnings


def load_file(path: Path, problem_set: str | None = None) -> tuple[list[Problem], list[str]]:
    text = path.read_text(encoding="utf-8")
    return parse_lean_annotated(text, source=str(path), problem_set=problem_set, default_set=path.stem)
