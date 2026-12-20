"""题目模板：参数、约束与 {{表达式}} 渲染。用于生成变式题（M2）。

题目元数据里写：

    @param a 2..9            整数区间（含两端）
    @param b 1..20 step 3    带步长
    @param c 1,3,5,7         枚举
    @param s 4..10 = 4       默认值（导入校验、`start` 时使用；缺省取第一个值）
    @where (c - b) % a != 0  约束（可写多条，全部为真才采用）

引用参数有两种写法：

- `{{表达式}}`：最简单，用在描述和提示里；放进 Lean 代码后，题目文件就不能直接编译了。
- `/-{表达式}-/默认值`：Lean 行内注释 + 紧跟的默认值，例如 `/-{a}-/3 * x + /-{b}-/7`。
  文件仍是合法 Lean（默认实例就是文件里写的样子）；生成变式时整体替换。
  默认值是一个数字/标识符，或一对不嵌套的括号，例如 `/-{(c - b) / a}-/(5 / 3)`。
  导入时会核对：默认参数下表达式的值必须等于写的默认值。
表达式只允许：整数/分数运算 + - * / // % **、比较、and/or/not、abs/min/max/gcd。
除法得到精确分数；非整数渲染成 `(5 / 3)`，负数渲染成 `(-2)`，可以直接嵌进 Lean 代码。
求值用 AST 白名单实现，不执行任意 Python 代码。
"""

from __future__ import annotations

import ast
import itertools
import math
import operator
import random
import re
from dataclasses import replace
from fractions import Fraction

from .model import Problem

PLACEHOLDER_RE = re.compile(r"\{\{(.*?)\}\}", re.S)
INLINE_RE = re.compile(r"/-\{(.*?)\}-/(\([^()]*\)|-?[0-9A-Za-z_.']+)", re.S)
MAX_COMBINATIONS = 20000


class TemplateError(Exception):
    pass


# ---------------------------------------------------------------- 安全求值

_BIN = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: lambda a, b: Fraction(a) / Fraction(b),
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: None,  # 单独处理，限制指数大小
}
_CMP = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}
_FUNCS = {"abs": abs, "min": min, "max": max, "gcd": lambda a, b: math.gcd(int(a), int(b))}


