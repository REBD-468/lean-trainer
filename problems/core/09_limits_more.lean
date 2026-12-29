import Mathlib

/-! @set core -/

/-! # 第九层：数列极限进阶
沿用第三层的 ε-N 定义（导入时自动带入引用它的题目）。
本层练习：具体数列的极限、极限唯一性、数乘、夹逼定理、平移与绝对值。 -/

/-! @shared seq_limit -/
def seq_limit (u : ℕ → ℝ) (l : ℝ) : Prop :=
  ∀ ε > 0, ∃ N : ℕ, ∀ n ≥ N, |u n - l| ≤ ε

/-! @problem 9.1
@title 平移不改变极限
@level 1
@tags 极限, ε-N, omega
@desc 若 u → l，则数列 n ↦ u (n + 1) 也趋于 l。
@hint1 拿到 u 的 N 之后，同一个 N 对平移后的数列也适用。
@hint2 `intro ε hε`，`obtain ⟨N, hN⟩ := h ε hε`，`use N`，`intro n hn`。
@hint3 `exact hN (n + 1) (by omega)`
-/
theorem ex_seq_limit_shift {u : ℕ → ℝ} {l : ℝ} (h : seq_limit u l) :
    seq_limit (fun n => u (n + 1)) l := by
  intro ε hε
  obtain ⟨N, hN⟩ := h ε hε
  use N
  intro n hn
  exact hN (n + 1) (by omega)

/-! @problem 9.2
@title 1/(n+1) 趋于 0
@level 2
@tags 极限, ε-N, 阿基米德性质
@desc 数列 1/(n + 1) 的极限是 0。
@hint1 要 1/(n+1) ≤ ε，只要 n + 1 ≥ 1/ε。阿基米德性质：`exists_nat_gt (1 / ε)` 给出 N > 1/ε。
@hint2 `show |1 / ((n : ℝ) + 1) - 0| ≤ ε` 把目标写清楚；`rw [sub_zero, abs_of_pos (by positivity : (0 : ℝ) < 1 / ((n : ℝ) + 1))]` 去掉绝对值。
@hint3 用 `one_div_le_one_div_of_le`（0 < a → a ≤ b → 1/b ≤ 1/a）比较，再用 `one_div_one_div ε` 化简 1/(1/ε)。需要的不等式 (N : ℝ) ≤ n 由 `exact_mod_cast hn` 得到。
-/
theorem ex_seq_limit_inv_succ : seq_limit (fun n : ℕ => 1 / ((n : ℝ) + 1)) 0 := by
  intro ε hε
  obtain ⟨N, hN⟩ := exists_nat_gt (1 / ε)
  use N
  intro n hn
  have hn' : (N : ℝ) ≤ n := by exact_mod_cast hn
  have h1 : 0 < 1 / ε := by positivity
  have h2 : 1 / ε ≤ (n : ℝ) + 1 := by linarith
  show |1 / ((n : ℝ) + 1) - 0| ≤ ε
  rw [sub_zero, abs_of_pos (by positivity : (0 : ℝ) < 1 / ((n : ℝ) + 1))]
  calc 1 / ((n : ℝ) + 1) ≤ 1 / (1 / ε) := one_div_le_one_div_of_le h1 h2
    _ = ε := one_div_one_div ε

/-! @problem 9.3
@title 极限的数乘
@level 2
@tags 极限, ε-N, abs_mul
@desc 若 u → l，则 {{c}}·u → {{c}}·l。
@param c 2..9 = 3
@hint1 把 u 的极限定义用在 ε/{{c}} 上。
@hint2 目标 |{{c}} u n − {{c}} l| 可以改写成 {{c}} · |u n − l|：`rw [← mul_sub, abs_mul, abs_of_pos (by norm_num : (0 : ℝ) < {{c}})]`。先用 `show` 把目标写清楚。
@hint3 改写后用 `linarith` 结合 hN n hn。
-/
theorem ex_seq_limit_const_mul {u : ℕ → ℝ} {l : ℝ} (h : seq_limit u l) :
    seq_limit (fun n => /-{c}-/3 * u n) (/-{c}-/3 * l) := by
  intro ε hε
  obtain ⟨N, hN⟩ := h (ε / /-{c}-/3) (by linarith)
  use N
  intro n hn
  have := hN n hn
  show |/-{c}-/3 * u n - /-{c}-/3 * l| ≤ ε
  rw [← mul_sub, abs_mul, abs_of_pos (by norm_num : (0 : ℝ) < /-{c}-/3)]
  linarith

