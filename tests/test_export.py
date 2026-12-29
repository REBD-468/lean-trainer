import json
import sys
from pathlib import Path

import pytest

from lean_trainer import exporters
from lean_trainer.cli import main
from lean_trainer.importers import expand_paths, load_any
from lean_trainer.importers.structured import parse_data
from lean_trainer.model import Problem

ROOT = Path(__file__).resolve().parents[1]
FAKE_LAKE = [sys.executable, str(Path(__file__).with_name("fake_lake.py"))]


def _core():
    ps = []
    for f in expand_paths([ROOT / "problems" / "core"]):
        ps += load_any(f)[0]
    return ps


KEYS = ("id", "title", "level", "tags", "desc", "statement", "theorem_name", "hints", "solution", "shared", "params", "where", "notes")


def _same(a: Problem, b: Problem):
    for k in KEYS:
        va, vb = getattr(a, k), getattr(b, k)
        if k == "solution" and va and vb:
            va, vb = va.rstrip(), vb.rstrip()
        assert va == vb, (a.id, k, va, vb)


@pytest.mark.parametrize("fmt", ["json", "yaml"])
def test_roundtrip_core(fmt, tmp_path):
    core = _core()
    data = exporters.to_data(core, "core")
    text = exporters.dump_json(data) if fmt == "json" else exporters.dump_yaml(data)
    f = tmp_path / f"core.{fmt}"
    f.write_text(text, encoding="utf-8")
    back, warns = load_any(f)
    assert not warns, warns
    assert [p.id for p in back] == [p.id for p in core]
    assert all(p.problem_set == "core" for p in back)
    for a, b in zip(core, back):
        _same(a, b)


def test_structured_statement_and_errors():
    data = {
        "set": "s",
        "shared": [{"name": "D", "code": "def D (n : ℕ) : ℕ := n + 1"}],
        "problems": [
            {"id": "a", "statement": "theorem ex_a : D 1 = 2 := by", "solution": "  rfl", "hints": "一条提示", "bogus": 1},
            {"id": "b", "statement": "example : 1 = 1 := by\n  sorry"},
            {"id": "a", "code": "theorem ex_dup : True := by\n  trivial"},
            {"title": "没有编号"},
            {"id": "c", "code": "def x := 1"},
            {"id": "d", "code": "theorem ex_d : True := by\n  trivial", "level": "high"},
        ],
    }
    ps, warns = parse_data(data, source="t")
    assert [p.id for p in ps] == ["a", "b"]
    a, b = ps
    assert a.solution.strip() == "rfl" and a.hints == ["一条提示"] and "def D" in a.shared[0]
    assert b.theorem_name == "ex_b" and b.solution is None and b.shared == []
    joined = "\n".join(warns)
    for frag in ("bogus", "编号重复", "缺少 id", "找不到", "level"):
        assert frag in joined, frag


def test_string_escaping():
    assert exporters.lean_str('a "b" \\c') == '"a \\"b\\" \\\\c"'
    assert exporters.hint_str("用 `{h}` 和 {x : ℝ}") == '"用 `\\{h}` 和 \\{x : ℝ}"'
    assert exporters.doc_comment("a -/ b") == "/-- a - / b -/"


def test_split_statement_decl():
    pre, decl = exporters.split_statement_decl("def f := 1\n\ntheorem ex_t (x : ℕ) : f = 1 := by")
    assert pre == "def f := 1" and decl == "Statement ex_t (x : ℕ) : f = 1 := by"


