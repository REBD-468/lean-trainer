"""测试用的假 lake：模拟 `lake env lean <file>` 的输出格式，不需要真的安装 Lean。

规则：含 sorry → 警告 + sorryAx；含 BAD → unknown identifier 错误；含 NONLIN → linarith failed。
"""

import re
import sys

sys.stdout.reconfigure(encoding="utf-8")

args = sys.argv[1:]
if args[:2] == ["env", "lean"] and len(args) >= 3 and args[2] == "--version":
    print("Lean (version 4.99.0, fake)")
    sys.exit(0)
if args[:2] != ["env", "lean"] or len(args) < 3:
    print("fake lake: unsupported", args, file=sys.stderr)
    sys.exit(2)

path = args[2]
src = open(path, encoding="utf-8").read()
import os

if os.environ.get("FAKE_LAKE_HANG"):
    # 模拟“lake 启动的 lean 卡住”：起一个长时间运行的子进程，并把它的 pid 写到文件里
    import subprocess

    print("fake lake: hanging", flush=True)  # 让进度里能看到“已收到输出”
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    open(os.environ["FAKE_LAKE_HANG"], "w").write(str(child.pid))
    child.wait()
    sys.exit(0)

if os.environ.get("FAKE_LAKE_NO_MATHLIB") and "import Mathlib" in src:
    # 模拟真机日志：项目路径不对时的输出
    print(f"{path}:1:0: error: unknown module prefix 'Mathlib'\n\nNo directory 'Mathlib' or file 'Mathlib.olean' in the search path entries:\nc:\\toolchain\\lib\\lean")
    sys.exit(1)
clean = re.sub(r"/-.*?-/", lambda m: "\n" * m.group(0).count("\n"), src, flags=re.S)
clean = re.sub(r"--[^\n]*", "", clean)
lines = clean.splitlines()
failed = False
uses_sorry = False
for i, ln in enumerate(lines, 1):
    if re.search(r"\bsorry\b", ln):
        uses_sorry = True
        print(f"{path}:{i}:8: warning: declaration uses 'sorry'")
    if "BAD" in ln:
        failed = True
        print(f"{path}:{i}:2: error(lean.unknownIdentifier): unknown identifier 'BAD'")
    if re.search(r"\bX5\b", ln):  # 用于测试：某组参数下参考证明失败
        failed = True
        print(f"{path}:{i}:2: error: unknown identifier 'X5'")
    if "NONLIN" in ln:
        failed = True
        print(f"{path}:{i}:2: error: linarith failed to find a contradiction\ncase a\nx : ℝ\n⊢ False")
for m in re.finditer(r"#print axioms (\S+)", clean):
    ax = "propext, sorryAx" if uses_sorry else "propext, Classical.choice, Quot.sound"
    print(f"'{m.group(1)}' depends on axioms: [{ax}]")
sys.exit(1 if failed else 0)
