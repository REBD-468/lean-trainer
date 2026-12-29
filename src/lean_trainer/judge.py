"""判题与导入校验。

通过条件（三条全部满足）：
1. 陈述未被修改：练习文件中 `:= by` 之前的部分与题库一致（忽略空白差异）；
2. 编译无 error，且没有 `declaration uses 'sorry'`；
3. `#print axioms <定理名>` 的结果不含 sorryAx（防止用其他方式绕过）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .config import Config
from .errors import ErrorRule, explain
from .model import Problem
from .stmtdiff import StatementDiff, statement_diff
from .sysinfo import resource_note
from .runner import LeanMessage, LeanResult, run_source

STANDARD_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}


def _norm(s: str) -> str:
    s = re.sub(r"--[^\n]*", "", s)
    s = re.sub(r"/-.*?-/", "", s, flags=re.S)
    return re.sub(r"\s+", " ", s).strip()


def statement_intact(problem: Problem, source: str) -> bool:
    """检查学习者文件里是否原样保留了题目陈述（含前置定义）。"""
    return _norm(problem.statement) in _norm(source)


@dataclass
class Verdict:
    passed: bool
    reason: str
    result: LeanResult | None = None
    explained: list[tuple[LeanMessage, ErrorRule | None]] = field(default_factory=list)
    axioms: list[str] | None = None
    statement_diff: StatementDiff | None = None  # 陈述被改动时：第一处不一致的位置与解释

    @property
    def error_kinds(self) -> list[str]:
        return [r.id for _, r in self.explained if r]


def timeout_reason(limit: int) -> str:
    return (
        f"编译超时（超过 {limit} 秒），已结束本次启动的 Lean 进程。"
        "最常见的原因是内存不够：VS Code 里的 Lean 也在加载 Mathlib，两份同时加载会占用大量内存。"
        "可以等 VS Code 的 Infoview 显示出目标后再判题，或者关掉 VS Code 里其他打开的 Lean 文件；"
        "也可以在配置里调大 timeout_sec。"
    )


def _with_axiom_probe(source: str, theorem_name: str) -> str:
    return source.rstrip() + f"\n\n#print axioms {theorem_name}\n"


def judge_source(cfg: Config, problem: Problem, source: str, rules: list[ErrorRule]) -> Verdict:
    if not statement_intact(problem, source):
        return Verdict(
            False,
            "题目陈述被修改了（或缺失）。只能改动 sorry 所在的证明部分。",
            statement_diff=statement_diff(problem.statement, source),
        )
    res = run_source(cfg, _with_axiom_probe(source, problem.theorem_name), stem="Check")
    explained = [(m, explain(m.text, rules)) for m in res.messages if m.severity in ("error", "warning")]
    if res.timed_out:
        note = resource_note()
        return Verdict(False, timeout_reason(cfg.timeout_sec) + (f"（{note}）" if note else ""), res, explained)
    if res.errors:
        return Verdict(False, f"有 {len(res.errors)} 个错误。", res, explained)
    if res.uses_sorry:
        return Verdict(False, "还有 sorry 没有完成。", res, explained)
    axioms = res.axioms_of(problem.theorem_name)
    if axioms is None:
        return Verdict(False, "没能读到 `#print axioms` 的输出，无法确认证明完整（请检查定理名是否被改动）。", res, explained)
    if "sorryAx" in axioms:
        return Verdict(False, "证明依赖 sorryAx（某处仍有 sorry）。", res, explained, axioms)
    extra = [a for a in axioms if a not in STANDARD_AXIOMS]
    if extra:
        return Verdict(False, f"证明用到了非标准公理：{', '.join(extra)}。", res, explained, axioms)
    return Verdict(True, "通过！", res, explained, axioms)


def check_statement(cfg: Config, problem: Problem) -> tuple[bool, str]:
    """导入校验：陈述（证明为 sorry）应能通过类型检查，只允许 sorry 警告。"""
    res = run_source(cfg, problem.exercise_source(), stem="Stmt")
    if res.timed_out:
        return False, "编译超时"
    if res.errors:
        return False, "陈述无法通过类型检查：\n" + "\n".join(m.short() for m in res.errors[:5])
    return True, ""


def check_solution(cfg: Config, problem: Problem, rules: list[ErrorRule]) -> tuple[bool, str]:
    if not problem.solution:
        return True, "（无参考证明）"
    v = judge_source(cfg, problem, problem.with_proof(problem.solution), rules)
    if v.passed:
        return True, ""
    detail = "\n".join(m.short() for m in (v.result.errors if v.result else [])[:5])
    return False, v.reason + ("\n" + detail if detail else "")