def safe_eval(expr: str, env: dict):
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError as e:
        raise TemplateError(f"表达式语法错误：{expr!r}") from e

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, bool)):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in env:
                return env[node.id]
            raise TemplateError(f"未定义的参数 {node.id!r}（表达式 {expr!r}）")
        if isinstance(node, ast.UnaryOp):
            v = ev(node.operand)
            if isinstance(node.op, ast.USub):
                return -v
            if isinstance(node.op, ast.UAdd):
                return v
            if isinstance(node.op, ast.Not):
                return not v
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            a, b = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Pow):
                if not (isinstance(b, int) or (isinstance(b, Fraction) and b.denominator == 1)) or abs(int(b)) > 64:
                    raise TemplateError(f"指数必须是不超过 64 的整数：{expr!r}")
                return Fraction(a) ** int(b) if isinstance(a, Fraction) else a ** int(b)
            if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and b == 0:
                raise TemplateError(f"除以 0：{expr!r}")
            return _BIN[type(node.op)](a, b)
        if isinstance(node, ast.BoolOp):
            vals = [ev(v) for v in node.values]
            return all(vals) if isinstance(node.op, ast.And) else any(vals)
        if isinstance(node, ast.Compare):
            left = ev(node.left)
            for op, comp in zip(node.ops, node.comparators):
                right = ev(comp)
                if type(op) not in _CMP or not _CMP[type(op)](left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and not node.keywords:
            return _FUNCS[node.func.id](*[ev(a) for a in node.args])
        raise TemplateError(f"表达式里有不允许的写法：{expr!r}")

    return ev(tree)


def render_value(v) -> str:
    if isinstance(v, bool):
        return "True" if v else "False"
    if isinstance(v, Fraction):
        if v.denominator == 1:
            v = v.numerator
        else:
            return f"({v.numerator} / {v.denominator})"
    if isinstance(v, int):
        return f"({v})" if v < 0 else str(v)
    raise TemplateError(f"无法渲染的值：{v!r}")


def render(text: str, env: dict) -> str:
    text = INLINE_RE.sub(lambda m: render_value(safe_eval(m.group(1), env)), text)
    return PLACEHOLDER_RE.sub(lambda m: render_value(safe_eval(m.group(1), env)), text)


def _norm_literal(s: str) -> str:
    return re.sub(r"\s+", "", s)


def check_inline_defaults(text: str, env: dict, where: str) -> None:
    for m in INLINE_RE.finditer(text):
        got = render_value(safe_eval(m.group(1), env))
        if _norm_literal(got) != _norm_literal(m.group(2)):
            raise TemplateError(
                f"{where}：`/-{{{m.group(1)}}}-/{m.group(2)}` 写的默认值是 {m.group(2)}，但默认参数下表达式的值是 {got}"
            )


# ---------------------------------------------------------------- 参数

_RANGE_RE = re.compile(r"^(-?\d+)\s*\.\.\s*(-?\d+)(?:\s+step\s+(\d+))?$")


def parse_param(spec: str) -> tuple[str, list[int], int]:
    """`a 2..9 = 3` → ('a', [2..9], 3)。"""
    m = re.match(r"^\s*([A-Za-z_]\w*)\s+(.+?)\s*$", spec)
    if not m:
        raise TemplateError(f"@param 格式错误：{spec!r}（应为 `名字 取值`）")
    name, rest = m.group(1), m.group(2)
    default = None
    if "=" in rest:
        rest, d = rest.rsplit("=", 1)
        rest = rest.strip()
        try:
            default = int(d.strip())
        except ValueError as e:
            raise TemplateError(f"@param {name} 的默认值必须是整数：{d.strip()!r}") from e
    r = _RANGE_RE.match(rest)
    if r:
        lo, hi, step = int(r.group(1)), int(r.group(2)), int(r.group(3) or 1)
        if step <= 0 or hi < lo:
            raise TemplateError(f"@param {name} 的区间无效：{rest!r}")
        values = list(range(lo, hi + 1, step))
    else:
        try:
            values = [int(x) for x in re.split(r"\s*,\s*", rest) if x.strip()]
        except ValueError as e:
            raise TemplateError(f"@param {name} 的取值只能是整数区间或整数列表：{rest!r}") from e
    if not values:
        raise TemplateError(f"@param {name} 没有可取的值")
    if default is None:
        default = values[0]
    elif default not in values:
        raise TemplateError(f"@param {name} 的默认值 {default} 不在取值范围内")
    return name, values, default


def parse_params(specs: list[str]) -> list[tuple[str, list[int], int]]:
    out = [parse_param(s) for s in specs]
    names = [n for n, _, _ in out]
    if len(set(names)) != len(names):
        raise TemplateError(f"@param 名字重复：{names}")
    return out


def is_template(p: Problem) -> bool:
    return bool(p.params)


def satisfies(where: list[str], env: dict) -> bool:
    return all(bool(safe_eval(w, env)) for w in where)


def default_bindings(p: Problem) -> dict[str, int]:
    env = {n: d for n, _, d in parse_params(p.params)}
    if not satisfies(p.where, env):
        raise TemplateError(f"题目 {p.id} 的默认参数 {env} 不满足 @where 约束")
    return env


def all_bindings(p: Problem) -> list[dict[str, int]]:
    params = parse_params(p.params)
    total = math.prod(len(v) for _, v, _ in params)
    if total > MAX_COMBINATIONS:
        raise TemplateError(f"题目 {p.id} 的参数组合有 {total} 种，超过上限 {MAX_COMBINATIONS}，请缩小取值范围")
    names = [n for n, _, _ in params]
    out = []
    for combo in itertools.product(*[v for _, v, _ in params]):
        env = dict(zip(names, combo))
        if satisfies(p.where, env):
            out.append(env)
    return out


def bindings_key(env: dict) -> str:
    return ",".join(f"{k}={env[k]}" for k in sorted(env))


def instantiate(p: Problem, env: dict, variant_id: str | None = None) -> Problem:
    """用一组参数渲染出具体题目。variant_id 为空时表示“默认实例”（id 不变）。"""

    def r(s: str | None) -> str | None:
        return render(s, env) if s else s

    return replace(
        p,
        id=variant_id or p.id,
        title=r(p.title) or p.title,
        desc=r(p.desc) or "",
        statement=render(p.statement, env),
        shared=[render(s, env) for s in p.shared],
        hints=[render(h, env) for h in p.hints],
        solution=r(p.solution),
        params=[],
        where=[],
        variant_of=p.key if variant_id else p.variant_of,
        bindings={k: int(v) for k, v in env.items()},
    )


def concrete(p: Problem) -> Problem:
    """模板题返回默认实例，普通题原样返回。"""
    return instantiate(p, default_bindings(p)) if is_template(p) else p


def validate(p: Problem) -> None:
    """导入时检查模板本身：参数、约束、所有占位符在默认参数下都能渲染。"""
    if not is_template(p):
        body = p.statement + (p.solution or "")
        if PLACEHOLDER_RE.search(body) or INLINE_RE.search(body):
            raise TemplateError(f"题目 {p.id} 用了参数占位符却没有声明 @param")
        return
    env = default_bindings(p)
    for label, text in (("陈述", p.statement), ("参考证明", p.solution or ""), *(("共享定义", t) for t in p.shared)):
        check_inline_defaults(text, env, f"题目 {p.id} 的{label}")
    instantiate(p, env)
    if not all_bindings(p):
        raise TemplateError(f"题目 {p.id} 没有任何参数组合满足 @where 约束")


def pick_bindings(p: Problem, used: set[str], rng: random.Random) -> list[dict]:
    """返回按随机顺序排列、尚未用过的参数组合（默认实例除外）；都用过了就重新开始。"""
    allb = all_bindings(p)
    default_key = bindings_key(default_bindings(p))
    fresh = [b for b in allb if bindings_key(b) not in used and bindings_key(b) != default_key]
    if not fresh:
        fresh = [b for b in allb if bindings_key(b) != default_key] or allb
    rng.shuffle(fresh)
    return fresh
