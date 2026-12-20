"""导出题库：JSON / YAML（可再导入）与 lean4game 关卡。

lean4game 的写法参照官方模板 hhu-adam/GameSkeleton 与 lean4game 文档：
- 关卡文件：`World` / `Level` / `Title` / `Introduction` / `Statement ... := by` / `Conclusion` / `NewTactic`
- 提示：`Hint "..."`；`Hint (hidden := true) "..."` 需要玩家点按钮才显示
- 字符串里要转义反斜杠和引号；Hint 里还要把 `{` 写成 `\\{`（`{h}` 是插入变量名的语法）
- 世界之间的顺序用 `Dependency W1 → W2`
"""

from __future__ import annotations

import json
import re
import textwrap
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .model import Problem, SharedBlock
from .templates import concrete, is_template

# ---------------------------------------------------------------- JSON / YAML


def _shared_name(code: str, fallback: str) -> str:
    names = SharedBlock("x", code).defined_names()
    return names[0] if names else fallback


def to_data(problems: list[Problem], set_name: str) -> dict:
    """题目 → 可序列化的对象（格式 2）。模板题保留模板本身。"""
    shared: list[dict] = []
    code_to_name: dict[str, str] = {}
    for p in problems:
        for code in p.shared:
            if code not in code_to_name:
                name = _shared_name(code, f"shared{len(shared)}")
                code_to_name[code] = name
                shared.append({"name": name, "code": code})
    headers = Counter(p.header for p in problems)
    header = headers.most_common(1)[0][0] if headers else "import Mathlib"
    items = []
    for p in problems:
        d: dict = {"id": p.id, "title": p.title, "level": p.level}
        if p.tags:
            d["tags"] = p.tags
        if p.desc:
            d["desc"] = p.desc
        d["code"] = p.statement.rstrip() + "\n" + (p.solution.rstrip("\n") if p.solution else "  sorry")
        if p.hints:
            d["hints"] = p.hints
        if p.params:
            d["params"] = p.params
        if p.where:
            d["where"] = p.where
        if p.shared:
            d["uses"] = [code_to_name[c] for c in p.shared]
        if p.notes:
            d["notes"] = p.notes
        items.append(d)
    out: dict = {"format": "lean-trainer/2", "set": set_name, "header": header}
    if shared:
        out["shared"] = shared
    out["problems"] = items
    return out


def dump_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def dump_yaml(data: dict) -> str:
    try:
        import yaml  # type: ignore
    except ImportError as e:
        raise RuntimeError("导出 YAML 需要先安装 pyyaml：pip install pyyaml（或者改用 --format json）") from e

    class _Dumper(yaml.SafeDumper):
        pass

    def _str(dumper, s):  # 多行字符串（Lean 代码）用 | 块格式，便于阅读和编辑
        style = "|" if "\n" in s else None
        return dumper.represent_scalar("tag:yaml.org,2002:str", s, style=style)

    _Dumper.add_representer(str, _str)
    return yaml.dump(data, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=1000)


# ---------------------------------------------------------------- lean4game

_THEOREM_START = re.compile(r"^\s*(theorem|lemma)\s+", re.M)
_TACTIC_TOKEN = re.compile(r"(?:^|<;>|;|=>|\bby\b|·)\s*([A-Za-z][A-Za-z0-9_']*[?!]?)")
_KEYWORD_TACTICS = {"have", "show", "calc", "let", "suffices", "match", "fun", "at"}
_NOT_TACTICS = {"with", "at", "fun", "using", "then", "else", "if", "in", "from", "only", "to", "sorry"}

TACTIC_DOCS = {
    "rw": "用等式或等价关系改写目标（或用 `at h` 改写假设）。",
    "rfl": "证明形如 `a = a` 的目标。",
    "exact": "直接给出一个类型恰好是目标的项。",
    "apply": "用一个结论与目标匹配的引理，把目标换成它的前提。",
    "intro": "引入全称量词的变量或蕴含的前提。",
    "use": "给存在量词提供见证。",
    "linarith": "用线性算术从假设推出目标。",
    "nlinarith": "非线性版的 linarith，常需提供平方非负等提示：`nlinarith [sq_nonneg (x - y)]`。",
    "norm_num": "计算并化简数值表达式。",
    "ring": "证明交换环中的恒等式。",
    "ring_nf": "把式子整理成 ring 的标准形式。",
    "field_simp": "去分母、化简分式。",
    "simp": "用化简引理改写目标。",
    "push_cast": "把强制类型转换往里推，统一 ℕ/ℤ/ℝ 之间的转换。",
    "induction": "对自然数等做归纳。",
    "rcases": "拆开存在量词、合取、析取等假设。",
    "obtain": "拆开假设，例如 `obtain ⟨k, hk⟩ := h`。",
    "constructor": "把合取或 ↔ 的目标拆成两部分。",
    "omega": "自然数和整数上的线性算术判定。",
    "positivity": "证明形如 `0 < e` 或 `0 ≤ e` 的目标。",
    "convert": "用一个与目标几乎相同的项来证明，剩下差别作为新目标。",
    "simpa": "simp 之后再用给出的项收尾。",
    "have": "引入一个中间结论。",
    "calc": "用一串等式或不等式链完成证明。",
    "refine": "给出带洞（`?_`）的项，洞变成新目标。",
    "unfold": "展开定义。",
    "specialize": "把全称假设代入具体的值。",
    "exists": "给存在量词提供见证。",
    "decide": "对可判定的命题直接计算真假。",
    "trivial": "证明显然成立的目标。",
    "contradiction": "从矛盾的假设推出目标。",
    "exfalso": "把目标换成 False。",
    "left": "证明析取的左边。",
    "right": "证明析取的右边。",
    "interval_cases": "在有界范围内逐个情况讨论。",
}


