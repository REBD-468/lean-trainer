import Mathlib

/-! @set core -/

/-! # 第三层：数列、极限与单调有界
本层共用下面的 ε-N 定义（导入时自动带入引用它的题目）。
3.1 练习：先不看下面的定义，自己写出“数列 u 趋于 l”的定义，再对照。 -/

/-! @shared seq_limit -/
def seq_limit (u : ℕ → ℝ) (l : ℝ) : Prop :=
  ∀ ε > 0, ∃ N : ℕ, ∀ n ≥ N, |u n - l| ≤ ε

/-! @problem 3.2
@title 常数数列的极限
@level 1
@tags 极限, ε-N
@desc 若 u n = l 对所有 n 成立，则 u → l。
@hint1 任给 ε > 0，N 取多少都行，取 0 最简单。
@hint2 `intro ε hε`，`use 0`，`intro n _`，然后用 `simp [h]` 化简。
@hint3 化简后目标是 `0 ≤ ε`，由 `hε` 得到：`linarith` 或 `exact hε.le`。
-/
theorem ex_seq_limit_const {u : ℕ → ℝ} {l : ℝ}
    (h : ∀ n, u n = l) : seq_limit u l := by
  intro ε hε
  use 0
  intro n _
  simp [h]
  linarith

/-! @problem 3.3
@title 极限与正性（最终保持符号）
@level 2
@tags 极限, abs_le
@desc 若 u → l 且 l > 0，则存在 N，使得对所有 n ≥ N，u n ≥ l/{{m}}。
@param m 2..6 = 2
@hint1 u n ≥ l/{{m}} 等价于 u n − l ≥ −(l − l/{{m}})。把极限定义用在 ε = l − l/{{m}} 上（它大于 0）。
@hint2 `have hε : l - l / {{m}} > 0 := by linarith`，再 `rcases h (l - l / {{m}}) hε with ⟨N, hN⟩`。
@hint3 对 n ≥ N，`have := hN n hn`，用 `rw [abs_le] at this` 拆成两边，再 `linarith [this.1]`。
-/
theorem ex_eventually_ge_half {u : ℕ → ℝ} {l : ℝ}
    (h : seq_limit u l) (hl : 0 < l) :
    ∃ N : ℕ, ∀ n ≥ N, l / /-{m}-/2 ≤ u n := by
  have hε : l - l / /-{m}-/2 > 0 := by linarith
  rcases h (l - l / /-{m}-/2) hε with ⟨N, hN⟩
  use N
  intro n hn
  have := hN n hn
  rw [abs_le] at this
  linarith [this.1]

/-! @problem 3.4
@title 极限的加法
@level 2
@tags 极限, ε/2, max
@desc 若 u → a，v → b，则 u + v → a + b。
@hint1 经典的 ε/2 论证：两个数列各自误差不超过 ε/2。
@hint2 分别 `rcases hu (ε / 2) (by linarith) with ⟨N₁, h₁⟩` 和对 hv 同样处理，然后 `use max N₁ N₂`。
@hint3 n ≥ max N₁ N₂ 推出 n ≥ N₁：`le_trans (le_max_left _ _) hn`。最后可以 `rw [abs_le] at e1 e2 ⊢` 再 `constructor <;> linarith [e1.1, e1.2, e2.1, e2.2]`。
-/
theorem ex_seq_limit_add {u v : ℕ → ℝ} {a b : ℝ}
    (hu : seq_limit u a) (hv : seq_limit v b) :
    seq_limit (fun n => u n + v n) (a + b) := by
  intro ε hε
  rcases hu (ε / 2) (by linarith) with ⟨N₁, h₁⟩
  rcases hv (ε / 2) (by linarith) with ⟨N₂, h₂⟩
  use max N₁ N₂
  intro n hn
  have e1 := h₁ n (le_trans (le_max_left _ _) hn)
  have e2 := h₂ n (le_trans (le_max_right _ _) hn)
  rw [abs_le] at e1 e2 ⊢
  constructor <;> linarith [e1.1, e1.2, e2.1, e2.2]

/-! @problem 3.5
@title 有界数列乘无穷小
@level 3
@tags 极限, 有界, abs_mul
@desc 若 u 有界且 v → 0，则 u·v → 0。
@hint1 界 M 可能 ≤ 0，先换成一个确定为正的界，例如 K = max M 1。
@hint2 `obtain ⟨M, hM⟩ := hu`；把 hv 用在 ε / K 上（需要 `div_pos hε hKpos`）。
@hint3 `|u n * v n - 0| = |u n| * |v n|`（`sub_zero`、`abs_mul`），再用 `mul_le_mul` 得到 ≤ K * (ε / K) = ε，最后一步 `field_simp`。
-/
theorem ex_seq_limit_mul_zero {u v : ℕ → ℝ}
    (hu : ∃ M : ℝ, ∀ n, |u n| ≤ M) (hv : seq_limit v 0) :
    seq_limit (fun n => u n * v n) 0 := by
  obtain ⟨M, hM⟩ := hu
  have hKpos : (0 : ℝ) < max M 1 := lt_of_lt_of_le one_pos (le_max_right _ _)
  intro ε hε
  rcases hv (ε / max M 1) (div_pos hε hKpos) with ⟨N, hN⟩
  use N
  intro n hn
  have h1 : |u n| ≤ max M 1 := le_trans (hM n) (le_max_left _ _)
  have h2 : |v n| ≤ ε / max M 1 := by simpa using hN n hn
  rw [sub_zero, abs_mul]
  calc |u n| * |v n| ≤ max M 1 * (ε / max M 1) :=
        mul_le_mul h1 h2 (abs_nonneg _) hKpos.le
    _ = ε := by field_simp
