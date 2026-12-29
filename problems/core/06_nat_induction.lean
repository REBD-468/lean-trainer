import Mathlib

/-! @set core -/

/-! # 第六层：自然数、求和与归纳
目标：用 `∑ i ∈ Finset.range n, f i` 写有限和，用 `induction` 和 `Finset.sum_range_succ` 证明求和公式，
以及在 ℕ、ℤ 上处理整除。注意：`Finset.range n` 是 {0, 1, …, n − 1}。 -/

/-! @problem 6.1
@title 相邻两数之积是偶数
@level 2
@tags 自然数, 整除, 奇偶分类
@desc 对任意自然数 n，2 ∣ n(n + 1)。
@hint1 按 n 的奇偶分两种情况：`rcases Nat.even_or_odd n with ⟨m, rfl⟩ | ⟨m, rfl⟩`。偶数是 m + m，奇数是 2m + 1。
@hint2 `2 ∣ x` 的意思是存在 c 使 x = 2 * c，可以用 `⟨c, 证明⟩` 直接给出 c。
@hint3 偶数情况 `exact ⟨m * (m + m + 1), by ring⟩`；奇数情况 `exact ⟨(2 * m + 1) * (m + 1), by ring⟩`。
-/
theorem ex_two_dvd_mul_succ (n : ℕ) : 2 ∣ n * (n + 1) := by
  rcases Nat.even_or_odd n with ⟨m, rfl⟩ | ⟨m, rfl⟩
  · exact ⟨m * (m + m + 1), by ring⟩
  · exact ⟨(2 * m + 1) * (m + 1), by ring⟩

/-! @problem 6.2
@title 等差求和公式
@level 2
@tags 归纳, 求和, Finset.sum_range_succ
@desc 2 × (0 + 1 + ⋯ + n) = n(n + 1)。乘 2 是为了避开自然数除法。
@hint1 对 n 归纳。n = 0 时 `simp` 即可。
@hint2 归纳步先用 `Finset.sum_range_succ` 把和的最后一项拆出来，再用 `mul_add` 分配，就能用上归纳假设 ih。
@hint3 `rw [Finset.sum_range_succ, mul_add, ih]` 之后 `ring`。
-/
theorem ex_sum_id (n : ℕ) : 2 * (∑ i ∈ Finset.range (n + 1), i) = n * (n + 1) := by
  induction n with
  | zero => simp
  | succ n ih =>
    rw [Finset.sum_range_succ, mul_add, ih]
    ring

/-! @problem 6.3
@title 平方和公式
@level 2
@tags 归纳, 求和, Finset.sum_range_succ
@desc 6 × (0² + 1² + ⋯ + n²) = n(n + 1)(2n + 1)。
@hint1 和 6.2 的结构完全一样：对 n 归纳，`zero` 情况 `simp`。
@hint2 归纳步：`rw [Finset.sum_range_succ, mul_add, ih]`。
@hint3 最后剩下一个多项式恒等式，交给 `ring`。
-/
theorem ex_sum_sq (n : ℕ) :
    6 * (∑ i ∈ Finset.range (n + 1), i ^ 2) = n * (n + 1) * (2 * n + 1) := by
  induction n with
  | zero => simp
  | succ n ih =>
    rw [Finset.sum_range_succ, mul_add, ih]
    ring

/-! @problem 6.4
@title 等比求和
@level 2
@tags 归纳, 求和, 整数
@desc ({{a}} − 1)(1 + {{a}} + {{a}}² + ⋯ + {{a}}ⁿ⁻¹) = {{a}}ⁿ − 1，在整数 ℤ 上计算。
@param a 2..9 = 3
@hint1 对 n 归纳。n = 0 时左边是空和，`simp`。
@hint2 归纳步：`rw [Finset.sum_range_succ, mul_add, ih]`，把归纳假设代进去。
@hint3 剩下 {{a}}ⁿ − 1 + ({{a}} − 1)·{{a}}ⁿ = {{a}}ⁿ⁺¹ − 1，用 `ring`。
-/
theorem ex_geom_sum (n : ℕ) :
    (/-{a}-/3 - 1) * (∑ i ∈ Finset.range n, (/-{a}-/3 : ℤ) ^ i) = /-{a}-/3 ^ n - 1 := by
  induction n with
  | zero => simp
  | succ n ih =>
    rw [Finset.sum_range_succ, mul_add, ih]
    ring

