import json
import sys
from fractions import Fraction
from pathlib import Path

import pytest

from lean_trainer.cli import main
from lean_trainer.importers.lean_annotated import parse_lean_annotated
from lean_trainer.importers.markdown import parse_markdown
from lean_trainer.templates import (
    TemplateError,
    all_bindings,
    concrete,
    instantiate,
    parse_param,
    render,
    safe_eval,
    validate,
)

ROOT = Path(__file__).resolve().parents[1]
FAKE_LAKE = [sys.executable, str(Path(__file__).with_name("fake_lake.py"))]


def test_safe_eval_exact_and_restricted():
    assert safe_eval("(c - b) / a", {"a": 3, "b": 7, "c": 12}) == Fraction(5, 3)
    assert safe_eval("a ** 2 + gcd(a, 6)", {"a": 4}) == 18
    assert safe_eval("a != b and a % 2 == 0", {"a": 4, "b": 1}) is True
    for bad in ("__import__('os')", "a.__class__", "[1, 2]", "open('x')", "2 ** 1000"):
        with pytest.raises(TemplateError):
            safe_eval(bad, {"a": 1})
    with pytest.raises(TemplateError):
        safe_eval("a / 0", {"a": 1})


def test_render_both_syntaxes():
    env = {"a": 3, "b": -2}
    assert render("x = {{a}} + {{b}}", env) == "x = 3 + (-2)"
    assert render("/-{a}-/9 * x, use /-{b / a}-/(1 / 2)", env) == "3 * x, use (-2 / 3)"
    assert render("{{6 / a}}", env) == "2"


def test_parse_param():
    assert parse_param("a 2..5") == ("a", [2, 3, 4, 5], 2)
    assert parse_param("s 4..10 step 3 = 7") == ("s", [4, 7, 10], 7)
    assert parse_param("c 1, 3,5") == ("c", [1, 3, 5], 1)
    for bad in ("a", "a 5..2", "a 2..9 = 11", "a x..y"):
        with pytest.raises(TemplateError):
            parse_param(bad)


TEMPLATE = """
/-! @problem 7
@title 模板
@desc 证明 {{a}} + {{b}} = {{a + b}}
@param a 1..6 = 2
@param b 1..3 = 1
@where a != b
@hint1 算一下：{{a}} + {{b}} 是多少？
-/
theorem ex_t : /-{a}-/2 + /-{b}-/1 = /-{a + b}-/3 := by
  exact X/-{a}-/2
"""


def test_template_import_and_instantiate():
    probs, warns = parse_lean_annotated(TEMPLATE)
    assert not warns
    p = probs[0]
    assert p.params == ["a 1..6 = 2", "b 1..3 = 1"] and p.where == ["a != b"]
    validate(p)
    bs = all_bindings(p)
    assert len(bs) == 6 * 3 - 3  # 去掉 a == b
    q = concrete(p)
    assert "2 + 1 = 3" in q.statement and q.solution.strip() == "exact X2"
    v = instantiate(p, {"a": 5, "b": 2}, "7~1")
    assert v.id == "7~1" and v.variant_of == "default/7" and v.bindings == {"a": 5, "b": 2}
    assert "5 + 2 = 7" in v.statement and v.hints == ["算一下：5 + 2 是多少？"]
    assert v.params == [] and concrete(v) is v


def test_template_default_mismatch_rejected():
    bad = TEMPLATE.replace("/-{a + b}-/3", "/-{a + b}-/4")
    p = parse_lean_annotated(bad)[0][0]
    with pytest.raises(TemplateError, match="默认值"):
        validate(p)


def test_placeholder_without_param_rejected():
    p = parse_lean_annotated(TEMPLATE.replace("@param a 1..6 = 2\n", "").replace("@param b 1..3 = 1\n", ""))[0][0]
    with pytest.raises(TemplateError):
        validate(p)


