"""格式 2：JSON / YAML。适合用脚本批量生成或修改题目。

顶层可以是题目列表，也可以是对象：

    {
      "set": "第二章",                      # 可选，题集名
      "header": "import Mathlib",           # 可选
      "shared": [                           # 可选，共享定义（被引用时自动带入）
        {"name": "seq_limit", "code": "def seq_limit ... := ..."}
      ],
      "problems": [
        {
          "id": "2.3",                      # 必填
          "title": "从 4 开始的归纳",
          "level": 2,
          "tags": ["归纳"],
          "desc": "对所有 n ≥ {{s}}，n² ≤ 2ⁿ。",
          "code": "theorem ex_sq_le_two_pow (n : ℕ) (hn : /-{s}-/4 ≤ n) : n ^ 2 ≤ 2 ^ n := by\\n  ...",
          "hints": ["...", "..."],
          "params": ["s 4..10 = 4"],
          "where": [],
          "uses": [],
          "notes": ""
        }
      ]
    }

`code` 与格式 1 相同：陈述到 `:= by` 为止，之后是参考证明（只写 sorry 表示没有）。
也可以分开写 `statement`（到 `:= by` 为止）和 `solution`（证明体）。
YAML 需要安装 pyyaml（`pip install pyyaml`）；JSON 不需要任何依赖。
"""

from __future__ import annotations

import json
from pathlib import Path

from ..model import (
    DEFAULT_HEADER,
    Problem,
    SharedBlock,
    is_sorry,
    name_examples,
    select_shared,
    split_statement,
    theorem_name_of,
)

TOP_KEYS = {"set", "header", "shared", "problems", "format", "version"}
PROBLEM_KEYS = {"id", "title", "level", "tags", "desc", "code", "statement", "solution", "hints", "params", "where", "uses", "notes"}


class FormatError(Exception):
    pass


def _str_list(v, what: str) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    if isinstance(v, list) and all(isinstance(x, (str, int, float)) for x in v):
        return [str(x) for x in v]
    raise FormatError(f"{what} 应该是字符串列表")


def parse_data(
    data, source: str = "", problem_set: str | None = None, default_set: str = "default"
) -> tuple[list[Problem], list[str]]:
    warnings: list[str] = []
    if isinstance(data, list):
        data = {"problems": data}
    if not isinstance(data, dict):
        return [], [f"{source}: 顶层必须是对象或题目列表"]
    for k in data:
        if k not in TOP_KEYS:
            warnings.append(f"{source}: 忽略未知的顶层字段 {k!r}")
    set_name = problem_set or (str(data["set"]) if data.get("set") else default_set)
    header = str(data.get("header") or DEFAULT_HEADER)

    shared: list[SharedBlock] = []
    for i, s in enumerate(data.get("shared") or []):
        if isinstance(s, str):
            shared.append(SharedBlock(name=f"shared{i}", code=s.strip()))
        elif isinstance(s, dict) and isinstance(s.get("code"), str):
            shared.append(SharedBlock(name=str(s.get("name") or f"shared{i}"), code=s["code"].strip()))
        else:
            warnings.append(f"{source}: shared 第 {i + 1} 项格式不对（应为字符串或含 code 的对象），已忽略")

    problems: list[Problem] = []
    seen: set[str] = set()
    raw_list = data.get("problems")
    if not isinstance(raw_list, list):
        return [], warnings + [f"{source}: 缺少 problems 列表"]
    for i, raw in enumerate(raw_list):
        where = f"{source}: 第 {i + 1} 道题"
        if not isinstance(raw, dict):
            warnings.append(f"{where} 不是对象，已跳过")
            continue
        try:
            pid = str(raw.get("id") or "").strip()
            if not pid:
                raise FormatError("缺少 id")
            where = f"{source}: 题目 {pid}"
            if pid in seen:
                raise FormatError("编号重复")
            for k in raw:
                if k not in PROBLEM_KEYS:
                    warnings.append(f"{where}：忽略未知字段 {k!r}")
            if isinstance(raw.get("code"), str):
                full = name_examples(raw["code"].strip(), pid)
            elif isinstance(raw.get("statement"), str):
                stmt = raw["statement"].rstrip()
                if stmt.endswith("sorry"):
                    stmt = stmt[: -len("sorry")].rstrip()
                sol = raw.get("solution")
                if sol is not None and not isinstance(sol, str):
                    raise FormatError("solution 应该是字符串")
                full = name_examples(stmt + "\n" + (sol if sol and sol.strip() else "  sorry"), pid)
            else:
                raise FormatError("需要 code，或者 statement（可加 solution）")
            name = theorem_name_of(full)
            parts = split_statement(full) if name else None
            if not parts:
                raise FormatError("找不到 `theorem 名字 ... := by` 形式的声明")
            stmt_code, proof = parts
            try:
                level = int(raw.get("level", 1))
            except (TypeError, ValueError) as e:
                raise FormatError("level 应该是 1~3 的整数") from e
            uses = _str_list(raw.get("uses"), "uses")
            p = Problem(
                id=pid,
                title=str(raw.get("title") or pid),
                statement=stmt_code,
                theorem_name=name,
                level=max(1, min(3, level)),
                desc=str(raw.get("desc") or ""),
                tags=_str_list(raw.get("tags"), "tags"),
                hints=_str_list(raw.get("hints"), "hints"),
                solution=None if is_sorry(proof) else proof.rstrip(),
                shared=select_shared(full, shared, uses),
                header=header,
                problem_set=set_name,
                source=source,
                notes=str(raw.get("notes") or ""),
                params=_str_list(raw.get("params"), "params"),
                where=_str_list(raw.get("where"), "where"),
            )
        except FormatError as e:
            warnings.append(f"{where}：{e}，已跳过")
            continue
        seen.add(pid)
        problems.append(p)
    if not problems:
        warnings.append(f"{source}: 没有识别出任何题目")
    return problems, warnings


def load_yaml_text(text: str):
    try:
        import yaml  # type: ignore
    except ImportError as e:
        raise FormatError("导入 YAML 需要先安装 pyyaml：pip install pyyaml（或者改用 JSON 格式）") from e
    return yaml.safe_load(text)


def load_file(path: Path, problem_set: str | None = None) -> tuple[list[Problem], list[str]]:
    text = path.read_text(encoding="utf-8-sig")
    try:
        if path.suffix.lower() == ".json":
            data = json.loads(text)
        else:
            data = load_yaml_text(text)
    except FormatError as e:
        return [], [f"{path}: {e}"]
    except (json.JSONDecodeError, ValueError) as e:
        return [], [f"{path}: 解析失败：{e}"]
    except Exception as e:  # noqa: BLE001 — yaml 的各种解析异常
        return [], [f"{path}: 解析失败：{e}"]
    return parse_data(data, source=str(path), problem_set=problem_set, default_set=path.stem)
