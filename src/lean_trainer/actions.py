"""命令行与网页界面共用的操作层：开始题目、判题、提示、参考证明、生成变式。

这里的函数只做事、返回结构化结果，不负责打印。
"""

from __future__ import annotations

import random
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .config import Config, ConfigError
from .errors import load_rules
from .judge import check_solution, judge_source
from .model import Problem
from .store import Bank, Progress
from .templates import TemplateError, bindings_key, concrete, instantiate, is_template, pick_bindings


class ActionError(ConfigError):
    """操作无法进行（题目不存在、不是模板题等），消息直接给用户看。"""


# ---------------------------------------------------------------- 查找与文件


def resolve(bank: Bank, prog: Progress, ref: str | None) -> Problem:
    ref = ref or prog.current
    if not ref:
        raise ActionError("没有指定题目，也没有正在进行的题目。用 `lean-trainer next` 开始。")
    p = bank.find(ref)
    if p is None:
        amb = bank.ambiguous(ref)
        if len(amb) > 1:
            raise ActionError(f"编号 {ref} 在多个题集中出现：{', '.join(amb)}。请写成 集合/编号。")
        raise ActionError(f"题库里没有题目 {ref}。用 `lean-trainer list` 查看。")
    try:
        return concrete(p)  # 模板题用默认参数实例化
    except TemplateError as e:
        raise ActionError(str(e)) from e


def exercise_file(cfg: Config, p: Problem) -> Path:
    safe_set = "".join(c if c.isalnum() else "_" for c in p.problem_set)
    safe_id = "".join(c if c.isalnum() else "_" for c in p.id.replace("~", "_v"))
    return cfg.exercise_path() / safe_set / f"P{safe_id}.lean"


def open_in_code(cfg: Config, path: Path, force: bool = False) -> bool:
    """用 VS Code 打开 Lean 项目和练习文件。返回是否成功启动。"""
    if not (cfg.open_with_code or force):
        return False
    code = shutil.which("code") or shutil.which("code.cmd")
    if not code:
        return False
    try:
        subprocess.Popen([code, str(cfg.lean_project), str(path)])
        return True
    except OSError:
        return False


def base_of(bank: Bank, p: Problem) -> Problem | None:
    return bank.problems.get(p.variant_of) if p.variant_of else bank.problems.get(p.key)


def can_variant(bank: Bank, p: Problem) -> bool:
    base = base_of(bank, p)
    return base is not None and is_template(base) and bool(base.solution)


# ---------------------------------------------------------------- 开始题目


@dataclass
class StartResult:
    problem: Problem
    path: Path
    created: bool


def start(cfg: Config, prog: Progress, p: Problem, force: bool = False) -> StartResult:
    path = exercise_file(cfg, p)
    path.parent.mkdir(parents=True, exist_ok=True)
    created = force or not path.exists()
    if created:
        path.write_text(p.exercise_source(), encoding="utf-8", newline="\n")
    rec = prog.get(p.key)
    rec.file = str(path)
    if rec.status == "new":
        rec.status = "started"
    prog.current = p.key
    prog.save()
    return StartResult(p, path, created)


# ---------------------------------------------------------------- 判题


@dataclass
class MessageView:
    severity: str
    line: int
    col: int
    text: str
    rule_id: str | None = None
    explain: str = ""
    suggest: str = ""


@dataclass
class CheckResult:
    problem: Problem
    path: Path
    passed: bool
    reason: str
    attempts: int
    axioms: list[str] | None = None
    messages: list[MessageView] = field(default_factory=list)
    hints_left: int = 0
    can_variant: bool = False
    elapsed: float = 0.0  # 编译用时（秒）