def test_markdown_params():
    md = """### 5 线性方程 ★
<!-- @param a 2..4 -->
<!-- @where a != 3 -->
**数学题**：解 {{a}}x = {{2 * a}}。
```lean
example : ∃ x : ℝ, {{a}} * x = {{2 * a}} := by
  sorry
```
"""
    p = parse_markdown(md)[0][0]
    assert p.params == ["a 2..4"] and p.where == ["a != 3"]
    assert [b["a"] for b in all_bindings(p)] == [2, 4]
    assert "解 2x = 4" in concrete(p).desc


def test_core_templates_valid():
    from lean_trainer.importers import expand_paths, load_any

    templ = {}
    for f in expand_paths([ROOT / "problems" / "core"]):
        for p in load_any(f)[0]:
            validate(p)
            if p.params:
                templ[p.id] = len(all_bindings(p))
    assert set(templ) == {"1.2", "2.3", "3.3", "4.5", "5.8", "6.4", "6.5", "7.8", "8.2", "8.4", "9.3"}


def test_variant_cli_flow(tmp_path):
    src = tmp_path / "t.lean"
    src.write_text(TEMPLATE, encoding="utf-8")
    proj = tmp_path / "proj"
    proj.mkdir()
    conf = tmp_path / "c.toml"
    lake = "[" + ", ".join(f"'{a}'" for a in FAKE_LAKE) + "]"
    conf.write_text(
        f"lean_project = '{proj}'\nlake = {lake}\ndata_dir = '{tmp_path / 'data'}'\nopen_with_code = false\n",
        encoding="utf-8",
    )
    c = ["--config", str(conf)]
    assert main(c + ["import", str(src)]) == 0
    assert main(c + ["start", "7"]) == 0
    ex = proj / "Exercises" / "t" / "P7.lean"
    assert "2 + 1 = 3" in ex.read_text(encoding="utf-8")

    # 生成 6 道变式；a = 5 时参考证明是 `exact X5`，假 lake 会报错 → 必须被跳过
    for _ in range(6):
        assert main(c + ["variant", "7", "--tries", "20"]) == 0
    bank = json.loads((tmp_path / "data" / "bank.json").read_text(encoding="utf-8"))
    variants = [p for p in bank["problems"] if p.get("variant_of")]
    assert len(variants) == 6
    assert all(v["bindings"]["a"] != 5 for v in variants)
    assert all(v["bindings"] != {"a": 2, "b": 1} for v in variants)  # 不重复默认实例
    keys = {tuple(sorted(v["bindings"].items())) for v in variants}
    assert len(keys) == 6  # 互不重复

    prog = json.loads((tmp_path / "data" / "progress.json").read_text(encoding="utf-8"))
    cur = prog["current"]
    assert cur.startswith("t/7~")
    vfile = proj / "Exercises" / "t" / f"P7_v{cur.split('~')[1]}.lean"
    text = vfile.read_text(encoding="utf-8")
    assert "的变式" not in text  # 练习文件里不写参数说明，避免泄露
    a = dict((k, v) for k, v in next(v for v in variants if f"t/{v['id']}" == cur)["bindings"].items())["a"]
    vfile.write_text(text.replace("  sorry", f"  exact X{a}"), encoding="utf-8")
    assert main(c + ["check"]) == 0
    assert main(c + ["list"]) == 0
    assert main(c + ["progress"]) == 0
    assert main(c + ["next"]) == 0  # 母题未完成 → 回到母题而不是变式
    prog = json.loads((tmp_path / "data" / "progress.json").read_text(encoding="utf-8"))
    assert prog["current"] == "t/7"


def test_variant_refuses_non_template(tmp_path, capsys):
    proj = tmp_path / "proj"
    proj.mkdir()
    conf = tmp_path / "c.toml"
    lake = "[" + ", ".join(f"'{a}'" for a in FAKE_LAKE) + "]"
    conf.write_text(f"lean_project = '{proj}'\nlake = {lake}\ndata_dir = '{tmp_path / 'data'}'\n", encoding="utf-8")
    c = ["--config", str(conf)]
    assert main(c + ["import", str(ROOT / "problems" / "core" / "01_statements.lean")]) == 0
    assert main(c + ["variant", "1.1"]) == 1
    assert "不是模板题" in capsys.readouterr().out
