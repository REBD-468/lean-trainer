# 题目格式说明

练习器支持三种导入格式：格式 1（Lean 脚本）、格式 2（JSON / YAML）、格式 3（Markdown 讲义）。导入时每道题都会：

1. 安全扫描（拦截 `#eval`、`run_cmd`、`IO.`、`axiom` 等，需 `--allow-unsafe` 放行）；
2. 用本机 Lean 检查陈述（证明换成 `sorry` 后应能通过类型检查）；
3. 若有参考证明，按判题规则编译验证。验证失败的参考证明会被丢弃，题目仍会导入。

校验状态记在题目的 `verified` 字段：`solution_ok` / `statement_ok` / `unverified`（用了 `--no-compile`）/ `failed`。

---

## 格式 1：Lean 脚本 + 注释标记（`.lean`）

文件本身是合法的 Lean，可以直接在 VS Code 里打开编写和检查。

```lean
import Mathlib                 -- 文件开头的 import 作为本文件所有题目的 header（缺省为 import Mathlib）

/-! @set 第二章 -/             -- 可选：题集名（缺省为文件名；命令行 --set 优先）

/-! @shared seq_limit -/       -- 共享定义：被题目引用时自动带入（会追踪传递依赖）
def seq_limit (u : ℕ → ℝ) (l : ℝ) : Prop :=
  ∀ ε > 0, ∃ N : ℕ, ∀ n ≥ N, |u n - l| ≤ ε

/-! @problem 3.2
@title 常数数列的极限
@level 1
@tags 极限, ε-N
@desc 若 u n = l 对所有 n 成立，则 u → l。
@hint1 任给 ε > 0，N 取 0 即可。
@hint2 `intro ε hε`，`use 0`，`intro n _`，`simp [h]`。
@hint3 化简后目标是 `0 ≤ ε`，用 `linarith`。
@uses seq_limit
-/
theorem ex_seq_limit_const {u : ℕ → ℝ} {l : ℝ}
    (h : ∀ n, u n = l) : seq_limit u l := by
  intro ε hε
  use 0
  intro n _
  simp [h]
  linarith
```

### 规则

| 项 | 说明 |
|---|---|
| `@problem 编号` | 开始一道题。编号在题集内唯一，如 `2.3`、`A7` |
| `@title` | 标题 |
| `@level` | 难度 1~3（对应 ★ ~ ★★★） |
| `@tags` | 标签，逗号分隔 |
| `@desc` | 题目描述（数学表述），可多行：后续不以 `@` 开头的行会接上去 |
| `@hint1` `@hint2` … | 分级提示，按数字顺序逐级显示 |
| `@uses` | 可选：显式声明依赖的共享定义名（一般能自动识别，不必写） |
| `@notes` | 可选：备注 |

- 标记块之后、下一个 `/-!` 之前的代码就是这道题的代码，可以包含前置 `def`。
- **陈述** = 代码开头到最后一个 `theorem` 的 `:= by` 为止。学习者只能修改 `:= by` 之后的部分。
- **参考证明** = `:= by` 之后的内容。只写 `sorry` 表示没有参考证明。
- `example` 会被自动改名为 `theorem ex_<编号>`（判题需要定理名）。
- 不带 `@` 指令的 `/-! ... -/` 是普通说明，导入时忽略。
- 兼容写法：证明写 `sorry`，另起一个 `/-! @solution -/` 块放证明体（这样文件不再是合法 Lean）。

---

## 格式 2：JSON / YAML（`.json` / `.yaml` / `.yml`）

适合用脚本批量生成、修改题目。字段与格式 1 一一对应：

```json
{
  "set": "第二章",
  "header": "import Mathlib",
  "shared": [
    {"name": "seq_limit", "code": "def seq_limit (u : ℕ → ℝ) (l : ℝ) : Prop :=\n  ∀ ε > 0, ∃ N : ℕ, ∀ n ≥ N, |u n - l| ≤ ε"}
  ],
  "problems": [
    {
      "id": "2.3",
      "title": "从 4 开始的归纳",
      "level": 2,
      "tags": ["归纳", "Nat.le_induction"],
      "desc": "对所有 n ≥ {{s}}，n² ≤ 2ⁿ。",
      "code": "theorem ex_sq_le_two_pow (n : ℕ) (hn : /-{s}-/4 ≤ n) : n ^ 2 ≤ 2 ^ n := by\n  sorry",
      "hints": ["第 1 级提示", "第 2 级提示"],
      "params": ["s 4..10 = 4"]
    }
  ]
}
```

| 字段 | 说明 |
|---|---|
| `id` | 必填，题集内唯一 |
| `code` | 与格式 1 相同：陈述到 `:= by` 为止，之后是参考证明（只写 `sorry` 表示没有） |
| `statement` + `solution` | `code` 的另一种写法：分开写陈述（到 `:= by`）和证明体 |
| `title` `level` `tags` `desc` `hints` `notes` | 同格式 1 |
| `params` `where` | 模板参数与约束，见下文 |
| `uses` | 可选：显式声明依赖的共享定义名 |
| 顶层 `set` `header` `shared` | 题集名、文件头、共享定义（`{"name", "code"}` 或直接写代码字符串） |

顶层也可以直接是题目列表。未知字段会给出警告并忽略；缺少 `id`、编号重复、找不到 `theorem ... := by` 的题会被跳过并说明原因。

