import os
import sys
from pathlib import Path

import pytest

from lean_trainer.cli import main
from lean_trainer.config import Config
from lean_trainer.errors import explain, load_rules
from lean_trainer.importers import expand_paths, load_any
from lean_trainer.importers.lean_annotated import parse_lean_annotated
from lean_trainer.importers.markdown import parse_markdown
from lean_trainer.judge import judge_source, statement_intact
from lean_trainer.runner import parse_output
from lean_trainer.safety import scan

ROOT = Path(__file__).resolve().parents[1]
FAKE_LAKE = [sys.executable, str(Path(__file__).with_name("fake_lake.py"))]


# ---------------------------------------------------------------- 导入器


def test_core_problems_parse():
    probs, warns = [], []
    for f in expand_paths([ROOT / "problems" / "core"]):
        p, w = load_any(f)
        probs += p
        warns += w
    assert not warns, warns
    ids = [p.id for p in probs]
    assert len(ids) == 20  # 3.1 是“写定义”练习，不单独成题
    assert len(set(p.theorem_name for p in probs)) == 20
    assert all(p.problem_set == "core" for p in probs)
    by_id = {p.id: p for p in probs}
    assert by_id["2.3"].level == 2 and len(by_id["2.3"].hints) == 3
    assert by_id["2.3"].solution and "Nat.le_induction" in by_id["2.3"].solution
    assert by_id["1.4"].solution is None and by_id["4.4"].solution is None
    assert by_id["1.2"].theorem_name == "ex_exists_linear"
    # 共享定义只带入引用它的题
    assert any("def seq_limit" in s for s in by_id["3.4"].shared)
    assert by_id["2.4"].shared == []
    # 题内前置定义属于陈述
    assert "def oddSum" in by_id["2.4"].statement
    assert by_id["2.4"].statement.rstrip().endswith(":= by")


def test_solution_block_compat():
    text = """
/-! @problem 9
@title t
@hint1 a
@hint2 b
-/
theorem ex_t : 1 + 1 = 2 := by
  sorry

/-! @solution -/
  norm_num
"""
    probs, warns = parse_lean_annotated(text)
    assert not warns
    assert probs[0].solution.strip() == "norm_num"
    assert probs[0].hints == ["a", "b"]


def test_markdown_import():
    probs, warns = load_any(ROOT / "examples" / "sample_handout.md")
    assert not warns, warns
    assert [p.id for p in probs] == ["1", "2"]
    p1, p2 = probs
    assert p1.title == "偶数加偶数" and p1.level == 1
    assert "两个偶数之和是偶数" in p1.desc
    assert len(p1.hints) == 3 and p1.solution and "obtain" in p1.solution
    assert any("def IsEven" in s for s in p1.shared)
    assert p2.theorem_name == "ex_2" and p2.level == 2
    assert p2.solution is None and "nlinarith" in p2.hints[-1]
    assert p2.shared == []


def test_markdown_definition_only_section():
    md = """### 3.1 定义 ★
```lean
def seq_limit (u : ℕ → ℝ) (l : ℝ) : Prop := ∀ ε > 0, ∃ N : ℕ, ∀ n ≥ N, |u n - l| ≤ ε
```
### 3.2 常数 ★
```lean
theorem ex_c {u : ℕ → ℝ} {l : ℝ} (h : ∀ n, u n = l) : seq_limit u l := by
  sorry
```
"""
    probs, warns = parse_markdown(md)
    assert [p.id for p in probs] == ["3.2"]
    assert "def seq_limit" in probs[0].shared[0]


# ---------------------------------------------------------------- 安全、输出解析、报错词典


def test_safety_scan():
    assert scan("theorem x : True := by trivial") == []
    flags = scan('#eval IO.Process.run {cmd := "rm"}')
    assert any("#eval" in f for f in flags) and any("IO" in f for f in flags)
    assert scan("axiom cheat : False")


def test_parse_output_and_axioms():
    out = (
        "F.lean:3:8: warning: declaration uses 'sorry'\n"
        "F.lean:5:2: error(lean.unknownIdentifier): unknown identifier 'foo'\n"
        "F.lean:6:2: error: unsolved goals\nx : ℝ\n⊢ x = x\n"
        "'ex_a' depends on axioms: [propext,\n sorryAx]\n"
    )
    msgs = parse_output(out)
    assert [m.severity for m in msgs] == ["warning", "error", "error"]
    assert "⊢ x = x" in msgs[2].text and "depends" not in msgs[2].text


def test_error_rules():
    rules = load_rules()
    assert explain("unknown identifier 'Real.foo'", rules).id == "unknown-identifier"
    assert explain("linarith failed to find a contradiction", rules).id == "linarith-failed"
    assert explain("unsolved goals\n⊢ 1 = 1", rules).id == "unsolved-goals"


# ---------------------------------------------------------------- 判题（假 lake）


@pytest.fixture
def cfg(tmp_path):
    proj = tmp_path / "proj"
    proj.mkdir()
    return Config(lean_project=proj, lake=FAKE_LAKE, data_dir=tmp_path / "data", timeout_sec=30, open_with_code=False)


