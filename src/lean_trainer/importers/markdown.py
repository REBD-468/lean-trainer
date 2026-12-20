"""格式 3：Markdown 讲义。

识别规则（详见 docs/FORMAT.md）：
- 题目标题：`### 2.3 从 4 开始的归纳 ★★`（# 的个数 2~4 均可；编号形如 1、2.3、4.4.1）
- 题目描述：标题下、第一个代码块之前的普通段落（`**数学题**：` 这类前缀会被去掉）
- 陈述：标题下第一个含 `sorry` 的 ```lean 代码块（可包含前置 def）
- 提示：`**策略提示**` / `**提示**` / `Hint` 之后的段落按顺序成为 L1、L2…；
  提示区里的代码块并入最后一条提示
- 参考证明：紧跟在 `<!-- solution -->` 后面的 ```lean 代码块
- 共享定义：不在任何题目“陈述/提示”位置、且不含 sorry 的 ```lean 代码块（含 def 等），
  后续题目引用到其中的名字时自动带入
"""

from __future__ import annotations

import re
from pathlib import Path

from ..model import (
    DEFAULT_HEADER,
    Problem,
    SharedBlock,
    name_examples,
    select_shared,
    stars_to_level,
    strip_trailing_sorry,
    theorem_name_of,
)

_HEADING_RE = re.compile(r"^(#{2,4})\s+(\d+(?:\.\d+)*)\s*(.*?)\s*$")
_FENCE_RE = re.compile(r"^```\s*(\w*)\s*$")
_HINT_MARK_RE = re.compile(r"^\s*(?:\*\*)?\s*(策略提示|提示|Hint|hint)\s*(?:\*\*)?\s*[:：]?\s*(?:\*\*)?\s*(.*)$")
_SOLUTION_MARK = re.compile(r"<!--\s*solution\s*-->", re.I)
_META_RE = re.compile(r"<!--\s*@(param|where)\s+(.*?)\s*-->")
_PREFIX_RE = re.compile(r"^\s*\*\*[^*]{1,12}\*\*\s*[:：]\s*")


def _segments(lines: list[str]):
    """把 Markdown 切成 ('text', 行) 与 ('code', 语言, 代码) 片段。"""
    i = 0
    while i < len(lines):
        m = _FENCE_RE.match(lines[i])
        if m:
            lang = m.group(1).lower()
            j = i + 1
            buf = []
            while j < len(lines) and not lines[j].strip().startswith("```"):
                buf.append(lines[j])
                j += 1
            yield ("code", lang, "\n".join(buf))
            i = j + 1
        else:
            yield ("text", lines[i], None)
            i += 1


def _is_definition_block(code: str) -> bool:
    return bool(re.search(r"^\s*(?:noncomputable\s+)?(?:def|abbrev|structure|inductive)\s", code, re.M))


def parse_markdown(
    text: str, source: str = "", problem_set: str | None = None, default_set: str = "default"
) -> tuple[list[Problem], list[str]]:
    warnings: list[str] = []
    lines = text.splitlines()
    shared: list[SharedBlock] = []
    problems: list[Problem] = []

    # 先按标题切块
    sections: list[tuple[str, str, list[str]]] = []  # (id, rest-of-heading, body lines)
    current: list[str] | None = None
    preamble: list[str] = []
    in_fence = False
    for ln in lines:
        if ln.strip().startswith("```"):
            in_fence = not in_fence
        m = None if in_fence else _HEADING_RE.match(ln)
        if m:
            current = []
            sections.append((m.group(2), m.group(3), current))
        elif current is not None:
            current.append(ln)
        else:
            preamble.append(ln)

    def collect_shared(body: list[str]):
        for kind, a, b in _segments(body):
            if kind == "code" and a in ("lean", "lean4") and "sorry" not in b and _is_definition_block(b):
                shared.append(SharedBlock(name=f"md{len(shared)}", code=b.strip()))

    collect_shared(preamble)

    for pid, rest, body in sections:
        stars = "".join(ch for ch in rest if ch == "★")
        title = re.sub(r"[★☆]+", "", rest).strip() or pid
        desc_parts: list[str] = []
        hints: list[str] = []
        statement: str | None = None
        solution: str | None = None
        in_hint = False
        want_solution = False
        extra_shared: list[SharedBlock] = []
        params: list[str] = []
        where: list[str] = []

        for kind, a, b in _segments(body):
            if kind == "text":
                line = a
                metas = _META_RE.findall(line)
                if metas:
                    for k, v in metas:
                        (params if k == "param" else where).append(v)
                    continue
                if _SOLUTION_MARK.search(line):
                    want_solution = True
                    continue
                hm = _HINT_MARK_RE.match(line)
                if hm and (line.strip().startswith("**") or line.strip().lower().startswith("hint") or line.strip().startswith("提示") or line.strip().startswith("策略提示")):
                    in_hint = True
                    if hm.group(2).strip():
                        hints.append(hm.group(2).strip())
                    continue
                if not line.strip():
                    continue
                if line.strip() in ("---",):
                    continue
                if in_hint:
                    hints.append(line.strip())
                elif statement is None:
                    desc_parts.append(_PREFIX_RE.sub("", line).strip())
                continue
            # code
            lang, code = a, b
            if lang not in ("lean", "lean4", ""):
                continue
            if want_solution:
                solution = code.rstrip()
                want_solution = False
                continue
            if statement is None and "sorry" in code:
                statement = code
                continue
            if in_hint:
                block = "```lean\n" + code.strip() + "\n```"
                if hints:
                    hints[-1] = hints[-1] + "\n" + block
                else:
                    hints.append(block)
                continue
            if "sorry" not in code and _is_definition_block(code):
                extra_shared.append(SharedBlock(name=f"md{len(shared) + len(extra_shared)}", code=code.strip()))

        # 本节里的纯定义块，对后续题目也可见
        if statement is None:
            shared.extend(extra_shared)
            if extra_shared:
                continue  # 纯定义小节（例如“极限定义的陈述”），不是题目
            warnings.append(f"{source}: 小节 {pid} 没有含 sorry 的 lean 代码块，已跳过")
            continue
        shared.extend(extra_shared)

        stmt_code = name_examples(statement.strip(), pid)
        name = theorem_name_of(stmt_code)
        if not name:
            warnings.append(f"{source}: 题目 {pid} 找不到 theorem 声明，已跳过")
            continue
        problems.append(
            Problem(
                id=pid,
                title=title,
                statement=strip_trailing_sorry(stmt_code),
                theorem_name=name,
                level=stars_to_level(stars),
                desc=" ".join(desc_parts)[:600],
                hints=hints,
                solution=solution,
                shared=select_shared(stmt_code, shared),
                header=DEFAULT_HEADER,
                problem_set=problem_set or default_set,
                source=source,
                params=params,
                where=where,
            )
        )
    if not problems:
        warnings.append(f"{source}: 没有识别出任何题目")
    return problems, warnings


def load_file(path: Path, problem_set: str | None = None) -> tuple[list[Problem], list[str]]:
    text = path.read_text(encoding="utf-8")
    return parse_markdown(text, source=str(path), problem_set=problem_set, default_set=path.stem)
