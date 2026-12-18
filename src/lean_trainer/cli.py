"""命令行入口：lean-trainer <命令>。运行时完全离线，不调用任何大模型。"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__
from .config import Config, ConfigError, default_data_dir, load_config, write_config
from .errors import load_rules
from .importers import expand_paths, load_any
from .judge import check_solution, check_statement, judge_source
from .model import Problem
from .runner import run_source
from .safety import scan
from .store import Bank, Progress

STARS = {1: "★", 2: "★★", 3: "★★★"}


def _out(s: str = "") -> None:
    try:
        print(s)
    except UnicodeEncodeError:  # 老式 Windows 控制台
        print(s.encode(sys.stdout.encoding or "utf-8", "replace").decode(sys.stdout.encoding or "utf-8", "replace"))


def _ctx(args) -> tuple[Config, Bank, Progress]:
    cfg = load_config(args.config)
    return cfg, Bank(cfg.bank_file), Progress(cfg.progress_file)


def _resolve(bank: Bank, prog: Progress, ref: str | None) -> Problem:
    ref = ref or prog.current
    if not ref:
        raise ConfigError("没有指定题目，也没有正在进行的题目。用 `lean-trainer next` 开始。")
    p = bank.find(ref)
    if p is None:
        amb = bank.ambiguous(ref)
        if len(amb) > 1:
            raise ConfigError(f"编号 {ref} 在多个题集中出现：{', '.join(amb)}。请写成 集合/编号。")
        raise ConfigError(f"题库里没有题目 {ref}。用 `lean-trainer list` 查看。")
    return p


def _exercise_file(cfg: Config, p: Problem) -> Path:
    safe_set = "".join(c if c.isalnum() else "_" for c in p.problem_set)
    safe_id = "".join(c if c.isalnum() else "_" for c in p.id)
    return cfg.exercise_path() / safe_set / f"P{safe_id}.lean"


def _open(cfg: Config, path: Path) -> None:
    if not cfg.open_with_code:
        return
    code = shutil.which("code") or shutil.which("code.cmd")
    if code:
        try:
            subprocess.Popen([code, str(cfg.lean_project), str(path)])
        except OSError:
            pass


# ---------------------------------------------------------------- 命令实现


def cmd_init(args) -> int:
    proj = Path(args.lean_project).expanduser()
    if not proj.is_dir():
        _out(f"✗ 目录不存在：{proj}")
        return 1
    if not any((proj / n).exists() for n in ("lakefile.toml", "lakefile.lean")):
        _out(f"⚠ {proj} 下没有 lakefile.toml / lakefile.lean，它可能不是 Lake 项目。")
    target = Path(args.output) if args.output else default_data_dir() / "config.toml"
    if target.exists() and not args.force:
        _out(f"✗ 配置已存在：{target}（加 --force 覆盖）")
        return 1
    write_config(target, str(proj).replace("\\", "/"), (args.lake or "").replace("\\", "/"), (args.data_dir or "").replace("\\", "/"))
    _out(f"✓ 已写入配置：{target}")
    _out("下一步：lean-trainer doctor   （检查 lake 与 Mathlib 是否可用）")
    return 0


def cmd_doctor(args) -> int:
    cfg = load_config(args.config)
    _out(f"配置文件：{cfg.path or '（未找到，使用默认值）'}")
    _out(f"数据目录：{cfg.data_dir}")
    ok = True
    if not cfg.lean_project or not cfg.lean_project.is_dir():
        _out(f"✗ lean_project 无效：{cfg.lean_project}")
        return 1
    _out(f"✓ Lean 项目：{cfg.lean_project}")
    if not cfg.lake:
        _out("✗ 找不到 lake（请在配置里写明 lake 路径）")
        return 1
    _out(f"✓ lake：{' '.join(cfg.lake)}")
    try:
        ver = subprocess.run([*cfg.lake, "env", "lean", "--version"], cwd=cfg.lean_project, capture_output=True, text=True, timeout=120)
        _out(f"  Lean 版本：{(ver.stdout or ver.stderr).strip()}")
    except Exception as e:  # noqa: BLE001
        _out(f"✗ 无法运行 lake：{e}")
        return 1
    _out("… 正在测试 import Mathlib（首次可能需要一两分钟）")
    res = run_source(cfg, "import Mathlib\n\nexample : (2 : ℝ) + 2 = 4 := by norm_num\n", stem="Doctor")
    if res.errors or res.timed_out:
        ok = False
        _out("✗ Mathlib 测试失败：")
        for m in res.errors[:5]:
            _out("  " + m.short())
        _out("  建议：在 Lean 项目目录运行 `lake exe cache get` 然后 `lake build`。")
    else:
        _out("✓ Mathlib 可用")
    return 0 if ok else 1


def cmd_import(args) -> int:
    cfg, bank, _ = _ctx(args)
    rules = load_rules(cfg.data_dir / "errors.toml")
    files = expand_paths([Path(p) for p in args.paths])
    if not files:
        _out("没有找到可导入的文件（支持 .lean / .md）。")
        return 1
    added = skipped = failed = 0
    for f in files:
        problems, warns = load_any(f, args.set)
        for w in warns:
            _out(f"⚠ {w}")
        for p in problems:
            label = f"{p.key}  {p.title}"
            code = "\n".join([p.statement, *p.shared, p.solution or ""])
            flags = scan(code)
            if flags and not args.allow_unsafe:
                _out(f"✗ {label}：包含可能执行代码的写法（{'；'.join(flags)}）。确认可信后加 --allow-unsafe 重新导入。")
                failed += 1
                continue
            if p.key in bank.problems and not args.replace:
                _out(f"- {label}：已存在，跳过（加 --replace 覆盖）")
                skipped += 1
                continue
            if args.no_compile:
                p.verified = "unverified"
            else:
                _out(f"… 校验 {label}")
                ok, msg = check_statement(cfg, p)
                if not ok:
                    _out(f"✗ {label}：{msg}")
                    p.verified = "failed"
                    failed += 1
                    if not args.keep_failed:
                        continue
                else:
                    p.verified = "statement_ok"
                    if p.solution:
                        ok2, msg2 = check_solution(cfg, p, rules)
                        if ok2:
                            p.verified = "solution_ok"
                        else:
                            _out(f"⚠ {label}：参考证明未通过，题目仍会导入，但不会展示该参考证明。\n  {msg2}")
                            p.notes = (p.notes + "\n参考证明未通过校验。").strip()
                            p.solution = None
            bank.add(p, replace=args.replace)
            added += 1
            _out(f"✓ {label}  [{p.verified}]")
    bank.save()
    _out(f"\n导入完成：新增/更新 {added}，跳过 {skipped}，失败 {failed}。题库共 {len(bank.problems)} 题。")
    return 0 if failed == 0 else 2


def cmd_list(args) -> int:
    _, bank, prog = _ctx(args)
    if not bank.problems:
        _out("题库是空的。先导入题目：lean-trainer import problems/core")
        return 0
    for s in bank.sets():
        if args.set and s != args.set:
            continue
        _out(f"\n[{s}]")
        for p in bank.ordered():
            if p.problem_set != s:
                continue
            rec = prog.records.get(p.key)
            mark = {"passed": "✓", "started": "…"}.get(rec.status if rec else "new", " ")
            cur = " ←当前" if prog.current == p.key else ""
            _out(f"  {mark} {p.id:<6} {STARS.get(p.level, '★'):<4} {p.title}{cur}")
    return 0


def _start(cfg: Config, bank: Bank, prog: Progress, p: Problem, force: bool = False) -> int:
    path = _exercise_file(cfg, p)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not force:
        _out(f"继续练习（文件已存在）：{path}")
    else:
        path.write_text(p.exercise_source(), encoding="utf-8", newline="\n")
        _out(f"已生成练习文件：{path}")
    rec = prog.get(p.key)
    rec.file = str(path)
    if rec.status == "new":
        rec.status = "started"
    prog.current = p.key
    prog.save()
    _out("")
    _out(f"题目 {p.id} {STARS.get(p.level, '★')}  {p.title}")
    if p.desc:
        _out(f"  {p.desc}")
    _out("\n写完证明后运行：lean-trainer check     需要提示：lean-trainer hint")
    _open(cfg, path)
    return 0


def cmd_next(args) -> int:
    cfg, bank, prog = _ctx(args)
    for p in bank.ordered():
        if args.set and p.problem_set != args.set:
            continue
        if prog.get(p.key).status != "passed":
            return _start(cfg, bank, prog, p)
    _out("🎉 这个范围内的题目都通过了！可以导入更多题目。")
    return 0


def cmd_start(args) -> int:
    cfg, bank, prog = _ctx(args)
    return _start(cfg, bank, prog, _resolve(bank, prog, args.problem))


def cmd_reset(args) -> int:
    cfg, bank, prog = _ctx(args)
    return _start(cfg, bank, prog, _resolve(bank, prog, args.problem), force=True)


def cmd_check(args) -> int:
    cfg, bank, prog = _ctx(args)
    p = _resolve(bank, prog, args.problem)
    path = Path(args.file) if args.file else _exercise_file(cfg, p)
    if not path.is_file():
        _out(f"找不到练习文件：{path}。先运行 lean-trainer start {p.id}")
        return 1
    rules = load_rules(cfg.data_dir / "errors.toml")
    _out(f"… 正在用本机 Lean 检查 {p.key}")
    v = judge_source(cfg, p, path.read_text(encoding="utf-8"), rules)
    rec = prog.get(p.key)
    rec.attempts += 1
    if v.passed:
        prog.mark_passed(p.key)
        prog.save()
        _out(f"✅ {v.reason}  题目 {p.id} 完成（第 {rec.attempts} 次检查）。")
        if v.axioms:
            _out(f"   使用的公理：{', '.join(v.axioms)}")
        _out("   下一题：lean-trainer next")
        return 0
    prog.note_errors(p.key, v.error_kinds)
    prog.save()
    _out(f"❌ {v.reason}")
    seen: set[str] = set()
    for msg, rule in v.explained[:6]:
        _out("")
        _out("  " + msg.short().replace("\n", "\n  "))
        if rule and rule.id not in seen:
            seen.add(rule.id)
            _out(f"  💡 {rule.explain}")
            if rule.suggest:
                _out(f"     建议：{rule.suggest}")
    if rec.hints_shown < len(p.hints):
        _out(f"\n还有 {len(p.hints) - rec.hints_shown} 级提示可用：lean-trainer hint")
    return 1


def cmd_hint(args) -> int:
    _, bank, prog = _ctx(args)
    p = _resolve(bank, prog, args.problem)
    rec = prog.get(p.key)
    if not p.hints:
        _out("这道题没有预置提示。可以试试 `exact?` / `apply?`，或看看报错解释。")
        return 0
    if args.all:
        rec.hints_shown = len(p.hints)
    elif rec.hints_shown < len(p.hints):
        rec.hints_shown += 1
    prog.save()
    for i, h in enumerate(p.hints[: rec.hints_shown], 1):
        _out(f"[L{i}] {h}")
    if rec.hints_shown >= len(p.hints):
        _out("\n（提示已全部给出。实在卡住可以 `lean-trainer solution` 看参考证明。）")
    return 0


def cmd_solution(args) -> int:
    _, bank, prog = _ctx(args)
    p = _resolve(bank, prog, args.problem)
    if not p.solution:
        _out("这道题没有（通过校验的）参考证明。")
        return 0
    if not args.yes:
        ans = input("看答案会记录在进度里。确定要看吗？[y/N] ").strip().lower()
        if ans not in ("y", "yes"):
            return 0
    prog.get(p.key).viewed_solution = True
    prog.save()
    tag = "" if p.verified == "solution_ok" else "（注意：此参考证明尚未在你的 Lean 上编译校验）"
    _out(f"参考证明 {tag}\n")
    _out(p.statement)
    _out(p.solution)
    _out("\n建议：关掉答案，自己重写一遍再 check。")
    return 0


def cmd_progress(args) -> int:
    _, bank, prog = _ctx(args)
    total = len(bank.problems)
    passed = [k for k in bank.order if prog.records.get(k) and prog.records[k].status == "passed"]
    _out(f"已通过 {len(passed)} / {total}")
    for s in bank.sets():
        keys = [p.key for p in bank.ordered() if p.problem_set == s]
        n = sum(1 for k in keys if k in passed)
        bar = "█" * round(20 * n / max(1, len(keys)))
        _out(f"  {s:<16} {bar:<20} {n}/{len(keys)}")
    if prog.current:
        _out(f"当前题目：{prog.current}")
    if prog.error_counts:
        top = sorted(prog.error_counts.items(), key=lambda kv: -kv[1])[:5]
        _out("常见错误类型：" + "，".join(f"{k}×{v}" for k, v in top))
    sol = [k for k, r in prog.records.items() if r.viewed_solution]
    if sol:
        _out("看过答案的题（建议重做）：" + "，".join(sol))
    return 0


def cmd_remove_set(args) -> int:
    _, bank, _ = _ctx(args)
    n = bank.remove_set(args.set)
    bank.save()
    _out(f"已从题库移除题集 {args.set} 的 {n} 道题（练习进度保留）。")
    return 0


# ---------------------------------------------------------------- 参数解析


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="lean-trainer", description="离线 Lean 4 练习器（运行时不需要大模型）")
    ap.add_argument("--config", help="配置文件路径")
    ap.add_argument("--version", action="version", version=f"lean-trainer {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="生成配置文件")
    s.add_argument("--lean-project", required=True, help="能 import Mathlib 的 Lake 项目目录")
    s.add_argument("--lake", help="lake 可执行文件路径（默认在 PATH 中查找）")
    s.add_argument("--data-dir", help="题库与进度存放目录（可放同步盘）")
    s.add_argument("--output", help="配置文件写到哪里（默认用户数据目录）")
    s.add_argument("--force", action="store_true")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("doctor", help="检查 lake / Lean / Mathlib")
    s.set_defaults(func=cmd_doctor)

    s = sub.add_parser("import", help="导入题目（.lean 格式1 / .md 格式3，可传目录）")
    s.add_argument("paths", nargs="+")
    s.add_argument("--set", help="指定题集名（默认取 @set 或文件名）")
    s.add_argument("--replace", action="store_true", help="覆盖同名题目")
    s.add_argument("--no-compile", action="store_true", help="跳过 Lean 校验（快速导入）")
    s.add_argument("--keep-failed", action="store_true", help="陈述校验失败也导入")
    s.add_argument("--allow-unsafe", action="store_true", help="允许包含 #eval 等可执行代码的题目")
    s.set_defaults(func=cmd_import)

    s = sub.add_parser("list", help="列出题目")
    s.add_argument("--set")
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("next", help="开始下一道未通过的题")
    s.add_argument("--set")
    s.set_defaults(func=cmd_next)

    for name, fn, h in (("start", cmd_start, "开始指定题目"), ("reset", cmd_reset, "重新生成练习文件（丢弃修改）")):
        s = sub.add_parser(name, help=h)
        s.add_argument("problem", nargs="?" if name == "reset" else None)
        s.set_defaults(func=fn)

    s = sub.add_parser("check", help="用本机 Lean 判题")
    s.add_argument("problem", nargs="?")
    s.add_argument("--file", help="检查指定文件（默认当前题的练习文件）")
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("hint", help="显示下一级提示")
    s.add_argument("problem", nargs="?")
    s.add_argument("--all", action="store_true")
    s.set_defaults(func=cmd_hint)

    s = sub.add_parser("solution", help="查看参考证明")
    s.add_argument("problem", nargs="?")
    s.add_argument("-y", "--yes", action="store_true")
    s.set_defaults(func=cmd_solution)

    s = sub.add_parser("progress", help="查看进度")
    s.set_defaults(func=cmd_progress)

    s = sub.add_parser("remove-set", help="从题库删除一个题集")
    s.add_argument("set")
    s.set_defaults(func=cmd_remove_set)
    return ap


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except ConfigError as e:
        _out(f"✗ {e}")
        return 1
    except KeyboardInterrupt:
        return 130
