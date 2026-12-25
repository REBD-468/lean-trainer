"""把 lean-trainer 打包成单个可执行文件（Windows 上得到 dist/lean-trainer.exe）。

用法（在仓库根目录）：
    pip install -e ".[dev]" pyinstaller
    python packaging/build.py

PyInstaller 不能跨平台打包：要得到 Windows 的 exe，就得在 Windows 上运行本脚本。
仓库里的 GitHub Actions（.github/workflows/release.yml）会在 Windows 上自动完成。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# CI 的 Windows 机器默认用 cp1252 输出，打印中文会崩溃；统一改成 UTF-8
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    try:
        import PyInstaller.__main__
    except ImportError:
        print("需要先安装 PyInstaller：pip install pyinstaller")
        return 1
    sep = os.pathsep  # --add-data 的分隔符：Windows 是 ; 其他系统是 :
    args = [
        str(ROOT / "packaging" / "entry.py"),
        "--name", "lean-trainer",
        "--onefile",
        "--console",
        "--noconfirm",
        "--clean",
        "--paths", str(ROOT / "src"),
        "--collect-submodules", "lean_trainer",
        "--collect-data", "lean_trainer",
        "--add-data", f"{ROOT / 'problems'}{sep}problems",
        "--add-data", f"{ROOT / 'examples'}{sep}examples",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build" / "pyinstaller"),
        "--specpath", str(ROOT / "build"),
    ]
    try:
        import yaml  # noqa: F401  有 pyyaml 就一起打包，exe 也能导入 YAML

        args += ["--hidden-import", "yaml"]
    except ImportError:
        print("提示：没有安装 pyyaml，打包出的程序将不支持 YAML 导入/导出。")
    PyInstaller.__main__.run(args)
    exe = ROOT / "dist" / ("lean-trainer.exe" if sys.platform == "win32" else "lean-trainer")
    print(f"\n完成：{exe}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