def check(cfg: Config, bank: Bank, prog: Progress, p: Problem, file: Path | None = None) -> CheckResult:
    path = file or exercise_file(cfg, p)
    if not path.is_file():
        raise ActionError(f"找不到练习文件：{path}。先开始这道题（lean-trainer start {p.id}）。")
    rules = load_rules(cfg.data_dir / "errors.toml")
    v = judge_source(cfg, p, path.read_text(encoding="utf-8"), rules)
    rec = prog.get(p.key)
    rec.attempts += 1
    if v.passed:
        prog.mark_passed(p.key)
    else:
        prog.note_errors(p.key, v.error_kinds)
    prog.save()
    msgs = []
    if v.statement_diff:  # 陈述被改动：当成一条报错显示，网页会高亮这一行
        d = v.statement_diff
        msgs.append(
            MessageView(
                "error", d.line, d.col, f"题目：{d.expected}\n你的：{d.actual}" if d.actual else f"题目：{d.expected}",
                rule_id="statement-changed", explain=d.hint,
                suggest="只能修改 := by 后面的证明。改乱了可以运行 lean-trainer reset 重新生成练习文件（会丢掉已写的证明）。",
            )
        )
    seen: set[str] = set()
    for m, rule in v.explained[:8]:
        mv = MessageView(m.severity, m.line, m.col, m.text)
        if rule:
            mv.rule_id = rule.id
            if rule.id not in seen:  # 同类报错只解释一次
                seen.add(rule.id)
                mv.explain, mv.suggest = rule.explain, rule.suggest
        msgs.append(mv)
    return CheckResult(
        problem=p,
        path=path,
        passed=v.passed,
        reason=v.reason,
        attempts=rec.attempts,
        axioms=v.axioms,
        messages=msgs,
        hints_left=max(0, len(p.hints) - rec.hints_shown),
        can_variant=can_variant(bank, p),
        elapsed=v.result.elapsed if v.result else 0.0,
    )


# ---------------------------------------------------------------- 提示与参考证明


def shown_hints(prog: Progress, p: Problem) -> list[str]:
    return p.hints[: prog.get(p.key).hints_shown]


def next_hint(prog: Progress, p: Problem, show_all: bool = False) -> list[str]:
    """多显示一级提示（或全部），返回已显示的提示列表。"""
    rec = prog.get(p.key)
    if show_all:
        rec.hints_shown = len(p.hints)
    elif rec.hints_shown < len(p.hints):
        rec.hints_shown += 1
    prog.save()
    return shown_hints(prog, p)


def reveal_solution(prog: Progress, p: Problem) -> str | None:
    if not p.solution:
        return None
    prog.get(p.key).viewed_solution = True
    prog.save()
    return p.statement.rstrip() + "\n" + p.solution


# ---------------------------------------------------------------- 变式


def make_variant(
    cfg: Config,
    bank: Bank,
    prog: Progress,
    ref: str | None,
    seed: int | None = None,
    tries: int = 3,
    log: Callable[[str], None] = lambda s: None,
) -> Problem | None:
    """为模板题生成一道新变式；参考证明在本机 Lean 上编译通过才返回。都失败则返回 None。"""
    ref = ref or prog.current
    if not ref:
        raise ActionError("没有指定题目。用法：lean-trainer variant <编号>")
    cur = bank.find(ref)
    if cur is None:
        resolve(bank, prog, ref)  # 抛出带提示的错误
    base = bank.problems.get(cur.variant_of) if cur.variant_of else cur
    if base is None or not is_template(base):
        raise ActionError(f"题目 {ref} 不是模板题，没有变式。可生成变式的题目在列表里标有 ↻。")
    if not base.solution:
        raise ActionError(f"题目 {base.id} 没有通过校验的参考证明，无法保证变式题成立，所以不生成。")
    rng = random.Random(seed)
    used = set(prog.variants_used.get(base.key, []))
    try:
        candidates = pick_bindings(base, used, rng)
    except TemplateError as e:
        raise ActionError(str(e)) from e
    rules = load_rules(cfg.data_dir / "errors.toml")
    for env in candidates[: max(1, tries)]:
        n = len(bank.variants_of(base.key)) + 1
        v = instantiate(base, env, variant_id=f"{base.id}~{n}")
        log(f"… 生成变式 {v.id}（参数 {bindings_key(env)}），正在用本机 Lean 验证参考证明")
        ok, msg = check_solution(cfg, v, rules)
        prog.variants_used.setdefault(base.key, []).append(bindings_key(env))
        if not ok:
            log(f"  这组参数下参考证明不成立，换一组。（{msg.splitlines()[0]}）")
            continue
        v.verified = "solution_ok"
        bank.add(v)
        bank.save()
        prog.save()
        return v
    prog.save()
    return None