/-! @problem 9.4
@title 绝对值的极限
@level 2
@tags 极限, ε-N, 绝对值
@desc 若 u → l，则 |u| → |l|。
@hint1 关键不等式：||a| − |b|| ≤ |a − b|，Mathlib 里叫 `abs_abs_sub_abs_le_abs_sub`。
@hint2 同一个 N 就行：`intro ε hε`，`obtain ⟨N, hN⟩ := h ε hε`，`use N`，`intro n hn`。
@hint3 `exact le_trans (abs_abs_sub_abs_le_abs_sub (u n) l) (hN n hn)`
-/
theorem ex_seq_limit_abs {u : ℕ → ℝ} {l : ℝ} (h : seq_limit u l) :
    seq_limit (fun n => |u n|) |l| := by
  intro ε hε
  obtain ⟨N, hN⟩ := h ε hε
  use N
  intro n hn
  exact le_trans (abs_abs_sub_abs_le_abs_sub (u n) l) (hN n hn)

/-! @problem 9.5
@title 夹逼定理
@level 3
@tags 极限, ε-N, 夹逼, max
@desc 若对所有 n 有 u n ≤ v n ≤ w n，且 u → l、w → l，则 v → l。
@hint1 分别取 u 和 w 的 N₁、N₂，用 `max N₁ N₂` 让两个条件同时成立。
@hint2 `le_of_max_le_left hn` 和 `le_of_max_le_right hn` 分别给出 N₁ ≤ n 和 N₂ ≤ n。
@hint3 `rw [abs_le] at e1 e2 ⊢` 后 `constructor <;> linarith [huv n, hvw n]`。
-/
theorem ex_squeeze {u v w : ℕ → ℝ} {l : ℝ} (hu : seq_limit u l) (hw : seq_limit w l)
    (huv : ∀ n, u n ≤ v n) (hvw : ∀ n, v n ≤ w n) : seq_limit v l := by
  intro ε hε
  obtain ⟨N₁, h₁⟩ := hu ε hε
  obtain ⟨N₂, h₂⟩ := hw ε hε
  use max N₁ N₂
  intro n hn
  have e1 := h₁ n (le_of_max_le_left hn)
  have e2 := h₂ n (le_of_max_le_right hn)
  rw [abs_le] at e1 e2 ⊢
  constructor <;> linarith [huv n, hvw n]

/-! @problem 9.6
@title 极限的唯一性
@level 3
@tags 极限, ε-N, 反证法, 唯一性
@desc 若 u → a 且 u → b，则 a = b。
@hint1 反证：设 a ≠ b，则 |a − b| > 0。取 ε = |a − b|/4，在足够大的同一个 n 上，u n 同时靠近 a 和 b。
@hint2 `have hpos : 0 < |a - b| := abs_pos.mpr (sub_ne_zero.mpr hne)`；用 `max N₁ N₂` 作为共同的 n。
@hint3 证明 |a − b| ≤ |a − b|/2：`rw [abs_le] at e1 e2`，再对目标 `rw [abs_le]` 后 `constructor <;> linarith [e1.1, e1.2, e2.1, e2.2]`，最后 `linarith`。
-/
theorem ex_seq_limit_unique {u : ℕ → ℝ} {a b : ℝ} (ha : seq_limit u a) (hb : seq_limit u b) :
    a = b := by
  by_contra hne
  have hpos : 0 < |a - b| := abs_pos.mpr (sub_ne_zero.mpr hne)
  obtain ⟨N₁, h₁⟩ := ha (|a - b| / 4) (by linarith)
  obtain ⟨N₂, h₂⟩ := hb (|a - b| / 4) (by linarith)
  have e1 := h₁ (max N₁ N₂) (le_max_left _ _)
  have e2 := h₂ (max N₁ N₂) (le_max_right _ _)
  have key : |a - b| ≤ |a - b| / 2 := by
    rw [abs_le] at e1 e2
    rw [abs_le]
    constructor <;> linarith [e1.1, e1.2, e2.1, e2.2]
  linarith
