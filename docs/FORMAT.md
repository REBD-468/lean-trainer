# 题目格式说明

练习器支持两种导入格式。导入时每道题都会：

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
