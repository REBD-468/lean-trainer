"""用真实的 Lean + Mathlib 把练习器的主要流程跑一遍（给 CI 用，也可以在本机手动运行）。

用法：
    python packaging/real_lean_check.py <Lean 项目目录> <工作目录>

检查内容：
1. doctor 通过；
2. 导入内置题库并逐题校验：有参考证明的题必须是 solution_ok，其余至少 statement_ok；
3. 判题的四种情况：还有 sorry / 证明写错 / 陈述被改（R 代替 ℝ）/ 证明正确；
4. 每道模板题都能生成至少一道变式（参考证明在该参数下编译通过）；
5. 记录真实 Lean 报错中没有被报错词典解释到的消息，供改进 data/errors.toml。

结果写到标准输出；在 GitHub Actions 里同时写入本次运行的摘要页。任何一项失败则退出码为 1。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

for _s in (sys.stdout, sys.stderr):  # Windows 默认编码打印中文会出错
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lean_trainer import actions  # noqa: E402
from lean_trainer.config import load_config  # noqa: E402
from lean_trainer.store import Bank, Progress  # noqa: E402
from lean_trainer.templates import is_template  # noqa: E402

results: list[tuple[str, bool, str]] = []
unexplained: list[str] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(("✓ " if ok else "✗ ") + name + (f"：{detail}" if detail else ""), flush=True)


def cli(conf: Path, *args: str, timeout: int = 7200) -> tuple[int, str]:
    p = subprocess.run(
        [sys.executable, "-m", "lean_trainer", "--config", str(conf), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    out = p.stdout + p.stderr
    print(out, flush=True)
    return p.returncode, out


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    proj, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    conf = work / "config.toml"
    lit = lambda p: "'" + str(p).replace("\\", "/") + "'"  # noqa: E731
    lake = os.environ.get("LEAN_TRAINER_LAKE", "")  # 测试时可指定；默认在 PATH 里找
    lake_line = f"lake = {lake}" if lake.startswith("[") else f"lake = {lit(lake) if lake else repr('')}"
    conf.write_text(
        f"lean_project = {lit(proj)}\n{lake_line}\ndata_dir = {lit(work / 'data')}\n"
        "timeout_sec = 900\nopen_with_code = false\n",
        encoding="utf-8",
    )
    t0 = time.monotonic()

    # 1. doctor
    rc, out = cli(conf, "doctor")
    record("doctor", rc == 0, "" if rc == 0 else "doctor 未通过，见上方输出")
    if rc != 0:
        return finish(t0)

    # 2. 导入并校验全部参考证明
    rc, out = cli(conf, "import", "--builtin", "--replace")
    bank_raw = json.loads((work / "data" / "bank.json").read_text(encoding="utf-8"))
    bad = []
    for p in bank_raw["problems"]:
        want = "solution_ok" if p.get("solution") else "statement_ok"
        if p["verified"] != want:
            bad.append(f"{p['id']}={p['verified']}")
    # 导入时参考证明没通过的题，solution 会被清空，状态为 statement_ok：用“参考证明未通过”的输出来识别
    failed_solutions = [ln for ln in out.splitlines() if "参考证明未通过" in ln]
    record(
        "导入内置题库并校验",
        rc == 0 and not bad and not failed_solutions,
        "；".join(bad + failed_solutions) or f"{len(bank_raw['problems'])} 题全部通过",
    )

    cfg = load_config(str(conf))
    bank, prog = Bank(cfg.bank_file), Progress(cfg.progress_file)

    # 3. 判题的四种情况
    for pid in ("1.1", "2.1", "3.2"):
        p = actions.resolve(bank, prog, pid)
        if not p.solution:
            record(f"判题 {pid}", False, "没有参考证明，无法测试")
            continue
        path = actions.start(cfg, prog, p, force=True).path

        r = actions.check(cfg, bank, prog, p)
        record(f"判题 {pid}：还有 sorry → 不通过", not r.passed and "sorry" in r.reason, r.reason)

        path.write_text(p.with_proof("  exact BAD_TACTIC_X"), encoding="utf-8")
        r = actions.check(cfg, bank, prog, p)
        explained = [m for m in r.messages if m.severity == "error" and m.explain]
        record(f"判题 {pid}：证明写错 → 不通过并给出解释", not r.passed and bool(explained), r.reason)
        unexplained.extend(m.text.splitlines()[0] for m in r.messages if m.severity == "error" and not m.rule_id)

        good = p.with_proof(p.solution)
        tampered = good.replace(p.statement, p.statement.replace("ℝ", "R", 1), 1) if "ℝ" in p.statement else None
        if tampered:
            path.write_text(tampered, encoding="utf-8")
            r = actions.check(cfg, bank, prog, p)
            ok = not r.passed and r.messages and r.messages[0].rule_id == "statement-changed" and "\\R" in r.messages[0].explain
            record(f"判题 {pid}：R 代替 ℝ → 指出位置", bool(ok), r.messages[0].explain if r.messages else r.reason)

        path.write_text(p.with_proof(p.solution), encoding="utf-8")
        r = actions.check(cfg, bank, prog, p)
        record(f"判题 {pid}：正确证明 → 通过", r.passed, f"用时 {r.elapsed:.0f} 秒；{r.reason}")

    # 4. 每道模板题生成变式
    for base in [p for p in bank.bases() if is_template(p)]:
        logs: list[str] = []
        try:
            v = actions.make_variant(cfg, bank, prog, base.key, seed=1, tries=6, log=logs.append)
        except actions.ActionError as e:
            v, logs = None, [str(e)]
        record(
            f"变式 {base.id}",
            v is not None,
            f"{v.id}（{', '.join(f'{k}={x}' for k, x in v.bindings.items())}）" if v else " / ".join(logs)[-300:],
        )
        failed_params = [ln for ln in logs if "不成立" in ln]
        if failed_params:
            print(f"  注意：{base.id} 有参数组合下参考证明不成立：{failed_params}", flush=True)

    return finish(t0)


def finish(t0: float) -> int:
    ok = all(r[1] for r in results)
    lines = [
        "## lean-trainer 真实 Lean 集成测试",
        "",
        f"结果：{'全部通过' if ok else '有失败项'}（{sum(r[1] for r in results)}/{len(results)}，用时 {time.monotonic() - t0:.0f} 秒）",
        "",
        "| 项目 | 结果 | 说明 |",
        "|---|---|---|",
    ]
    for name, good, detail in results:
        lines.append(f"| {name} | {'✅' if good else '❌'} | {detail.replace('|', '/').replace(chr(10), ' ')[:300]} |")
    if unexplained:
        lines += ["", "### 报错词典没有解释到的 Lean 报错", ""] + [f"- `{u[:200]}`" for u in sorted(set(unexplained))]
    text = "\n".join(lines) + "\n"
    print("\n" + text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
