"""本机资源信息（只用标准库）：内存大小、正在运行的 Lean 进程。用于诊断判题慢/超时。"""

from __future__ import annotations

import csv
import io
import subprocess
import sys
from dataclasses import dataclass

GB = 1024**3


@dataclass
class Memory:
    total: int  # 字节
    available: int


@dataclass
class LeanProcs:
    count: int
    memory: int  # 这些进程合计占用（字节），未知时为 0


def memory() -> Memory | None:
    try:
        if sys.platform == "win32":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return None
            return Memory(st.ullTotalPhys, st.ullAvailPhys)
        if sys.platform.startswith("linux"):
            info = {}
            with open("/proc/meminfo", encoding="ascii") as f:
                for line in f:
                    k, v = line.split(":", 1)
                    info[k] = int(v.split()[0]) * 1024
            return Memory(info["MemTotal"], info.get("MemAvailable", info.get("MemFree", 0)))
        if sys.platform == "darwin":
            total = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True, timeout=5).stdout)
            return Memory(total, 0)
    except Exception:  # noqa: BLE001 — 诊断信息拿不到就不显示
        return None
    return None


def lean_processes() -> LeanProcs | None:
    try:
        if sys.platform == "win32":
            # tasklist 按系统代码页输出（中文系统是 GBK），这里只需要进程名和数字，按 ASCII 宽松解码即可
            raw = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq lean.exe", "/FO", "CSV", "/NH"],
                capture_output=True,
                timeout=15,
            ).stdout
            out = raw.decode("ascii", "replace")
            rows = [r for r in csv.reader(io.StringIO(out)) if len(r) >= 5 and r[0].lower() == "lean.exe"]
            mem = 0
            for r in rows:  # 例："1,234,567 K"
                digits = "".join(ch for ch in r[4] if ch.isdigit())
                mem += int(digits or 0) * 1024
            return LeanProcs(len(rows), mem)
        out = subprocess.run(["ps", "-eo", "rss=,comm="], capture_output=True, text=True, timeout=15).stdout
        rows = [ln.split(None, 1) for ln in out.splitlines() if ln.strip()]
        lean = [r for r in rows if len(r) == 2 and r[1].strip() == "lean"]
        return LeanProcs(len(lean), sum(int(r[0]) * 1024 for r in lean))
    except Exception:  # noqa: BLE001
        return None


def fmt_gb(n: int) -> str:
    return f"{n / GB:.1f} GB"


def resource_note() -> str:
    """一句话的资源状况，用于超时提示。拿不到信息时返回空串。"""
    parts = []
    m = memory()
    if m and m.available:
        parts.append(f"当前可用内存 {fmt_gb(m.available)} / 共 {fmt_gb(m.total)}")
    p = lean_processes()
    if p and p.count:
        parts.append(f"本机有 {p.count} 个 lean 进程在运行" + (f"（合计约 {fmt_gb(p.memory)}）" if p.memory else ""))
    return "；".join(parts)