def lean_str(s: str) -> str:
    """普通字符串（Title / Introduction / Conclusion）。"""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def hint_str(s: str) -> str:
    """Hint 字符串：额外把 { 写成 \\{，否则会被当成变量名插入。"""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("{", "\\{") + '"'


def doc_comment(s: str) -> str:
    return "/-- " + s.replace("-/", "- /") + " -/"


def _ident(s: str) -> str:
    out = re.sub(r"[^0-9A-Za-z]+", "_", s).strip("_")
    return out or "x"


def split_statement_decl(statement: str) -> tuple[str, str]:
    """(前置定义, 以 Statement 开头的声明)"""
    starts = list(_THEOREM_START.finditer(statement))
    if not starts:
        raise ValueError("找不到 theorem 声明")
    m = starts[-1]
    prelude = statement[: m.start()].rstrip()
    decl = "Statement " + statement[m.end() :].lstrip()
    return prelude, decl.rstrip()


def tactics_used(proof: str) -> list[str]:
    found: list[str] = []
    for line in proof.splitlines():
        s = line.strip()
        if not s or s.startswith("--"):
            continue
        for m in _TACTIC_TOKEN.finditer(s):
            t = m.group(1)
            if t in _NOT_TACTICS or t[0].isupper():
                continue
            if t not in found:
                found.append(t)
    return found


def tactic_ident(t: str) -> str:
    return f"«{t}»" if t in _KEYWORD_TACTICS else t


@dataclass
class World:
    ident: str
    title: str
    problems: list[Problem] = field(default_factory=list)


@dataclass
class GameExport:
    files: dict[str, str]  # 相对路径 → 内容
    worlds: list[World]
    skipped: list[str]


def _group_worlds(problems: list[Problem], set_names: list[str]) -> list[World]:
    worlds: list[World] = []
    used: set[str] = set()

    def new_world(key: str, title: str) -> World:
        base = "W_" + _ident(key)
        ident, n = base, 2
        while ident in used:
            ident, n = f"{base}_{n}", n + 1
        used.add(ident)
        w = World(ident, title)
        worlds.append(w)
        return w

    for s in set_names:
        ps = [p for p in problems if p.problem_set == s]
        if not ps:
            continue
        majors = [p.id.split(".")[0] for p in ps]
        dotted = all("." in p.id for p in ps)
        if dotted and len(set(majors)) > 1:
            by: dict[str, World] = {}
            for p, mj in zip(ps, majors):
                if mj not in by:
                    by[mj] = new_world(f"{s}_{mj}", f"{s} · 第 {mj} 部分")
                by[mj].problems.append(p)
        else:
            w = new_world(s, s)
            w.problems.extend(ps)
    return worlds


def _level_file(world: World, n: int, p: Problem, introduced: set[str]) -> tuple[str, list[str]]:
    prelude, decl = split_statement_decl(p.statement)
    proof = textwrap.dedent(p.solution or "sorry").strip("\n")
    body = "\n".join("  " + ln if ln.strip() else "" for ln in proof.splitlines())
    hints = []
    for i, h in enumerate(p.hints):
        prefix = "Hint " if i == 0 else "Hint (hidden := true) "
        hints.append("  " + prefix + hint_str(h))
    new_tactics = [t for t in tactics_used(proof) if t not in introduced]
    introduced.update(new_tactics)
    parts = [
        "import Game.Metadata",
        "",
        f'World "{world.ident}"',
        f"Level {n}",
        "",
        f"Title {lean_str(p.title)}",
        "",
        f"Introduction {lean_str(p.desc or p.title)}",
    ]
    if prelude:
        parts += ["", prelude]
    parts += ["", decl]
    parts += hints
    parts += [body]
    parts += ["", f'Conclusion {lean_str("完成！" + (" " + p.notes if p.notes else ""))}']
    if new_tactics:
        parts += ["", "NewTactic " + " ".join(tactic_ident(t) for t in new_tactics)]
    return "\n".join(parts) + "\n", new_tactics


