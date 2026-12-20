import Mathlib

/-! @set core -/

/-! # 第一层：定理陈述的基础训练
目标：把自然语言中的“对象、假设、结论”准确翻译成 Lean 的类型签名。 -/

/-! @problem 1.1
@title 等式与假设
@level 1
@tags 陈述, rw
@desc 对任意实数 a, b，若 a = b，则 a + 3 = b + 3。
@hint1 已知 a = b，目标里能不能把 a 换成 b？
@hint2 用 `rw [h]` 改写目标，或者直接 `linarith`。
-/
theorem ex_eq_add_const (a b : ℝ) (h : a = b) : a + 3 = b + 3 := by
  rw [h]

/-! @problem 1.2
@title 存在量词
@level 1
@tags 陈述, use, 存在量词
@desc 存在实数 x，使得 {{a}}x + {{b}} = {{c}}。
@param a 2..9 = 3
@param b 1..9 = 7
@param c 10..30 = 12
@hint1 先在纸上把 x 解出来。
@hint2 `use` 给出见证（witness），再用 `norm_num` 验证算式。
@hint3 `use {{(c - b) / a}}` 之后 `norm_num`。
-/
theorem ex_exists_linear : ∃ x : ℝ, /-{a}-/3 * x + /-{b}-/7 = /-{c}-/12 := by
  use /-{(c - b) / a}-/(5 / 3)
  norm_num

/-! @problem 1.3
@title 全称 + 蕴含 + 合取
@level 1
@tags 陈述, nlinarith
@desc 对任意实数 x，若 0 < x 且 x < 1，则 x² < x。（合取前提拆成两个独立假设）
@hint1 x² < x 等价于 x(1 − x) > 0，两个因子分别为正。
@hint2 用 `nlinarith`，并把乘积为正的事实喂给它。
@hint3 `nlinarith [mul_pos h1 (sub_pos.mpr h2)]`
-/
theorem ex_sq_lt_self (x : ℝ) (h1 : 0 < x) (h2 : x < 1) : x ^ 2 < x := by
  nlinarith [mul_pos h1 (sub_pos.mpr h2)]

/-! @problem 1.4
@title 整除的陈述
@level 1
@tags 陈述, 整除, Nat 减法
@desc 对任意自然数 n，6 ∣ n³ − n。注意 ℕ 上的减法会截断，想一想为什么这里的陈述仍然正确。证明较难，可以先确认陈述通过类型检查，学完 4.6 再回来。
@hint1 n ≤ n³，所以截断减法在这里无害。思路：6 = 2 × 3，分别证明 2 ∣ 和 3 ∣。
@hint2 组合互素整除：`Nat.Coprime.mul_dvd_of_dvd_of_dvd (by norm_num : Nat.Coprime 2 3) h2 h3`。
@hint3 单个整除可以按余数分类：`have : n % 3 = 0 ∨ n % 3 = 1 ∨ n % 3 = 2 := by omega`，再对每种情况化简；也可以用 `Nat.dvd_sub'` 配合 `Nat.ModEq`。遇到名字不对用 `exact?` 查。
-/
theorem ex_cube_sub_self_dvd_six (n : ℕ) : 6 ∣ n ^ 3 - n := by
  sorry

/-! @problem 1.5
@title 隐含前提的显式化
@level 1
@tags 陈述, Real.sqrt, 隐含前提
@desc 若 a, b ≥ 0，则 √(ab) ≤ (a + b)/2。思考：漏掉 0 ≤ a、0 ≤ b 会怎样？（Mathlib 的 Real.sqrt 对负数取 0）
@hint1 两边都非负，可以“平方后比较”：只要证 ab ≤ ((a+b)/2)²。
@hint2 关键引理形如 `√x ≤ y ↔ 0 ≤ y ∧ x ≤ y ^ 2`，在 Mathlib 中名为 `Real.sqrt_le_iff` 一类；名字不确定时用 `exact?` 或 `#check`。
@hint3 拆成两个目标：`0 ≤ (a+b)/2` 用 `linarith`；`a*b ≤ ((a+b)/2)^2` 用 `nlinarith [sq_nonneg (a - b)]`。
-/
theorem ex_am_gm_sqrt (a b : ℝ) (ha : 0 ≤ a) (hb : 0 ≤ b) :
    Real.sqrt (a * b) ≤ (a + b) / 2 := by
  rw [Real.sqrt_le_iff]
  constructor
  · linarith
  · nlinarith [sq_nonneg (a - b)]
