"""题目数据模型，以及与具体导入格式无关的公共工具。"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

DEFAULT_HEADER = "import Mathlib"

# 定义类声明：用于识别共享定义里定义了哪些名字
_DEF_RE = re.compile(
    r"^\s*(?:@\[[^\]]*\]\s*)?(?:noncomputable\s+|private\s+|protected\s+)*"
    r"(?:def|abbrev|structure|inductive|class|instance|theorem|lemma)\s+([^\s(:{\[]+)",
    re.M,
)
_THEOREM_RE = re.compile(r"^\s*(?:theorem|lemma)\s+([^\s(:{\[]+)", re.M)
_EXAMPLE_RE = re.compile(r"^(\s*)example\b", re.M)


@dataclass
class SharedBlock:
    """多道题共用的定义（例如 seq_limit）。"""

    name: str
    code: str

    def defined_names(self) -> list[str]:
        return _DEF_RE.findall(self.code)


@dataclass
class Problem:
    id: str
    title: str
    statement: str  # Lean 代码：可含前置 def，最后是 theorem ... := by （不含 sorry）
    theorem_name: str
    level: int = 1  # 1~3，对应 ★ 的个数
    desc: str = ""
    tags: list[str] = field(default_factory=list)
    hints: list[str] = field(default_factory=list)  # 按 L1, L2, L3 … 排列
    solution: str | None = None  # 证明体（by 之后的策略），可为空
    shared: list[str] = field(default_factory=list)  # 需要的共享定义代码（已展开）
    header: str = DEFAULT_HEADER
    problem_set: str = "default"
    source: str = ""
    verified: str = "unverified"  # unverified / statement_ok / solution_ok / failed
    notes: str = ""
    # ---- 模板 / 变式（M2）
    params: list[str] = field(default_factory=list)  # 原始 @param 规格，如 "a 2..9 = 3"
    where: list[str] = field(default_factory=list)  # @where 约束表达式
    variant_of: str | None = None  # 变式题指向母题的 key
    bindings: dict = field(default_factory=dict)  # 变式题使用的参数值

    @property
    def key(self) -> str:
        return f"{self.problem_set}/{self.id}"

    def prelude(self) -> str:
        parts = [self.header.strip()]
        parts += [s.strip() for s in self.shared if s.strip()]
        return "\n\n".join(p for p in parts if p) + "\n\n"

    def exercise_source(self) -> str:
        """生成给学习者的练习文件内容（证明为 sorry）。"""
        # 用模块文档注释 /-! ... -/：math 模板的项目开启了 Mathlib 风格检查，
        # 普通注释 /- ... -/ 放在 import 之后会触发 linter.style.header 警告
        banner = (
            f"/-! [lean-trainer] 题目 {self.id}：{self.title}\n"
            f"   {self.desc}\n"
            f"   只修改证明部分（sorry），不要改动陈述，否则判题不通过。 -/\n\n"
        )
        return self.prelude() + banner + self.statement.rstrip() + "\n  sorry\n"

    def with_proof(self, proof: str) -> str:
        body = "\n".join(
            ("  " + ln if ln.strip() and not ln.startswith(" ") else ln) for ln in proof.strip("\n").splitlines()
        )
        return self.prelude() + self.statement.rstrip() + "\n" + body + "\n"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Problem":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in known})


def theorem_name_of(code: str) -> str | None:
    names = _THEOREM_RE.findall(code)
    return names[-1] if names else None


def name_examples(code: str, problem_id: str) -> str:
    """把 `example` 改写为具名定理，判题时需要名字来检查公理。"""
    if theorem_name_of(code):
        return code
    safe = re.sub(r"[^0-9A-Za-z_]", "_", problem_id)
    return _EXAMPLE_RE.sub(lambda m: f"{m.group(1)}theorem ex_{safe}", code, count=1)


_BY_RE = re.compile(r":=\s*by\b")


def split_statement(code: str) -> tuple[str, str] | None:
    """把题目代码拆成 (陈述到 `:= by` 为止, 证明部分)。找不到最后一个定理的 `:= by` 时返回 None。"""
    starts = list(_THEOREM_RE.finditer(code))
    if not starts:
        return None
    m = _BY_RE.search(code, starts[-1].start())
    if not m:
        return None
    return code[: m.end()], code[m.end() :].strip("\n")


def is_sorry(proof: str) -> bool:
    return proof.strip() in ("", "sorry")


def strip_trailing_sorry(code: str) -> str:
    """去掉陈述代码末尾的 sorry，保留到 `:= by` 为止。"""
    code = code.rstrip()
    if code.endswith("sorry"):
        code = code[: -len("sorry")].rstrip()
    return code


def select_shared(code: str, blocks: list[SharedBlock], explicit: list[str] | None = None) -> list[str]:
    """挑出 code 里引用到的共享定义（按出现顺序，传递依赖也会带上）。"""
    chosen: list[SharedBlock] = []
    explicit = explicit or []

    def refs(text: str, block: SharedBlock) -> bool:
        return any(re.search(rf"(?<![\w.]){re.escape(n)}(?![\w])", text) for n in block.defined_names())

    changed = True
    text = code
    while changed:
        changed = False
        for b in blocks:
            if b in chosen:
                continue
            if b.name in explicit or refs(text, b):
                chosen.append(b)
                text += "\n" + b.code
                changed = True
    order = {id(b): i for i, b in enumerate(blocks)}
    chosen.sort(key=lambda b: order[id(b)])
    return [b.code for b in chosen]


def stars_to_level(s: str) -> int:
    n = s.count("★")
    return max(1, min(3, n)) if n else 1