def build_game(
    problems: list[Problem],
    set_names: list[str],
    title: str = "Lean 练习",
    include_unsolved: bool = False,
) -> GameExport:
    """生成 lean4game 的 Game/ 目录内容。problems 应为母题（不含变式）。"""
    skipped: list[str] = []
    chosen: list[Problem] = []
    for p in problems:
        q = concrete(p) if is_template(p) else p
        if not q.solution and not include_unsolved:
            skipped.append(f"{p.key}（没有通过校验的参考证明）")
            continue
        chosen.append(q)
    worlds = _group_worlds(chosen, set_names)
    files: dict[str, str] = {}
    introduced: set[str] = set()
    all_tactics: list[str] = []

    shared_codes: list[str] = []
    for w in worlds:
        for p in w.problems:
            for c in p.shared:
                if c not in shared_codes:
                    shared_codes.append(c)

    for w in worlds:
        imports = []
        for n, p in enumerate(w.problems, 1):
            mod = f"L{n:02d}_{_ident(p.id)}"
            content, new_t = _level_file(w, n, p, introduced)
            all_tactics += new_t
            files[f"Game/Levels/{w.ident}/{mod}.lean"] = content
            imports.append(f"import Game.Levels.{w.ident}.{mod}")
        intro = f"本世界共 {len(w.problems)} 关。"
        files[f"Game/Levels/{w.ident}.lean"] = "\n".join(
            imports + ["", f'World "{w.ident}"', f"Title {lean_str(w.title)}", "", f"Introduction {lean_str(intro)}", ""]
        )

    headers = Counter(p.header.strip() for w in worlds for p in w.problems)
    header = headers.most_common(1)[0][0] if headers else "import Mathlib"
    defs = ["import GameApi", header, "", "/-! lean-trainer 导出的共享定义 -/", ""]
    defs += [c.strip() + "\n" for c in shared_codes]
    files["Game/Defs.lean"] = "\n".join(defs)
    files["Game/Metadata.lean"] = "import GameApi\nimport Game.Doc\nimport Game.Defs\n"
    files["Game/Doc.lean"] = "import Game.Doc.Definitions\nimport Game.Doc.Tactics\nimport Game.Doc.Theorems\n"
    files["Game/Doc/Definitions.lean"] = "import GameApi\n"
    files["Game/Doc/Theorems.lean"] = "import GameApi\n"
    tac_lines = ["import GameApi", ""]
    for t in all_tactics:
        tac_lines += [doc_comment(TACTIC_DOCS.get(t, f"`{t}` 策略。")), f"TacticDoc {tactic_ident(t)}", ""]
    files["Game/Doc/Tactics.lean"] = "\n".join(tac_lines)

    game = ["import GameApi"] + [f"import Game.Levels.{w.ident}" for w in worlds] + [""]
    game += [f"Title {lean_str(title)}", f"Introduction {lean_str('由 lean-trainer 从题库导出。点击一个世界开始。')}", ""]
    game += [f"Info {lean_str('由 lean-trainer 导出：https://github.com/REBD-468/lean-trainer')}", ""]
    if len(worlds) > 1:
        game.append("Dependency " + " → ".join(w.ident for w in worlds))
        game.append("")
    game.append("MakeGame")
    files["Game.lean"] = "\n".join(game) + "\n"
    files["LEAN_TRAINER_EXPORT.md"] = _readme(worlds, skipped)
    return GameExport(files, worlds, skipped)


def _readme(worlds: list[World], skipped: list[str]) -> str:
    lines = [
        "# lean-trainer 导出的 lean4game 关卡",
        "",
        "## 使用步骤",
        "",
        "1. 用官方模板新建游戏：`git clone https://github.com/hhu-adam/GameSkeleton.git MyGame`",
        "2. 删除模板里的 `Game.lean` 和 `Game/` 文件夹，把本目录下的 `Game.lean` 和 `Game/` 复制进去。",
        "3. 题目用到了 Mathlib：打开模板的 `lakefile.lean`，把这一行前面的 `--` 去掉：",
        "   `require \"leanprover-community\" / mathlib @ git leanVersion`",
        "4. 在 MyGame 目录运行：`lake update -R`，然后 `lake exe cache get`，最后 `lake build`。",
        "   `Game.lean` 里的 `MakeGame` 会检查整个游戏，警告不影响游玩。",
        "5. 本地运行游戏：参见 lean4game 文档 doc/game/running_locally.md（Windows 上官方建议用 Dev Container / WSL）。",
        "",
        "## 内容",
        "",
    ]
    for w in worlds:
        lines.append(f"- 世界 `{w.ident}`（{w.title}）：" + "、".join(p.id for p in w.problems))
    if skipped:
        lines += ["", "## 未导出的题目", ""] + [f"- {s}" for s in skipped]
        lines += ["", "lean4game 要求每关附带能通过的示范证明。可以补全参考证明后重新导出，或加 `--include-unsolved`（示范证明用 sorry）。"]
    lines += [
        "",
        "## 说明",
        "",
        "- 第 1 级提示在关卡开始时直接显示，其余提示需要玩家点按钮（`Hint (hidden := true)`）。",
        "- 模板题导出的是默认参数的实例。",
        "- `Game/Doc/Tactics.lean` 为用到的策略生成了简短说明，可以自行补充。",
    ]
    return "\n".join(lines) + "\n"


def write_files(out_dir: Path, files: dict[str, str]) -> list[Path]:
    written = []
    for rel, content in files.items():
        path = out_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        written.append(path)
    return written