YAML 需要先安装 pyyaml：`pip install pyyaml`。JSON 不需要任何依赖。

**导出**：`lean-trainer export --format json --set core -o core.json`（或 `--format yaml`）把题库导出成这个格式，
模板题保留模板本身，可以改完再 `lean-trainer import core.json --replace` 导回来。

---

## 导出为 lean4game 关卡

```
lean-trainer export --format game -o my_game
```

生成 lean4game（自然数游戏所用的引擎）需要的 `Game.lean` 与 `Game/` 目录，写法参照官方模板 GameSkeleton：

- 每个题集是一个“世界”；编号形如 `2.3` 且有多个大编号时，按大编号再分成多个世界，并按顺序用 `Dependency` 串起来；
- 每道题是一关：`Statement` 用题目陈述，示范证明用参考证明（模板题用默认实例）；
- 第 1 级提示是 `Hint`（开局显示），其余是 `Hint (hidden := true)`（玩家点按钮才显示）；
- 共享定义放进 `Game/Defs.lean`，题目自己的前置定义留在关卡文件里；
- 用到的策略在第一次出现的关卡里 `NewTactic`，并在 `Game/Doc/Tactics.lean` 生成说明。

lean4game 要求每关有能通过的示范证明，所以默认只导出参考证明校验通过的题；`--include-unsolved` 会用 `sorry` 导出其余题。
使用步骤见导出目录里的 `LEAN_TRAINER_EXPORT.md`。

---

## 模板与变式题（所有格式通用）

给题目声明参数，练习器就能生成“换了数字、思路相同”的变式题：

```lean
/-! @problem 1.2
@title 存在量词
@desc 存在实数 x，使得 {{a}}x + {{b}} = {{c}}。
@param a 2..9 = 3
@param b 1..9 = 7
@param c 10..30 = 12
@hint3 `use {{(c - b) / a}}` 之后 `norm_num`。
-/
theorem ex_exists_linear : ∃ x : ℝ, /-{a}-/3 * x + /-{b}-/7 = /-{c}-/12 := by
  use /-{(c - b) / a}-/(5 / 3)
  norm_num
```

| 写法 | 说明 |
|---|---|
| `@param a 2..9` | 整数区间（含两端）；`2..20 step 3` 带步长；`1,3,5` 枚举 |
| `@param a 2..9 = 3` | 默认值（缺省取第一个值）。导入校验、`start`、`next` 用的是默认实例 |
| `@where 表达式` | 约束，可写多条，全部为真的参数组合才会被采用，例如 `@where a != b` |
| `/-{表达式}-/默认值` | **代码里推荐的写法**。是合法的 Lean 行内注释，文件仍能直接编译；生成时连同默认值整体替换。默认值是数字/标识符，或一对不嵌套的括号如 `(5 / 3)` |
| `{{表达式}}` | 描述、提示里用；放进代码也行，但文件就不能直接编译了 |

表达式支持整数与精确分数运算 `+ - * / // % **`、比较、`and/or/not`、`abs/min/max/gcd`；除法得到分数，
非整数渲染为 `(5 / 3)`，负数渲染为 `(-2)`。求值走白名单，不会执行任意代码。

导入时的额外检查：参数与约束能解析、至少有一组参数满足约束、默认参数下每个 `/-{表达式}-/默认值` 的值与写的默认值一致；
然后用默认实例做正常的 Lean 校验。

**生成变式**：`lean-trainer variant [编号]`。练习器随机挑一组没用过的参数，先用本机 Lean 编译该参数下的参考证明，
通过了才出题；不通过就换一组（`--tries` 控制次数）。所以**只有带参考证明（且校验通过）的模板题才能生成变式**，
变式题一定是真命题。

Markdown 讲义里把参数写成注释：`<!-- @param a 2..9 = 3 -->`、`<!-- @where a != b -->`。

---

## 格式 3：Markdown 讲义（`.md`）

````markdown
### 2.3 从 4 开始的归纳 ★★

**数学题**：对所有 n ≥ 4，n² ≤ 2ⁿ。

```lean
theorem ex_sq_le_two_pow (n : ℕ) (hn : 4 ≤ n) : n^2 ≤ 2^n := by
  sorry
```

**策略提示**：归纳不能从 0 开始。

可以用 `Nat.le_induction` 从 4 启动。

<!-- solution -->
```lean
  induction n, hn using Nat.le_induction with
  | base => norm_num
  | succ k hk ih => rw [pow_succ]; nlinarith [ih, hk]
```
````

### 识别规则

| 内容 | 规则 |
|---|---|
| 题目 | `##`~`####` 标题，以编号开头：`### 2.3 标题 ★★`。★ 的个数即难度 |
| 描述 | 标题下、陈述代码块之前的普通段落；`**数学题**：` 这类加粗前缀会被去掉 |
| 陈述 | 标题下第一个含 `sorry` 的 ```lean 代码块（可含前置 def） |
| 提示 | `**策略提示**`、`**提示**`、`Hint` 之后的每个段落依次成为 L1、L2…；提示区里的代码块并入上一条提示 |
| 参考证明 | 紧跟在 `<!-- solution -->` 之后的 ```lean 代码块（证明体） |
| 共享定义 | 不含 `sorry`、含 `def`/`abbrev`/`structure`/`inductive` 的代码块，对后续题目可见，被引用时自动带入 |

没有含 `sorry` 代码块的小节：如果只含定义，作为共享定义收录；否则跳过并给出警告。
