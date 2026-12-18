"""导入前的安全扫描。

Lean 文件在编译时就能执行代码（#eval 读写文件、启动进程等），
导入别人的题目脚本等于在本机运行别人的代码。这里只拦截明显的写法，
**不是沙箱**。来源不明的脚本请先人工查看。
"""

from __future__ import annotations

import re

_PATTERNS = [
    (r"#eval\b", "#eval（编译时执行代码）"),
    (r"#exit\b", "#exit"),
    (r"\brun_cmd\b|\brun_elab\b|\brun_meta\b", "run_cmd / run_elab / run_meta（编译时执行元程序）"),
    (r"^\s*initialize\b|\bbuiltin_initialize\b", "initialize（加载时执行代码）"),
    (r"\bIO\.(?:Process|FS|getEnv|appDir|currentDir|setAccessRights|removeFile|createDir)", "IO 文件/进程操作"),
    (r"\bIO\.", "IO 调用"),
    (r"@\[\s*extern\b|@\[\s*implemented_by\b", "extern / implemented_by（替换为外部实现）"),
    (r"\bunsafe\b", "unsafe 声明"),
    (r"^\s*elab\b|^\s*macro_rules\b|^\s*syntax\b|^\s*macro\b", "自定义语法/元编程（可隐藏代码执行）"),
    (r"\bdebug\.skipKernelTC\b|set_option\s+debug\.", "关闭内核检查的选项"),
    (r"^\s*axiom\b", "新增公理（可能让任何命题“被证明”）"),
]


def scan(code: str) -> list[str]:
    found = []
    for pat, label in _PATTERNS:
        if re.search(pat, code, re.M) and label not in found:
            found.append(label)
    return found