def _problem():
    probs, _ = load_any(ROOT / "problems" / "core" / "02_inequalities_induction.lean")
    return {p.id: p for p in probs}["2.1"]


def test_judge_flow(cfg):
    p = _problem()
    rules = load_rules()
    src = p.exercise_source()
    v = judge_source(cfg, p, src, rules)
    assert not v.passed and "sorry" in v.reason

    bad = p.with_proof("  nlinarith [BAD]")
    v = judge_source(cfg, p, bad, rules)
    assert not v.passed and v.error_kinds == ["unknown-identifier"]

    good = p.with_proof(p.solution)
    v = judge_source(cfg, p, good, rules)
    assert v.passed, v.reason

    tampered = good.replace("x ^ 2 + y ^ 2 + z ^ 2", "x ^ 2 + y ^ 2 + z ^ 2 + 1")
    assert not statement_intact(p, tampered)
    assert not judge_source(cfg, p, tampered, rules).passed


def test_cli_end_to_end(cfg, tmp_path, monkeypatch):
    conf = tmp_path / "lt.toml"
    lake = "[" + ", ".join(f"'{a}'" for a in FAKE_LAKE) + "]"
    conf.write_text(
        f"lean_project = '{cfg.lean_project}'\nlake = {lake}\ndata_dir = '{cfg.data_dir}'\nopen_with_code = false\n",
        encoding="utf-8",
    )
    c = ["--config", str(conf)]
    assert main(c + ["import", str(ROOT / "problems" / "core")]) == 0
    assert main(c + ["start", "2.1"]) == 0
    ex = cfg.lean_project / "Exercises" / "core" / "P2_1.lean"
    assert ex.is_file()
    assert main(c + ["check"]) == 1  # 还是 sorry
    assert main(c + ["hint"]) == 0
    text = ex.read_text(encoding="utf-8").replace(
        "  sorry", "  nlinarith [sq_nonneg (x - y), sq_nonneg (y - z), sq_nonneg (z - x)]"
    )
    ex.write_text(text, encoding="utf-8")
    assert main(c + ["check"]) == 0
    assert main(c + ["progress"]) == 0
    assert main(c + ["next"]) == 0  # 跳到 1.1
    import json

    prog = json.loads((cfg.data_dir / "progress.json").read_text(encoding="utf-8"))
    assert prog["records"]["core/2.1"]["status"] == "passed"
    assert prog["current"] == "core/1.1"


def test_import_rejects_unsafe(cfg, tmp_path):
    f = tmp_path / "evil.lean"
    f.write_text(
        "/-! @problem 1\n@title evil -/\ntheorem ex_e : True := by\n  sorry\n\n#eval IO.println 1\n", encoding="utf-8"
    )
    conf = tmp_path / "lt2.toml"
    lake = "[" + ", ".join(f"'{a}'" for a in FAKE_LAKE) + "]"
    conf.write_text(f"lean_project = '{cfg.lean_project}'\nlake = {lake}\ndata_dir = '{cfg.data_dir}'\n", encoding="utf-8")
    assert main(["--config", str(conf), "import", str(f)]) == 2


# ---------------------------------------------------------------- Lean 项目检查（来自真机日志的问题）


def _make_project(d: Path, mathlib=True, built=True) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    (d / "lakefile.toml").write_text('name = "practice"\n[[require]]\nname = "mathlib"\n', encoding="utf-8")
    (d / "lean-toolchain").write_text("leanprover/lean4:v4.99.0\n", encoding="utf-8")
    if mathlib:
        lib = d / ".lake" / "packages" / "mathlib" / ".lake" / "build" / "lib" / "lean"
        lib.mkdir(parents=True)
        if built:
            (lib / "Mathlib.olean").write_text("x")
    return d


def test_project_inspect_and_candidates(tmp_path):
    from lean_trainer.project import describe_problems, find_candidates, inspect

    root = tmp_path / "lean"
    proj = _make_project(root / "practice")
    assert not inspect(root).ok and inspect(root).lakefile is None
    assert inspect(proj).ok and inspect(proj).mathlib_built
    assert find_candidates(root) == [proj]
    half = _make_project(tmp_path / "half", built=False)
    assert inspect(half).ok and any("cache get" in m for m in describe_problems(inspect(half)))
    none = _make_project(tmp_path / "none", mathlib=False)
    assert not inspect(none).ok


def _conf(tmp_path, proj, name="c.toml"):
    conf = tmp_path / name
    lake = "[" + ", ".join(f"'{a}'" for a in FAKE_LAKE) + "]"
    conf.write_text(f"lean_project = '{proj}'\nlake = {lake}\ndata_dir = '{tmp_path / 'data'}'\n", encoding="utf-8")
    return ["--config", str(conf)]