/-! @problem 6.5
@title 归纳证整除
@level 2
@tags 归纳, 整除, 整数, linarith
@desc 对任意自然数 n，{{a-1}} ∣ {{a}}ⁿ − 1（在整数 ℤ 上）。
@param a 3..9 = 4
@hint1 对 n 归纳。n = 0 时 {{a}}⁰ − 1 = 0，`simp`。
@hint2 归纳步：`obtain ⟨c, hc⟩ := ih` 得到 {{a}}ⁿ − 1 = {{a-1}}c。想一想 {{a}}ⁿ⁺¹ − 1 等于 {{a-1}} 乘以什么。
@hint3 `exact ⟨{{a}} * c + 1, by rw [pow_succ]; linarith⟩`
-/
theorem ex_dvd_pow_sub_one (n : ℕ) : (/-{a-1}-/3 : ℤ) ∣ /-{a}-/4 ^ n - 1 := by
  induction n with
  | zero => simp
  | succ n ih =>
    obtain ⟨c, hc⟩ := ih
    exact ⟨/-{a}-/4 * c + 1, by rw [pow_succ]; linarith⟩

/-! @problem 6.6
@title 伯努利不等式
@level 3
@tags 归纳, 不等式, nlinarith, 强制转换
@desc 若 x ≥ −1，则对任意自然数 n，(1 + x)ⁿ ≥ 1 + n·x。
@hint1 对 n 归纳。归纳步把 (1 + x)ⁿ⁺¹ 写成 (1 + x)ⁿ · (1 + x)：`rw [pow_succ]`。
@hint2 归纳假设两边同乘非负数 1 + x：`mul_le_mul_of_nonneg_right ih h1`，其中 h1 : 0 ≤ 1 + x。展开后多出一项 n·x² ≥ 0。
@hint3 `push_cast` 处理 ↑(n + 1)，再 `nlinarith [mul_le_mul_of_nonneg_right ih h1, h2]`，h2 : 0 ≤ n * x ^ 2 可由 `positivity` 得到。
-/
theorem ex_bernoulli (x : ℝ) (hx : -1 ≤ x) (n : ℕ) : 1 + (n : ℝ) * x ≤ (1 + x) ^ n := by
  induction n with
  | zero => simp
  | succ n ih =>
    rw [pow_succ]
    have h1 : 0 ≤ 1 + x := by linarith
    have h2 : 0 ≤ (n : ℝ) * x ^ 2 := by positivity
    push_cast
    nlinarith [mul_le_mul_of_nonneg_right ih h1, h2]

/-! @problem 6.7
@title 斐波那契前缀和
@level 3
@tags 归纳, 递归定义, 求和, omega
@desc 用递归定义斐波那契数列 fibo，证明 fibo 0 + fibo 1 + ⋯ + fibo (n − 1) + 1 = fibo (n + 1)。
@hint1 对 n 归纳。n = 0 时 `simp [fibo]`。
@hint2 归纳步用 `Finset.sum_range_succ` 拆出最后一项；fibo (n + 2) 按定义等于 fibo n + fibo (n + 1)，可以 `rw [show fibo (n + 1 + 1) = fibo n + fibo (n + 1) from rfl]`。
@hint3 剩下的等式把和与 fibo 的值都当作未知数，用归纳假设 ih 加 `omega` 就能完成。
-/
def fibo : ℕ → ℕ
  | 0 => 0
  | 1 => 1
  | n + 2 => fibo n + fibo (n + 1)

theorem ex_fibo_sum (n : ℕ) : (∑ i ∈ Finset.range n, fibo i) + 1 = fibo (n + 1) := by
  induction n with
  | zero => simp [fibo]
  | succ n ih =>
    rw [Finset.sum_range_succ, show fibo (n + 1 + 1) = fibo n + fibo (n + 1) from rfl]
    omega
