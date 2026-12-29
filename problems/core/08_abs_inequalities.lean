import Mathlib

/-! @set core -/

/-! # 第八层：绝对值与不等式
目标：会用 `abs_le` / `abs_lt` 把绝对值不等式拆成两个普通不等式，会“配方”后交给 `nlinarith`，
会处理带分式的不等式。 -/

/-! @problem 8.1
@title 绝对值的对称性
@level 1
@tags 绝对值, 引理检索
@desc |a − b| = |b − a|。
@hint1 这是一条现成的引理。试着用 `exact?` 让 Lean 帮你找。
@hint2 引理名字的规律：abs + sub + comm（交换）。
@hint3 `exact abs_sub_comm a b`
-/
theorem ex_abs_sub_comm (a b : ℝ) : |a - b| = |b - a| := by
  exact abs_sub_comm a b

/-! @problem 8.2
@title 解绝对值不等式
@level 1
@tags 绝对值, abs_lt, linarith
@desc 若 |x − {{a}}| < {{r}}，则 {{a-r}} < x < {{a+r}}。
@param a 1..9 = 3
@param r 1..5 = 2
@hint1 |y| < r 等价于 −r < y 且 y < r，对应的引理是 `abs_lt`。
@hint2 `rw [abs_lt] at h` 把假设拆开，`obtain ⟨h1, h2⟩ := h`。
@hint3 `constructor <;> linarith`
-/
theorem ex_abs_lt_solve (x : ℝ) (h : |x - /-{a}-/3| < /-{r}-/2) :
    /-{a-r}-/1 < x ∧ x < /-{a+r}-/5 := by
  rw [abs_lt] at h
  obtain ⟨h1, h2⟩ := h
  constructor <;> linarith

/-! @problem 8.3
@title 三个数的三角不等式
@level 2
@tags 绝对值, 三角不等式, abs_le
@desc |a + b + c| ≤ |a| + |b| + |c|。
@hint1 把目标用 `abs_le` 拆成 −(|a| + |b| + |c|) ≤ a + b + c 和 a + b + c ≤ |a| + |b| + |c| 两部分。
@hint2 每个数都满足 −|t| ≤ t ≤ |t|，对应引理 `neg_abs_le t` 和 `le_abs_self t`。
@hint3 `rw [abs_le]` 后 `constructor <;> linarith [le_abs_self a, le_abs_self b, le_abs_self c, neg_abs_le a, neg_abs_le b, neg_abs_le c]`。
-/
theorem ex_abs_add_three (a b c : ℝ) : |a + b + c| ≤ |a| + |b| + |c| := by
  rw [abs_le]
  constructor <;>
    linarith [le_abs_self a, le_abs_self b, le_abs_self c,
      neg_abs_le a, neg_abs_le b, neg_abs_le c]

/-! @problem 8.4
@title 配方证明恒正
@level 2
@tags 不等式, 配方, nlinarith
@desc 对任意实数 x，x² + {{2*b}}x + {{c}} > 0。
@param b 1..5 = 1
@param c 2..40 = 3
@where c > b * b
@hint1 配方：x² + {{2*b}}x + {{c}} = (x + {{b}})² + {{c - b*b}}。
@hint2 把“平方非负”这个事实交给 `nlinarith`：`sq_nonneg (x + {{b}})`。
@hint3 `nlinarith [sq_nonneg (x + {{b}})]`
-/
theorem ex_quadratic_pos (x : ℝ) : 0 < x ^ 2 + /-{2*b}-/2 * x + /-{c}-/3 := by
  nlinarith [sq_nonneg (x + /-{b}-/1)]

/-! @problem 8.5
@title 绝对值的乘积
@level 2
@tags 绝对值, abs_mul, nlinarith
@desc 若 |x| < 1 且 |y| < 1，则 |xy| < 1。
@hint1 先用 `abs_mul` 把 |x * y| 改写成 |x| * |y|。
@hint2 接下来是关于 |x|、|y| 的普通不等式，还要知道它们非负：`abs_nonneg x`。
@hint3 `rw [abs_mul]` 后 `nlinarith [abs_nonneg x, abs_nonneg y]`。
-/
theorem ex_abs_mul_lt_one (x y : ℝ) (hx : |x| < 1) (hy : |y| < 1) : |x * y| < 1 := by
  rw [abs_mul]
  nlinarith [abs_nonneg x, abs_nonneg y]

/-! @problem 8.6
@title x + 1/x ≥ 2
@level 2
@tags 不等式, 分式, nlinarith
@desc 若 x > 0，则 x + 1/x ≥ 2。
@hint1 等价于 (x − 1)² ≥ 0 两边除以 x。关键是让 `nlinarith` 知道 x · (1/x) = 1。
@hint2 `have hx0 : x ≠ 0 := ne_of_gt hx`，`have h1 : x * (1 / x) = 1 := by field_simp`。
@hint3 `nlinarith [sq_nonneg (x - 1), h1]`
-/
theorem ex_add_inv_ge_two (x : ℝ) (hx : 0 < x) : x + 1 / x ≥ 2 := by
  have hx0 : x ≠ 0 := ne_of_gt hx
  have h1 : x * (1 / x) = 1 := by field_simp
  nlinarith [sq_nonneg (x - 1), h1]

/-! @problem 8.7
@title 由平方比较大小
@level 3
@tags 不等式, 反证法, nlinarith
@desc 若 a, b ≥ 0 且 a² ≤ b²，则 a ≤ b。
@hint1 反证：假设 b < a，`by_contra hlt` 再 `push_neg at hlt`。
@hint2 这时 a − b > 0 且 a + b > 0，两者相乘得 a² − b² > 0，与假设矛盾。
@hint3 `nlinarith [mul_pos (sub_pos.mpr hlt) (add_pos_of_pos_of_nonneg (lt_of_le_of_lt hb hlt) hb)]`
-/
theorem ex_le_of_sq_le (a b : ℝ) (ha : 0 ≤ a) (hb : 0 ≤ b) (h : a ^ 2 ≤ b ^ 2) : a ≤ b := by
  by_contra hlt
  push_neg at hlt
  nlinarith [mul_pos (sub_pos.mpr hlt) (add_pos_of_pos_of_nonneg (lt_of_le_of_lt hb hlt) hb)]
