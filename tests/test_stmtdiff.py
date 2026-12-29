from pathlib import Path

import pytest

from lean_trainer.importers import expand_paths, load_any
from lean_trainer.stmtdiff import statement_diff

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def core():
    ps = {}
    for f in expand_paths([ROOT / "problems" / "core"]):
        for p in load_any(f)[0]:
            ps[p.id] = p
    return ps


def _diff(p, old, new):
    src = p.exercise_source()
    assert old in src, old
    return statement_diff(p.statement, src.replace(old, new, 1))


def test_untouched_and_proof_on_same_line(core):
    for p in core.values():
        assert statement_diff(p.statement, p.exercise_source()) is None, p.id
    p = core["1.1"]
    assert statement_diff(p.statement, p.exercise_source().replace(":= by\n  sorry", ":= by rw [h]")) is None


def test_ascii_letter_for_real(core):
    d = _diff(core["1.1"], "(a b : ℝ)", "(a b : R)")
    assert d.line == 7 and "ℝ" in d.hint and "\\R" in d.hint and "实数" in d.hint
    assert d.actual.startswith("theorem") and "(a b : R)" in d.actual


def test_fullwidth_punctuation(core):
    d = _diff(core["1.1"], "(h : a = b)", "（h : a = b)")
    assert "全角" in d.hint and "“（”" in d.hint


def test_ascii_alternatives(core):
    d = _diff(core["3.5"], "∃ M : ℝ", "exists M : ℝ")
    assert "∃" in d.hint and "\\ex" in d.hint
    d = _diff(core["3.5"], "|u n| ≤ M", "|u n| <= M")
    assert "≤" in d.hint and "\\le" in d.hint


def test_prelude_definition_changed(core):
    d = _diff(core["2.4"], "(2 * n + 1)", "(2 * n - 1)")
    assert d.line and "oddSum" in d.expected and "“+”" in d.hint and "“-”" in d.hint


def test_deleted_statement(core):
    p = core["1.1"]
    d = statement_diff(p.statement, p.exercise_source().replace(p.statement.splitlines()[-1], ""))
    assert d.line == 0 and "找不到" in d.hint


def test_changed_number(core):
    d = _diff(core["1.1"], "b) : a + 3 = b + 3", "b) : a + 4 = b + 3")
    assert "“3”" in d.hint and "“4”" in d.hint