def test_build_game_core():
    core = _core()
    g = exporters.build_game(core, ["core"])
    assert [w.ident for w in g.worlds] == ["W_core_1", "W_core_2", "W_core_3", "W_core_4", "W_core_5", "W_core_6", "W_core_7", "W_core_8", "W_core_9"]
    assert sorted(s.split("（")[0] for s in g.skipped) == ["core/1.4", "core/4.4", "core/4.6"]
    files = g.files
    assert "Dependency " + " → ".join(f"W_core_{i}" for i in range(1, 10)) in files["Game.lean"]
    assert files["Game.lean"].rstrip().endswith("MakeGame")
    lvl = files["Game/Levels/W_core_1/L02_1_2.lean"]  # 1.2 是模板题 → 默认实例
    assert 'World "W_core_1"' in lvl and "Level 2" in lvl
    assert "Statement ex_exists_linear : ∃ x : ℝ, 3 * x + 7 = 12 := by" in lvl
    assert "/-{" not in lvl and "{{" not in lvl
    assert lvl.count("Hint (hidden := true)") == 2 and "\n  Hint \"" in lvl
    assert "use (5 / 3)" in lvl
    # 前置定义放在关卡文件里，共享定义放进 Defs
    l24 = files["Game/Levels/W_core_2/L04_2_4.lean"]
    assert "def oddSum" in l24 and l24.index("def oddSum") < l24.index("Statement")
    assert "def seq_limit" in files["Game/Defs.lean"]
    assert "def seq_limit" not in files["Game/Levels/W_core_3/L01_3_2.lean"]
    # 每个世界文件导入自己的全部关卡
    assert files["Game/Defs.lean"].count("def seq_limit") == 1  # 第 3、9 层同一定义只导出一次
    w3 = files["Game/Levels/W_core_3.lean"]
    assert w3.count("import Game.Levels.W_core_3.") == 4
    # 每个用到的策略只在第一次出现的关卡里 NewTactic，并且都有 TacticDoc
    new = [ln for f, c in files.items() if f.startswith("Game/Levels/") for ln in c.splitlines() if ln.startswith("NewTactic")]
    toks = [t for ln in new for t in ln.split()[1:]]
    assert len(toks) == len(set(toks))
    docs = files["Game/Doc/Tactics.lean"]
    for t in toks:
        assert f"TacticDoc {t}" in docs
    assert "«have»" in toks


def test_build_game_include_unsolved():
    g = exporters.build_game(_core(), ["core"], include_unsolved=True)
    assert not g.skipped
    assert sum(len(w.problems) for w in g.worlds) == 58
    lvl = next(c for f, c in g.files.items() if f.endswith("_1_4.lean"))
    assert "\n  sorry" in lvl


def test_cli_export(tmp_path, capsys):
    proj = tmp_path / "proj"
    proj.mkdir()
    conf = tmp_path / "c.toml"
    lake = "[" + ", ".join(f"'{a}'" for a in FAKE_LAKE) + "]"
    conf.write_text(f"lean_project = '{proj}'\nlake = {lake}\ndata_dir = '{tmp_path / 'data'}'\n", encoding="utf-8")
    c = ["--config", str(conf)]
    assert main(c + ["import", str(ROOT / "problems" / "core"), str(ROOT / "examples" / "sample_handout.md")]) == 0
    # 多个题集时 JSON 必须指定 --set
    assert main(c + ["export", "--format", "json", "-o", str(tmp_path / "x.json")]) == 1
    assert main(c + ["export", "--format", "json", "--set", "core", "-o", str(tmp_path / "core.json")]) == 0
    data = json.loads((tmp_path / "core.json").read_text(encoding="utf-8"))
    assert data["set"] == "core" and len(data["problems"]) == 58
    assert main(c + ["export", "--format", "game", "-o", str(tmp_path / "game")]) == 0
    assert (tmp_path / "game" / "Game.lean").is_file()
    assert (tmp_path / "game" / "LEAN_TRAINER_EXPORT.md").is_file()
    # 两个题集 → 10 个世界（core 9 个 + 讲义 1 个）
    out = capsys.readouterr().out
    assert "10 个世界" in out
    assert main(c + ["export", "--format", "game", "-o", str(tmp_path / "game")]) == 1  # 非空目录
    # 再导入：换个题集名
    assert main(c + ["import", str(tmp_path / "core.json"), "--set", "copy"]) == 0
