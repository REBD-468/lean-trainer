"""命令行入口：lean-trainer <命令>。运行时完全离线，不调用任何大模型。"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import __version__, actions, bundled, sysinfo
from .config import Config, ConfigError, default_data_dir, load_config, write_config
from .errors import load_rules
from .importers import expand_paths, load_any
from .judge import check_solution, check_statement
from .model import Problem
from .templates import TemplateError, bindings_key, concrete, is_template, validate
from .project import ENV_ERROR_RE, describe_problems, find_candidates, inspect
from .runner import run_source
from .safety import scan
from .store import Bank, Progress

STARS = {1: "★", 2: "★★", 3: "★★★"}


def _out(s: str = "") -> None:
    try:
        print(s, flush=True)
    except UnicodeEncodeError:  # 老式 Windows 控制台
        enc = sys.stdout.encoding or "utf-8"
        print(s.encode(enc, "replace").decode(enc, "replace"), flush=True)


def _ctx(args) -> tuple[Config, Bank, Progress]:
    cfg = load_config(args.config)
    return cfg, Bank(cfg.bank_file), Progress(cfg.progress_file)


def _resolve(bank: Bank, prog: Progress, ref: str | None) -> Problem:
    return actions.resolve(bank, prog, ref)


# ---------------------------------------------------------------- 命令实现


def _suggest_candidates(proj: Path) -> None:
    cands = [c for c in find_candidates(proj) if c != proj]
    if cands:
        _out("  在它下面找到了这些依赖 Mathlib 的 Lake 项目，lean_project 应该填其中一个：")
        for c in cands:
            _out(f"    {c}")
    else:
        _out("  没有在它下面找到依赖 Mathlib 的 Lake 项目。创建方法：")
        _out("    lake +leanprover-community/mathlib4:lean-toolchain new practice math")
        _out("    cd practice && lake exe cache get && lake build")


def cmd_init(args) -> int:
    proj = Path(args.lean_project).expanduser()
    info = inspect(proj)
    problems = describe_problems(info)
    if not info.exists or info.lakefile is None:
        for m in problems:
            _out(f"✗ {m}")
        _suggest_candidates(proj)
        return 1
    for m in problems:
        _out(f"⚠ {m}")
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
    info = inspect(cfg.lean_project)
    if info.lakefile is None:
        _out(f"✗ Lean 项目：{cfg.lean_project}")
        for m in describe_problems(info):
            _out(f"  {m}")
        _suggest_candidates(cfg.lean_project)
        _out("  改好后重新运行：lean-trainer init --lean-project <正确路径> --force")
        return 1
    _out(f"✓ Lean 项目：{cfg.lean_project}（{info.lakefile.name}）")
    if info.toolchain:
        _out(f"  项目 Lean 版本：{info.toolchain}")
    mark = "⚠" if info.ok else "✗"  # 只缺编译缓存时仍继续做 import 测试
    for m in describe_problems(info):
        _out(f"{mark} {m}")
    ok = info.ok
    if not cfg.lake:
        _out("✗ 找不到 lake（请在配置里写明 lake 路径）")
        return 1
    _out(f"✓ lake：{' '.join(cfg.lake)}")
    try:
        ver = subprocess.run([*cfg.lake, "env", "lean", "--version"], cwd=cfg.lean_project, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        _out(f"  Lean 版本：{(ver.stdout or ver.stderr).strip()}")
    except Exception as e:  # noqa: BLE001
        _out(f"✗ 无法运行 lake：{e}")
        return 1
    if not ok:
        _out("先解决上面的问题，再运行 lean-trainer doctor。")
        return 1
    m = sysinfo.memory()
    if m:
        avail = f"，当前可用 {sysinfo.fmt_gb(m.available)}" if m.available else ""
        mark = "⚠" if m.total < 12 * sysinfo.GB else "✓"
        _out(f"{mark} 内存：共 {sysinfo.fmt_gb(m.total)}{avail}")
        if m.total < 12 * sysinfo.GB:
            _out("  每加载一次 Mathlib 要占几个 GB。内存较小时，请避免在 VS Code 加载同一个文件的同时判题。")
    procs = sysinfo.lean_processes()
    if procs and procs.count:
        extra = f"，合计约 {sysinfo.fmt_gb(procs.memory)}" if procs.memory else ""
        _out(f"⚠ 本机已有 {procs.count} 个 lean 进程在运行{extra}（VS Code 打开的 Lean 文件、或之前残留的进程）")
    _out(f"… 正在测试 import Mathlib（最多等 {cfg.timeout_sec} 秒）")
    res = run_source(cfg, "import Mathlib\n\nexample : (2 : ℝ) + 2 = 4 := by norm_num\n", stem="Doctor")
    if res.timed_out:
        ok = False
        _out(f"✗ 超过 {cfg.timeout_sec} 秒仍未完成。{sysinfo.resource_note()}")
        _out("  先关掉 VS Code 和任务管理器里残留的 lean.exe 再试；若仍然超时，可能是杀毒软件在逐个扫描 Mathlib 文件。")
    elif res.errors:
        ok = False
        _out("✗ Mathlib 测试失败：")
        for m_ in res.errors[:5]:
            _out("  " + m_.short())
        _out("  建议：在 Lean 项目目录运行 `lake exe cache get` 然后 `lake build`。")
    else:
        t = res.elapsed
        if t <= 60:
            _out(f"✓ Mathlib 可用（加载耗时 {t:.0f} 秒）")
        else:
            _out(f"⚠ Mathlib 可用，但加载耗时 {t:.0f} 秒，偏慢。每次判题都要花这么久。")
            _out("  常见原因：内存不足（与 VS Code 同时加载）、杀毒软件实时扫描 .lake 目录、机械硬盘。")
    return 0 if ok else 1


def cmd_import(args) -> int:
    cfg, bank, _ = _ctx(args)
    rules = load_rules(cfg.data_dir / "errors.toml")
    paths = [Path(p) for p in args.paths]
    if args.builtin:
        sets = bundled.builtin_problem_sets()
        if not sets:
            _out("✗ 这个安装方式没有附带内置题库。请从源码目录运行，或下载 exe 版本。")
            return 1
        paths += sets
    if not paths:
        _out("请指定要导入的文件或目录，或者用 --builtin 导入内置题库。")
        return 1
    files = expand_paths(paths)
    if not files:
        _out("没有找到可导入的文件（支持 .lean / .json / .yaml / .md）。")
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
            try:
                validate(p)
            except TemplateError as e:
                _out(f"✗ {label}：模板错误：{e}")
                failed += 1
                continue
            if p.key in bank.problems and not args.replace:
                _out(f"- {label}：已存在，跳过（加 --replace 覆盖）")
                skipped += 1
                continue
            if args.no_compile:
                p.verified = "unverified"
            else:
                q = concrete(p)  # 模板题用默认参数实例化后校验
                _out(f"… 校验 {label}" + (f"（默认参数 {bindings_key(q.bindings)}）" if is_template(p) else ""))
                ok, msg = check_statement(cfg, q)
                if not ok and ENV_ERROR_RE.search(msg):
                    _out(f"✗ Lean 环境有问题，导入中止（不是题目的错）：\n{msg}")
                    _out("  请先运行 lean-trainer doctor 按提示修好环境，再重新导入。")
                    return 3
                if not ok:
                    _out(f"✗ {label}：{msg}")
                    p.verified = "failed"
                    failed += 1
                    if not args.keep_failed:
                        continue
                else:
                    p.verified = "statement_ok"
                    if p.solution:
                        ok2, msg2 = check_solution(cfg, q, rules)
                        if ok2:
                            p.verified = "solution_ok"
                        else:
                            _out(f"⚠ {label}：参考证明未通过，题目仍会导入，但不会展示该参考证明。\n  {msg2}")
                            p.notes = (p.notes + "\n参考证明未通过校验。").strip()
                            p.solution = None
                            if is_template(p):
                                _out("  （没有可用的参考证明，这道题暂时无法生成变式）")
            if args.replace:
                bank.remove_variants(p.key)
            bank.add(p, replace=args.replace)
            added += 1
            _out(f"✓ {label}  [{p.verified}]" + ("  ↻ 可生成变式" if is_template(p) and p.solution else ""))
    bank.save()
    _out(f"\n导入完成：新增/更新 {added}，跳过 {skipped}，失败 {failed}。题库共 {len(bank.bases())} 题。")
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
        for p in bank.bases():
            if p.problem_set != s:
                continue
            rec = prog.records.get(p.key)
            mark = {"passed": "✓", "started": "…"}.get(rec.status if rec else "new", " ")
            cur = " ←当前" if prog.current == p.key else ""
            extra = ""
            if is_template(p):
                vs = bank.variants_of(p.key)
                done = sum(1 for v in vs if prog.records.get(v.key) and prog.records[v.key].status == "passed")
                extra = f"  ↻ 变式 {done}/{len(vs)}" if vs else "  ↻"
                if prog.current and prog.current.startswith(p.key + "~"):
                    cur = f" ←当前（变式 {prog.current.split('/', 1)[1]}）"
            _out(f"  {mark} {p.id:<6} {STARS.get(p.level, '★'):<4} {p.title}{extra}{cur}")
    return 0


def _start(cfg: Config, bank: Bank, prog: Progress, p: Problem, force: bool = False) -> int:
    r = actions.start(cfg, prog, p, force=force)
    _out(f"已生成练习文件：{r.path}" if r.created else f"继续练习（文件已存在）：{r.path}")
    _out("")
    _out(f"题目 {p.id} {STARS.get(p.level, '★')}  {p.title}")
    if p.variant_of:
        _out(f"  （{p.variant_of} 的变式，参数 {bindings_key(p.bindings)}）")
    if p.desc:
        _out(f"  {p.desc}")
    _out("\n写完证明后运行：lean-trainer check     需要提示：lean-trainer hint")
    actions.open_in_code(cfg, r.path)
    return 0


def cmd_next(args) -> int:
    cfg, bank, prog = _ctx(args)
    for p in bank.bases():
        if args.set and p.problem_set != args.set:
            continue
        if prog.get(p.key).status != "passed":
            return _start(cfg, bank, prog, concrete(p))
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
    _out(f"… 正在用本机 Lean 检查 {p.key}")
    r = actions.check(cfg, bank, prog, p, Path(args.file) if args.file else None)
    if r.passed:
        _out(f"✅ {r.reason}  题目 {p.id} 完成（第 {r.attempts} 次检查，用时 {r.elapsed:.0f} 秒）。")
        if r.axioms:
            _out(f"   使用的公理：{', '.join(r.axioms)}")
        if r.can_variant:
            _out("   换一组参数再练一次：lean-trainer variant      下一题：lean-trainer next")
        else:
            _out("   下一题：lean-trainer next")
        return 0
    _out(f"❌ {r.reason}  （用时 {r.elapsed:.0f} 秒）")
    for m in r.messages[:6]:
        _out("")
        loc = f"第 {m.line} 行第 {m.col + 1} 列 " if m.line else ""
        _out("  " + f"{loc}[{m.severity}] {m.text}".replace("\n", "\n  "))
        if m.explain:
            _out(f"  💡 {m.explain}")
            if m.suggest:
                _out(f"     建议：{m.suggest}")
    if r.hints_left:
        _out(f"\n还有 {r.hints_left} 级提示可用：lean-trainer hint")
    return 1


def cmd_hint(args) -> int:
    _, bank, prog = _ctx(args)
    p = _resolve(bank, prog, args.problem)
    if not p.hints:
        _out("这道题没有预置提示。可以试试 `exact?` / `apply?`，或看看报错解释。")
        return 0
    shown = actions.next_hint(prog, p, show_all=args.all)
    for i, h in enumerate(shown, 1):
        _out(f"[L{i}] {h}")
    if len(shown) >= len(p.hints):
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
    text = actions.reveal_solution(prog, p)
    tag = "" if p.verified == "solution_ok" else "（注意：此参考证明尚未在你的 Lean 上编译校验）"
    _out(f"参考证明 {tag}\n")
    _out(text)
    _out("\n建议：关掉答案，自己重写一遍再 check。")
    return 0


def cmd_variant(args) -> int:
    cfg, bank, prog = _ctx(args)
    try:
        v = actions.make_variant(cfg, bank, prog, args.problem, seed=args.seed, tries=args.tries, log=_out)
    except actions.ActionError as e:
        _out(str(e))
        return 1
    if v is None:
        _out("没能生成可用的变式（尝试的参数组合下参考证明都没通过）。可以加 --tries 多试几组，或检查题目模板。")
        return 1
    return _start(cfg, bank, prog, v)


def cmd_progress(args) -> int:
    _, bank, prog = _ctx(args)
    bases = bank.bases()

    def passed(key: str) -> bool:
        r = prog.records.get(key)
        return bool(r and r.status == "passed")

    n_pass = sum(1 for p in bases if passed(p.key))
    _out(f"已通过 {n_pass} / {len(bases)}")
    for s in bank.sets():
        keys = [p.key for p in bases if p.problem_set == s]
        n = sum(1 for k in keys if passed(k))
        bar = "█" * round(20 * n / max(1, len(keys)))
        _out(f"  {s:<16} {bar:<20} {n}/{len(keys)}")
    variants = [p for p in bank.ordered() if p.variant_of]
    if variants:
        _out(f"变式题：已通过 {sum(1 for v in variants if passed(v.key))} / 已生成 {len(variants)}")
    if prog.current:
        _out(f"当前题目：{prog.current}")
    if prog.error_counts:
        top = sorted(prog.error_counts.items(), key=lambda kv: -kv[1])[:5]
        _out("常见错误类型：" + "，".join(f"{k}×{v}" for k, v in top))
    sol = [k for k, r in prog.records.items() if r.viewed_solution]
    if sol:
        _out("看过答案的题（建议重做）：" + "，".join(sol))
    return 0


def cmd_export(args) -> int:
    from . import exporters

    _, bank, _ = _ctx(args)
    sets = bank.sets()
    if not sets:
        _out("题库是空的，没有可导出的题目。")
        return 1
    chosen = args.set or []
    for s in chosen:
        if s not in sets:
            _out(f"✗ 题库里没有题集 {s}。现有题集：{', '.join(sets)}")
            return 1
    chosen = chosen or sets
    problems = [p for p in bank.bases() if p.problem_set in chosen]
    out = Path(args.output)

    if args.format in ("json", "yaml"):
        if len(chosen) > 1:
            _out(f"✗ JSON/YAML 一次导出一个题集，请用 --set 指定（现有：{', '.join(chosen)}）")
            return 1
        data = exporters.to_data(problems, chosen[0])
        try:
            text = exporters.dump_json(data) if args.format == "json" else exporters.dump_yaml(data)
        except RuntimeError as e:
            _out(f"✗ {e}")
            return 1
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8", newline="\n")
        _out(f"✓ 已导出 {len(problems)} 道题到 {out}（可用 lean-trainer import 再导入）")
        return 0

    # lean4game
    if out.exists() and any(out.iterdir()) and not args.force:
        _out(f"✗ 目录 {out} 不是空的。换一个目录，或加 --force 覆盖其中的同名文件。")
        return 1
    try:
        g = exporters.build_game(problems, chosen, title=args.title, include_unsolved=args.include_unsolved)
    except ValueError as e:
        _out(f"✗ {e}")
        return 1
    exporters.write_files(out, g.files)
    n = sum(len(w.problems) for w in g.worlds)
    _out(f"✓ 已导出 {len(g.worlds)} 个世界、{n} 关到 {out}")
    for w in g.worlds:
        _out(f"  {w.ident}（{w.title}）：{len(w.problems)} 关")
    if g.skipped:
        _out(f"  跳过 {len(g.skipped)} 道没有通过校验的参考证明的题（加 --include-unsolved 可用 sorry 导出）：")
        for s_ in g.skipped:
            _out(f"    {s_}")
    _out(f"使用方法见 {out / 'LEAN_TRAINER_EXPORT.md'}")
    return 0


def _ask(prompt: str) -> str | None:
    try:
        return input(prompt).strip().strip('"').strip("'")
    except EOFError:
        return None


def cmd_quickstart(args) -> int:
    """首次使用向导：配置 Lean 项目 → 导入内置题库 → 打开网页。双击 exe 时运行的就是它。"""
    _out(f"lean-trainer {__version__} · 离线 Lean 4 练习器")
    _out("")
    if args.config and not Path(args.config).exists():
        cfg = Config()  # 指定的配置文件还不存在：向导会创建它
    else:
        cfg = load_config(args.config)
    info = inspect(cfg.lean_project) if cfg.lean_project else None
    if info is None or info.lakefile is None:
        _out("第一次使用，需要告诉我你的 Lean 项目在哪里。")
        _out("它是用 `lake new 名字 math` 创建的文件夹，里面有 lakefile.toml 和 .lake 文件夹。")
        _out("可以把文件夹从资源管理器拖进这个窗口，再按回车。")
        target = None
        for _ in range(3):
            ans = _ask("\nLean 项目路径：")
            if not ans:
                break
            proj = Path(ans).expanduser()
            info = inspect(proj)
            if info.lakefile is not None:
                target = proj
                break
            for m in describe_problems(info):
                _out(f"✗ {m}")
            _suggest_candidates(proj)
        if target is None:
            _out("\n没有完成配置。准备好 Lean 项目后再运行一次即可。")
            return 1
        for m in describe_problems(info):
            _out(f"⚠ {m}")
        conf_path = Path(args.config) if args.config else default_data_dir() / "config.toml"
        write_config(conf_path, str(target).replace("\\", "/"))
        _out(f"✓ 已保存配置：{conf_path}")
        cfg = load_config(args.config)
    if not cfg.lake:
        _out("✗ 找不到 lake。请先安装 elan（Lean 的安装器），然后重新运行。安装说明：docs/INSTALL-Windows.md")
        return 1
    bank = Bank(cfg.bank_file)
    if not bank.problems:
        _out("\n正在导入内置题库（先跳过 Lean 校验，几秒就好）…")
        ns = argparse.Namespace(
            config=args.config, paths=[], builtin=True, set=None, replace=False,
            no_compile=True, keep_failed=False, allow_unsafe=False,
        )
        cmd_import(ns)
        _out("提示：之后可以运行 `lean-trainer import --builtin --replace` 用本机 Lean 校验全部参考证明（需要几分钟）。")
    _out("")
    from .web import serve

    return serve(args.config, port=args.port, open_browser=not args.no_browser, out=_out)


def cmd_serve(args) -> int:
    from .web import serve

    return serve(args.config, port=args.port, open_browser=not args.no_browser, out=_out)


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

    s = sub.add_parser("import", help="导入题目（.lean 格式1 / .json .yaml 格式2 / .md 格式3，可传目录）")
    s.add_argument("paths", nargs="*")
    s.add_argument("--builtin", action="store_true", help="导入程序自带的题库（problems/ 下的全部题集）")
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

    s = sub.add_parser("variant", help="为模板题生成一道新变式（参考证明先用本机 Lean 验证）")
    s.add_argument("problem", nargs="?", help="题目编号（默认当前题）")
    s.add_argument("--seed", type=int, help="随机种子（便于复现）")
    s.add_argument("--tries", type=int, default=3, help="最多尝试几组参数（默认 3）")
    s.set_defaults(func=cmd_variant)

    s = sub.add_parser("progress", help="查看进度")
    s.set_defaults(func=cmd_progress)

    s = sub.add_parser("export", help="导出题库：json / yaml（可再导入），或 game（lean4game 关卡）")
    s.add_argument("--format", choices=["json", "yaml", "game"], required=True)
    s.add_argument("-o", "--output", required=True, help="输出文件（json/yaml）或目录（game）")
    s.add_argument("--set", action="append", help="只导出指定题集，可重复")
    s.add_argument("--title", default="Lean 练习", help="游戏标题（game）")
    s.add_argument("--include-unsolved", action="store_true", help="没有参考证明的题也导出，示范证明用 sorry（game）")
    s.add_argument("--force", action="store_true", help="输出目录非空时仍然写入（game）")
    s.set_defaults(func=cmd_export)

    s = sub.add_parser("quickstart", help="首次使用向导：配置 Lean 项目、导入内置题库并打开网页（双击 exe 时运行）")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-browser", action="store_true")
    s.set_defaults(func=cmd_quickstart)

    s = sub.add_parser("serve", help="启动本地网页界面（只在本机可访问）")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    s.set_defaults(func=cmd_serve)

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
    double_clicked = argv is None and len(sys.argv) == 1 and bundled.is_frozen()
    if double_clicked:
        argv = ["quickstart"]  # 双击 exe：直接进入向导
    args = build_parser().parse_args(argv)
    try:
        code = int(args.func(args) or 0)
    except ConfigError as e:
        _out(f"✗ {e}")
        code = 1
    except KeyboardInterrupt:
        code = 130
    if double_clicked and code not in (0, 130):
        _ask("\n按回车键关闭窗口…")  # 双击运行时窗口会立刻关闭，留住它让用户看到出错信息
    return code
