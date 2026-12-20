import Mathlib

/-! @set core -/

/-! # 第四层：导数、不等式与压轴方向
建议先把陈述写对并通过类型检查，证明作为长期目标逐步推进。 -/

/-! @problem 4.1
@title 多项式导数
@level 1
@tags 导数, HasDerivAt
@desc 函数 f(x) = x³ 在任意点 x 处的导数是 3x²。
@hint1 Mathlib 里有幂函数求导的现成引理。
@hint2 `hasDerivAt_pow 3 x` 给出 `HasDerivAt (fun x => x ^ 3) (↑3 * x ^ (3 - 1)) x`。
@hint3 形式和目标略有出入，用 `simpa using hasDerivAt_pow 3 x`；不行就 `convert hasDerivAt_pow 3 x using 1` 再 `norm_num`。
-/
theorem ex_hasDerivAt_cube (x : ℝ) :
    HasDerivAt (fun t : ℝ => t ^ 3) (3 * x ^ 2) x := by
  simpa using hasDerivAt_pow 3 x

/-! @problem 4.2
@title 链式法则
@level 2
@tags 导数, 链式法则
@desc 函数 f(x) = sin(x²) 的导数是 2x·cos(x²)。
@hint1 拆成内层 t ↦ t² 和外层 sin。
@hint2 `HasDerivAt.sin` 可以直接把 sin 套在一个已知导数的函数外面：`(hasDerivAt_pow 2 x).sin`。
@hint3 `have h := (hasDerivAt_pow 2 x).sin`，然后 `convert h using 1`，剩下的导数表达式用 `simp` 和 `ring` 整理。
-/
theorem ex_hasDerivAt_sin_sq (x : ℝ) :
    HasDerivAt (fun t : ℝ => Real.sin (t ^ 2)) (2 * x * Real.cos (x ^ 2)) x := by
  have h := (hasDerivAt_pow 2 x).sin
  convert h using 1
  simp
  ring

/-! @problem 4.3
@title 导数为正 ⇒ 端点值递增
@level 2
@tags 导数, 中值定理, 隐含前提
@desc 若 f 在 [a, b] 上连续、在 (a, b) 内导数恒正，则 f a < f b。思考：去掉连续性假设，能举出反例吗？
@hint1 拉格朗日中值定理：存在 c ∈ (a, b)，f'(c) = (f b − f a)/(b − a)。
@hint2 Mathlib 中是 `exists_hasDerivAt_eq_slope f f' hab hcont hf`。
@hint3 得到 `0 < (f b - f a) / (b - a)` 后，由 b − a > 0 推出 f b − f a > 0：试 `div_pos_iff_of_pos_right`，或 `rw [lt_div_iff₀ hba] at h`（名字随 Mathlib 版本变化，用 `exact?` 查）。
-/
theorem ex_lt_of_deriv_pos
    (f f' : ℝ → ℝ) (a b : ℝ) (hab : a < b)
    (hcont : ContinuousOn f (Set.Icc a b))
    (hf : ∀ x ∈ Set.Ioo a b, HasDerivAt f (f' x) x)
    (hpos : ∀ x ∈ Set.Ioo a b, 0 < f' x) :
    f a < f b := by
  obtain ⟨c, hc, hfc⟩ := exists_hasDerivAt_eq_slope f f' hab hcont hf
  have hp := hpos c hc
  rw [hfc] at hp
  have hba : 0 < b - a := sub_pos.mpr hab
  have := (div_pos_iff_of_pos_right hba).mp hp
  linarith

/-! @problem 4.4
@title 压轴风格：三角函数最大值
@level 3
@tags 导数, IsGreatest, 三角函数, 长期目标
@desc f(x) = 5cos x − cos 5x 在 [0, π/4] 上的最大值为 3√3（在 x = π/6 取到）。阶段目标：①陈述通过类型检查；②证明 3√3 属于值域；③上界部分作为长期目标。
@hint1 f'(x) = 5(sin 5x − sin x) = 10 cos 3x · sin 2x，在 (0, π/4) 内唯一零点为 π/6，f 先增后减。
@hint2 “属于集合”：取 x = π/6，用 `Real.cos_pi_div_six`（= √3/2），cos(5π/6) 写成 cos(π − π/6) 用 `Real.cos_pi_sub`。
@hint3 上界的一条路线：令 c = cos x，cos 5x = 16c⁵ − 20c³ + 5c，把 3√3 − f(x) 化为 c 的多项式，在 c ∈ [√2/2, 1] 上证明非负（nlinarith + 平方提示）。另一条路线是分两段用导数单调性引理。
-/
noncomputable def f44 (x : ℝ) : ℝ := 5 * Real.cos x - Real.cos (5 * x)

theorem ex_f44_max :
    IsGreatest {y : ℝ | ∃ x ∈ Set.Icc (0 : ℝ) (Real.pi / 4), f44 x = y}
      (3 * Real.sqrt 3) := by
  sorry

/-! @problem 4.5
@title 递推数列有上界
@level 3
@tags 归纳, Real.sqrt
@desc a₀ = 1，aₙ₊₁ = √({{r * (r - 1)}} + aₙ)，证明 aₙ < {{r}} 对所有 n 成立。
@param r 2..6 = 2
@hint1 √({{r * (r - 1)}} + aₙ) < {{r}} ⇔ {{r * (r - 1)}} + aₙ < {{r * r}}（右边 {{r}} > 0），而这正是归纳假设。
@hint2 关键引理 `Real.sqrt_lt'`：`0 < y → (√x < y ↔ x < y ^ 2)`。
@hint3 归纳步：`rw [seqA, Real.sqrt_lt' (by norm_num)]`，然后 `norm_num` 和 `linarith`。
-/
noncomputable def seqA : ℕ → ℝ
  | 0 => 1
  | n + 1 => Real.sqrt (/-{r * (r - 1)}-/2 + seqA n)

theorem ex_seqA_lt_two (n : ℕ) : seqA n < /-{r}-/2 := by
  induction n with
  | zero => norm_num [seqA]
  | succ n ih =>
    rw [seqA, Real.sqrt_lt' (by norm_num)]
    norm_num
    linarith

/-! @problem 4.6
@title 拆成互素整除
@level 3
@tags 整除, 互素, 余数分类
@desc 对任意自然数 n，30 ∣ n⁵ − n。建议先完成 1.4。
@hint1 30 = 2 × 3 × 5，两两互素。分别证明 2 ∣、3 ∣、5 ∣ n⁵ − n。
@hint2 组合：`Nat.Coprime.mul_dvd_of_dvd_of_dvd`，先组合出 6，再和 5 组合（6 与 5 互素）。
@hint3 单个整除按余数分类：`have : n % 5 = 0 ∨ n % 5 = 1 ∨ n % 5 = 2 ∨ n % 5 = 3 ∨ n % 5 = 4 := by omega`，配合 `Nat.pow_mod`、`Nat.sub_mod`；或转到 `ZMod 5` 用 `decide`。注意先证 n ≤ n⁵。
-/
theorem ex_pow_five_sub_self_dvd_thirty (n : ℕ) : 30 ∣ n ^ 5 - n := by
  sorry
