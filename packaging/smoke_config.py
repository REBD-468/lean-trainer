"""为冒烟测试写一个配置文件：用 tests/fake_lake.py 代替真正的 lake。

用法：python packaging/smoke_config.py <配置文件> <工作目录>
"""

import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
conf, work = Path(sys.argv[1]), Path(sys.argv[2])
(work / "proj").mkdir(parents=True, exist_ok=True)
lit = lambda p: "'" + str(p).replace("\\", "/") + "'"  # noqa: E731  TOML 字面量字符串
conf.write_text(
    "\n".join(
        [
            f"lean_project = {lit(work / 'proj')}",
            f"lake = [{lit(sys.executable)}, {lit(root / 'tests' / 'fake_lake.py')}]",
            f"data_dir = {lit(work / 'data')}",
            "open_with_code = false",
            "",
        ]
    ),
    encoding="utf-8",
)
print(f"已写入 {conf}")
