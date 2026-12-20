import Mathlib

/-! @set core -/

/-! # 第二层：不等式与归纳法 -/

/-! @problem 2.1
@title 平方和非负的链式使用
@level 2
@tags 不等式, nlinarith, sq_nonneg
@desc 对任意实数 x, y, z，xy + yz + zx ≤ x² + y² + z²。
@hint1 (x−y)² + (y−z)² + (z−x)² 展开是什么？
@hint2 `nlinarith` 不会自己猜平方项，要把 `sq_nonneg (...)` 作为提示传给它。
@hint3 `nlinarith [sq_nonneg (x - y), sq_nonneg (y - z), sq_nonneg (z - x)]`
-/
theorem ex_xy_yz_zx_le_sq (x y z : ℝ) :
    x * y + y * z + z * x ≤ x ^ 2 + y ^ 2 + z ^ 2 := by
  nlinarith [sq_nonneg (x - y), sq_nonneg (y - z), sq_nonneg (z - x)]

/-! @problem 2.2
@title Cauchy–Schwarz 二维情形
@level 2
@tags 不等式, 辅助命题
@desc 对任意实数 a, b, x, y，(ax + by)² ≤ (a² + b²)(x² + y²)。
@hint1 右边减左边恰好是某个式子的平方（Lagrange 恒等式）。
@hint2 这个平方是 (ay − bx)²。先 `have` 出它非负，再交给自动化。
@hint3 `nlinarith [sq_nonneg (a * y - b * x)]`
-/
theorem ex_cauchy_schwarz_two (a b x y : ℝ) :
    (a * x + b * y) ^ 2 ≤ (a ^ 2 + b ^ 2) * (x ^ 2 + y ^ 2) := by
  nlinarith [sq_nonneg (a * y - b * x)]

/-! @problem 2.3
@title 从 4 开始的归纳
@level 2
@tags 归纳, Nat.le_induction
@desc 对所有 n ≥ {{s}}，n² ≤ 2ⁿ。
@param s 4..10 = 4
@hint1 归纳不能从 0 开始（n = 3 时 9 > 8）。起点 n = {{s}}：{{s * s}} ≤ {{2 ** s}}。
@hint2 用 `induction n, hn using Nat.le_induction` 从 {{s}} 启动归纳。
@hint3 把归纳步拆成链：先 `have h1 : (k + 1) ^ 2 ≤ 2 * k ^ 2 := by nlinarith`，再用 `calc` 接上 `2 * k ^ 2 ≤ 2 * 2 ^ k`（由 ih，`linarith`）和 `2 * 2 ^ k = 2 ^ (k + 1)`（`ring`）。注意别用 `rw [pow_succ]`：它会先改写左边的 (k+1)^2。
-/
theorem ex_sq_le_two_pow (n : ℕ) (hn : /-{s}-/4 ≤ n) : n ^ 2 ≤ 2 ^ n := by
  induction n, hn using Nat.le_induction with
  | base => norm_num
  | succ k hk ih =>
    have h1 : (k + 1) ^ 2 ≤ 2 * k ^ 2 := by nlinarith
    calc (k + 1) ^ 2 ≤ 2 * k ^ 2 := h1
      _ ≤ 2 * 2 ^ k := by linarith
      _ = 2 ^ (k + 1) := by ring

/-! @problem 2.4
@title 奇数和公式
@level 2
@tags 归纳, 递归定义
@desc 1 + 3 + ⋯ + (2n − 1) = n²。oddSum 用递归定义。
@hint1 对 n 归纳。归纳步里 oddSum (n+1) 按定义展开成什么？
@hint2 `induction n with` 分 zero / succ 两种情况；succ 情况先 `simp only [oddSum, ih]` 展开并代入归纳假设。
@hint3 展开后剩下 n^2 + (2*n + 1) = (n+1)^2，用 `ring` 收尾。
-/
def oddSum : ℕ → ℕ
  | 0 => 0
  | n + 1 => oddSum n + (2 * n + 1)

theorem ex_oddSum_eq_sq (n : ℕ) : oddSum n = n ^ 2 := by
  induction n with
  | zero => rfl
  | succ n ih =>
    simp only [oddSum, ih]
    ring

/-! @problem 2.5
@title 裂项相消
@level 2
@tags 归纳, 强制转换, field_simp
@desc 1/(1·2) + 1/(2·3) + ⋯ + 1/(n(n+1)) = n/(n+1)。注意 ℕ 到 ℝ 的强制转换。
@hint1 归纳步：n/(n+1) + 1/((n+1)(n+2)) = (n+1)/(n+2)。
@hint2 先 `rw [telSum, ih]`，再 `push_cast` 统一强制转换。
@hint3 用 `field_simp` 去分母，最后 `ring`。
-/
noncomputable def telSum : ℕ → ℝ
  | 0 => 0
  | n + 1 => telSum n + 1 / ((n + 1 : ℝ) * (n + 2 : ℝ))

theorem ex_telSum_eq (n : ℕ) : telSum n = n / (n + 1 : ℝ) := by
  induction n with
  | zero => simp [telSum]
  | succ n ih =>
    rw [telSum, ih]
    push_cast
    field_simp
    ring