def test_doctor_points_to_real_project(tmp_path, capsys):
    root = tmp_path / "lean"
    proj = _make_project(root / "practice")
    assert main(_conf(tmp_path, root) + ["doctor"]) == 1
    out = capsys.readouterr().out
    assert "不是 Lake 项目" in out and str(proj) in out
    assert main(_conf(tmp_path, proj, "c2.toml") + ["doctor"]) == 0


def test_init_rejects_parent_dir(tmp_path, capsys):
    root = tmp_path / "lean"
    _make_project(root / "practice")
    assert main(["init", "--lean-project", str(root), "--output", str(tmp_path / "x.toml")]) == 1
    assert not (tmp_path / "x.toml").exists()


def test_import_aborts_on_env_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_LAKE_NO_MATHLIB", "1")
    proj = _make_project(tmp_path / "p")
    rc = main(_conf(tmp_path, proj) + ["import", str(ROOT / "problems" / "core")])
    out = capsys.readouterr().out
    assert rc == 3
    assert out.count("校验 core/") == 1  # 第一题就中止，不会刷 20 遍
    assert "环境有问题" in out


@pytest.mark.skipif(sys.platform == "win32", reason="用 /proc 检查进程状态；Windows 上由 taskkill /T 负责")
def test_timeout_kills_child_process(tmp_path, monkeypatch):
    """超时时要连同 lake 启动的子进程一起结束，否则 Windows 上 lean.exe 会留在后台。"""
    import time

    from lean_trainer.judge import judge_source

    pidfile = tmp_path / "child.pid"
    monkeypatch.setenv("FAKE_LAKE_HANG", str(pidfile))
    proj = tmp_path / "proj"
    proj.mkdir()
    cfg = Config(lean_project=proj, lake=FAKE_LAKE, data_dir=tmp_path / "d", timeout_sec=2, open_with_code=False)
    p = _problem()
    t0 = time.monotonic()
    v = judge_source(cfg, p, p.with_proof(p.solution), load_rules())
    assert not v.passed and "超时" in v.reason and v.result.timed_out
    assert time.monotonic() - t0 < 20
    child = int(pidfile.read_text())
    for _ in range(50):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            break
        # 已退出但未被回收的僵尸进程也算结束
        try:
            with open(f"/proc/{child}/stat") as f:
                if f.read().split()[2] == "Z":
                    break
        except OSError:
            break
        time.sleep(0.1)
    else:
        raise AssertionError("子进程在超时后仍在运行")


def test_sysinfo_smoke():
    from lean_trainer import sysinfo

    m = sysinfo.memory()
    if m is not None:
        assert m.total > 0
    p = sysinfo.lean_processes()
    if p is not None:
        assert p.count >= 0
    assert isinstance(sysinfo.resource_note(), str)


def test_doctor_reports_timing(tmp_path, capsys):
    proj = _make_project(tmp_path / "p")
    assert main(_conf(tmp_path, proj) + ["doctor"]) == 0
    out = capsys.readouterr().out
    assert "加载耗时" in out and "内存" in out


# ---------------------------------------------------------------- M5：内置题库与首次使用向导


def test_builtin_dirs():
    from lean_trainer import bundled

    sets = bundled.builtin_problem_sets()
    assert [p.name for p in sets] == ["core"]
    assert bundled.builtin_dir("examples") is not None
    assert not bundled.is_frozen()


def test_import_builtin(tmp_path):
    proj = _make_project(tmp_path / "p")
    c = _conf(tmp_path, proj)
    assert main(c + ["import"]) == 1  # 既没有路径也没有 --builtin
    assert main(c + ["import", "--builtin", "--no-compile"]) == 0
    import json

    bank = json.loads((tmp_path / "data" / "bank.json").read_text(encoding="utf-8"))
    assert len(bank["problems"]) == 20


def test_quickstart_wizard(tmp_path, monkeypatch, capsys):
    import lean_trainer.web as web

    root = tmp_path / "lean"
    proj = _make_project(root / "practice")
    conf = tmp_path / "qs.toml"
    answers = iter([str(root), str(proj)])  # 先给错的上级目录，再给正确的
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    served = {}
    monkeypatch.setattr(web, "serve", lambda config, port, open_browser, out: served.update(config=config, port=port) or 0)
    # 向导写出的配置里 lake 为空（自动查找）；测试里让“自动查找”返回假 lake
    monkeypatch.setattr("lean_trainer.config._find_lake", lambda v: FAKE_LAKE)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "home"))  # 不要写到真实的用户目录
    monkeypatch.setenv("APPDATA", str(tmp_path / "home"))
    assert main(["--config", str(conf), "quickstart", "--no-browser"]) == 0
    out = capsys.readouterr().out
    assert "不是 Lake 项目" in out and str(proj) in out  # 第一次输错时给出候选
    assert conf.is_file() and str(proj).replace("\\", "/") in conf.read_text(encoding="utf-8")
    assert "导入完成" in out and served["port"] == 8765


def test_quickstart_gives_up_on_empty_answer(tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt="": "")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "home"))
    assert main(["--config", str(tmp_path / "none.toml"), "quickstart", "--no-browser"]) == 1
