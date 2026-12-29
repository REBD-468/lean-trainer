"""陈述被改动时，找出第一处不一致的位置，并用学习者看得懂的话解释。

最常见的情况是“形近字符”：用英文字母 R 代替了实数 ℝ、用 -> 代替 →、
或者中文输入法下打出了全角括号和逗号。这些在编辑器里很难一眼看出来。
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

# Lean 符号 → VS Code 里的输入方法（Lean 4 插件：打反斜杠缩写再按空格或 Tab）
INPUT_METHOD = {
    "ℝ": r"\R", "ℕ": r"\N", "ℤ": r"\Z", "ℚ": r"\Q", "ℂ": r"\C",
    "→": r"\to", "←": r"\l", "↔": r"\iff", "≤": r"\le", "≥": r"\ge", "≠": r"\ne",
    "∧": r"\and", "∨": r"\or", "¬": r"\not", "∀": r"\forall", "∃": r"\ex",
    "⟨": r"\<", "⟩": r"\>", "∣": r"\|", "√": r"\sqrt", "π": r"\pi", "ε": r"\e",
    "δ": r"\d", "∈": r"\in", "∉": r"\notin", "⊆": r"\sub", "∘": r"\o", "×": r"\x",
    "⁻¹": r"\-1", "²": r"\^2", "₁": r"\1", "₂": r"\2", "∑": r"\sum", "∏": r"\prod",
}
NAMES = {"ℝ": "实数", "ℕ": "自然数", "ℤ": "整数", "ℚ": "有理数", "ℂ": "复数", "→": "箭头", "≤": "小于等于", "≥": "大于等于", "≠": "不等于"}
FULLWIDTH = {"（": "(", "）": ")", "，": ",", "：": ":", "；": ";", "【": "[", "】": "]", "｛": "{", "｝": "}", "＝": "=", "＋": "+", "－": "-", "＊": "*", "＜": "<", "＞": ">", "　": " "}


@dataclass
class StatementDiff:
    line: int  # 学习者文件中的行号（从 1 开始）；0 表示找不到对应行
    col: int  # 该行中第一处不同的列（从 0 开始）
    expected: str  # 题目中的这一行
    actual: str  # 学习者文件中的这一行
    hint: str  # 中文解释

    def text(self) -> str:
        head = f"第 {self.line} 行与题目不一致：" if self.line else "题目陈述的这一行不见了："
        lines = [head, f"  题目：{self.expected}"]
        if self.actual:
            lines.append(f"  你的：{self.actual}")
        lines.append(f"  {self.hint}")
        return "\n".join(lines)


def _strip_comments_keep_lines(src: str) -> str:
    """去掉注释但保留换行，使行号不变。"""

    def blank(m: re.Match) -> str:
        return re.sub(r"[^\n]", " ", m.group(0))

    src = re.sub(r"/-.*?-/", blank, src, flags=re.S)
    return re.sub(r"--[^\n]*", blank, src)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _explain(want: str, got: str) -> str:
    fw = [c for c in got if c in FULLWIDTH]
    if fw:
        c = fw[0]
        return f"混进了中文全角符号 “{c}”（应为英文的 “{FULLWIDTH[c]}”）。请切换到英文输入法后重新输入。"
    sym = next((c for c in INPUT_METHOD if c in want), None)
    if sym:
        name = f"（{NAMES[sym]}）" if sym in NAMES else ""
        shown = f"“{got}”" if got.strip() else "空的"
        return (
            f"这里应该是 “{sym}”{name}，你写的是 {shown}。"
            f"在 VS Code 里打 {INPUT_METHOD[sym]} 再按空格，就会变成 {sym}。"
        )
    if not got:
        return f"这里少了 “{want}”。"
    if not want:
        return f"这里多了 “{got}”。"
    return f"题目里是 “{want}”，你写的是 “{got}”。"


def _first_change(exp: str, act: str) -> tuple[int, str, str]:
    """返回 (act 中的列, 题目里的片段, 学习者的片段)。"""
    sm = difflib.SequenceMatcher(None, exp, act, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal":
            return j1, exp[i1:i2], act[j1:j2]
    return 0, "", ""


def statement_diff(statement: str, source: str) -> StatementDiff | None:
    """statement 是题目陈述（到 `:= by` 为止）；source 是学习者的整个文件。

    逐行在学习者文件里按顺序查找题目的每一行（忽略空白差异）。
    找到第一行对不上的地方就返回解释；全部对上则返回 None。
    """
    exp_lines = [ln for ln in (_norm(x) for x in _strip_comments_keep_lines(statement).splitlines()) if ln]
    src_lines = _strip_comments_keep_lines(source).splitlines()
    pos = 0  # 下一次从这一行开始找
    for k, exp in enumerate(exp_lines):
        last = k == len(exp_lines) - 1
        found = None
        for i in range(pos, len(src_lines)):
            act = _norm(src_lines[i])
            if act == exp or (last and act.startswith(exp)):  # 最后一行后面可以接证明
                found = i
                break
        if found is not None:
            pos = found + 1
            continue
        # 没找到：拿“应该出现这一行的位置”上的下一行非空代码来比较
        cand = next((i for i in range(pos, len(src_lines)) if src_lines[i].strip()), None)
        if cand is None:
            return StatementDiff(0, 0, exp, "", "练习文件里找不到这一行。可以用 lean-trainer reset 重新生成练习文件。")
        # 在后面一段里找最像的一行（中间可能插入了别的内容）；都不像就说明这一行被删了
        window = range(pos, min(len(src_lines), pos + 40))
        best = max(window, key=lambda i: difflib.SequenceMatcher(None, exp, _norm(src_lines[i])).ratio())
        if difflib.SequenceMatcher(None, exp, _norm(src_lines[best])).ratio() < 0.6:
            return StatementDiff(
                0, 0, exp, "", "练习文件里找不到这一行，可能被删掉或改动太多。可以用 lean-trainer reset 重新生成练习文件。"
            )
        cand = best
        raw = src_lines[cand].rstrip()
        act = _norm(raw)
        compare_to = act[: len(exp) + 8] if last else act  # 最后一行忽略后面接的证明
        _, want, got = _first_change(exp, compare_to)
        col = raw.find(got) if got and raw.find(got) >= 0 else len(raw) - len(raw.lstrip())
        return StatementDiff(cand + 1, col, exp, raw.strip(), _explain(want, got))
    return None
