"""配置加载。查找顺序：--config 参数 > 环境变量 LEAN_TRAINER_CONFIG >
当前目录 lean-trainer.toml > 用户数据目录/config.toml。"""

from __future__ import annotations

import os
import shutil
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


def default_data_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "lean-trainer"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else Path.home() / ".local" / "share") / "lean-trainer"


class ConfigError(Exception):
    pass


@dataclass
class Config:
    lean_project: Path | None = None
    lake: list[str] = field(default_factory=list)  # 可执行命令（列表形式，便于测试注入）
    exercise_dir: str = "Exercises"
    timeout_sec: int = 300
    data_dir: Path = field(default_factory=default_data_dir)
    open_with_code: bool = True
    path: Path | None = None  # 配置文件来源

    @property
    def bank_file(self) -> Path:
        return self.data_dir / "bank.json"

    @property
    def progress_file(self) -> Path:
        return self.data_dir / "progress.json"

    def exercise_path(self) -> Path:
        if not self.lean_project:
            raise ConfigError("还没有配置 lean_project。请运行：lean-trainer init --lean-project <你的 Lean 项目路径>")
        return self.lean_project / self.exercise_dir

    def require_lake(self) -> list[str]:
        if not self.lake:
            raise ConfigError(
                "找不到 lake。请在配置里设置 lake 路径（例如 C:/Users/你/.elan/bin/lake.exe），"
                "或确认 elan 已安装并在 PATH 中。"
            )
        return self.lake


def _find_lake(value) -> list[str]:
    if isinstance(value, list) and value:
        return [str(v) for v in value]
    if isinstance(value, str) and value.strip():
        return [os.path.expanduser(value.strip())]
    found = shutil.which("lake")
    if found:
        return [found]
    for cand in (Path.home() / ".elan" / "bin" / "lake.exe", Path.home() / ".elan" / "bin" / "lake"):
        if cand.exists():
            return [str(cand)]
    return []


def candidate_paths(explicit: str | None) -> list[Path]:
    out = []
    if explicit:
        out.append(Path(explicit))
    env = os.environ.get("LEAN_TRAINER_CONFIG")
    if env:
        out.append(Path(env))
    out.append(Path.cwd() / "lean-trainer.toml")
    out.append(default_data_dir() / "config.toml")
    return out


def load_config(explicit: str | None = None) -> Config:
    raw: dict = {}
    src: Path | None = None
    for p in candidate_paths(explicit):
        if p.is_file():
            try:
                raw = tomllib.loads(p.read_text(encoding="utf-8"))
            except tomllib.TOMLDecodeError as e:
                raise ConfigError(f"配置文件 {p} 格式错误：{e}") from e
            src = p
            break
    if explicit and src is None:
        raise ConfigError(f"找不到配置文件：{explicit}")

    cfg = Config(path=src)
    if raw.get("lean_project"):
        cfg.lean_project = Path(os.path.expanduser(str(raw["lean_project"])))
    cfg.lake = _find_lake(raw.get("lake", ""))
    cfg.exercise_dir = str(raw.get("exercise_dir", cfg.exercise_dir))
    cfg.timeout_sec = int(raw.get("timeout_sec", cfg.timeout_sec))
    if raw.get("data_dir"):
        cfg.data_dir = Path(os.path.expanduser(str(raw["data_dir"])))
    cfg.open_with_code = bool(raw.get("open_with_code", cfg.open_with_code))
    return cfg


def _toml_str(s: str) -> str:
    return "'" + s.replace("'", "") + "'"  # 字面量字符串：Windows 反斜杠无需转义


def write_config(path: Path, lean_project: str, lake: str = "", data_dir: str = "", timeout_sec: int = 300) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# lean-trainer 配置（由 lean-trainer init 生成，可手工修改）",
        f"lean_project = {_toml_str(lean_project)}",
        f"lake = {_toml_str(lake)}",
        'exercise_dir = "Exercises"',
        f"timeout_sec = {int(timeout_sec)}",
        f"data_dir = {_toml_str(data_dir)}",
        "open_with_code = true",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
