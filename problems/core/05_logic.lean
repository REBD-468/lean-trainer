import Mathlib

/-! @set core -/

/-! # 第五层：逻辑与量词
目标：熟悉 ∧ ∨ → ¬ ↔ ∀ ∃ 各自“怎么用”和“怎么证”。
口诀：目标是什么形状就用对应的“引入”策略，假设是什么形状就用对应的“拆解”策略。 -/

/-! @problem 5.1
@title 合取：拆开再装回
@level 1
@tags 逻辑, 合取, obtain
@desc 由 P ∧ Q 推出 Q ∧ P。
@hint1 假设 h : P ∧ Q 里装着两个证明，先把它们拿出来。
@hint2 `obtain ⟨hp, hq⟩ := h` 拆开假设；目标 Q ∧ P 可以用 `⟨_, _⟩` 一次给出两部分。
@hint3 `exact ⟨hq, hp⟩`
-/
theorem ex_and_swap (P Q : Prop) (h : P ∧ Q) : Q ∧ P := by
  obtain ⟨hp, hq⟩ := h
  exact ⟨hq, hp⟩

/-! @problem 5.2
@title 析取：分情况讨论
@level 1
@tags 逻辑, 析取, rcases
@desc 由 P ∨ Q 推出 Q ∨ P。
@hint1 已知“P 或 Q”，不知道是哪一个成立，只能两种情况都处理。
@hint2 `rcases h with hp | hq` 分成两个目标；在每个目标里用 `left` 或 `right` 选择要证的一边。
@hint3 第一种情况 `exact Or.inr hp`，第二种情况 `exact Or.inl hq`。
-/
theorem ex_or_swap (P Q : Prop) (h : P ∨ Q) : Q ∨ P := by
  rcases h with hp | hq
  · exact Or.inr hp
  · exact Or.inl hq

/-! @problem 5.3
@title 蕴含的传递
@level 1
@tags 逻辑, 蕴含, intro
@desc 若 P → Q 且 Q → R，则 P → R。
@hint1 目标是蕴含 P → R：先假设 P 成立（`intro`），再证 R。
@hint2 蕴含在 Lean 里就是函数：把 P 的证明喂给 P → Q，就得到 Q 的证明。
@hint3 `intro hp` 之后 `exact hqr (hpq hp)`。
-/
theorem ex_imp_trans (P Q R : Prop) (hpq : P → Q) (hqr : Q → R) : P → R := by
  intro hp
  exact hqr (hpq hp)

/-! @problem 5.4
@title 否定就是“推出矛盾”
@level 1
@tags 逻辑, 否定, 逆否
@desc 若 P → Q 且 ¬Q，则 ¬P。（逆否命题）
@hint1 在 Lean 里 ¬P 的意思是 P → False，所以可以对目标 `intro`。
@hint2 `intro hp` 之后目标是 False。手里有 Q 的否定，再造一个 Q 的证明就矛盾了。
@hint3 `exact hnq (hpq hp)`
-/
theorem ex_contrapositive (P Q : Prop) (hpq : P → Q) (hnq : ¬Q) : ¬P := by
  intro hp
  exact hnq (hpq hp)

/-! @problem 5.5
@title 等价与德摩根律
@level 2
@tags 逻辑, 等价, constructor, rintro
@desc ¬(P ∨ Q) ↔ ¬P ∧ ¬Q。
@hint1 证明 ↔ 要证两个方向：`constructor` 把它拆成 → 和 ←。
@hint2 → 方向：已知 h : ¬(P ∨ Q)，要证 ¬P：`fun hp => h (Or.inl hp)`；¬Q 同理。
@hint3 ← 方向：`rintro ⟨hnp, hnq⟩ (hp | hq)` 一次拆开前提并对 P ∨ Q 分情况，再分别 `exact hnp hp`、`exact hnq hq`。
-/
theorem ex_not_or_iff (P Q : Prop) : ¬(P ∨ Q) ↔ ¬P ∧ ¬Q := by
  constructor
  · intro h
    exact ⟨fun hp => h (Or.inl hp), fun hq => h (Or.inr hq)⟩
  · rintro ⟨hnp, hnq⟩ (hp | hq)
    · exact hnp hp
    · exact hnq hq

/-! @problem 5.6
@title 双重否定与反证法
@level 2
@tags 逻辑, 反证法, by_contra
@desc 由 ¬¬P 推出 P。（这一步需要经典逻辑：反证法）
@hint1 直接构造 P 的证明做不到，试试反证：假设 P 不成立。
@hint2 `by_contra hp` 之后有 hp : ¬P，目标是 False。
@hint3 `exact h hp`
-/
theorem ex_not_not (P : Prop) (h : ¬¬P) : P := by
  by_contra hp
  exact h hp

/-! @problem 5.7
@title ∃∀ 推出 ∀∃
@level 2
@tags 逻辑, 量词, obtain
@desc 若存在 x 使对所有 y 都有 R x y，则对每个 y 都存在 x 使 R x y。（反过来一般不成立，想一想为什么）
@hint1 目标以 ∀ y 开头，先 `intro`；然后把假设里的那个 x 取出来。
@hint2 `intro y`，`obtain ⟨x, hx⟩ := h`，此时 hx : ∀ y, R x y。
@hint3 `exact ⟨x, hx y⟩`
-/
theorem ex_exists_forall (R : ℕ → ℕ → Prop) (h : ∃ x, ∀ y, R x y) : ∀ y, ∃ x, R x y := by
  intro y
  obtain ⟨x, hx⟩ := h
  exact ⟨x, hx y⟩

/-! @problem 5.8
@title 不存在：否定一个存在命题
@level 2
@tags 逻辑, 存在量词, 否定, omega
@desc 不存在自然数 n 使得 {{a}} · n = {{a*k+r}}。
@param a 2..9 = 3
@param k 1..9 = 4
@param r 1..8 = 1
@where r < a
@hint1 ¬∃ 的意思是“假设存在，推出矛盾”。先用 `rintro` 把假想的 n 和等式取出来。
@hint2 `rintro ⟨n, hn⟩` 之后 hn : {{a}} * n = {{a*k+r}}。{{a*k+r}} 除以 {{a}} 余 {{r}}，所以不可能。
@hint3 `omega` 能自动处理这种自然数上的线性算术。
-/
theorem ex_not_exists_mul : ¬ ∃ n : ℕ, /-{a}-/3 * n = /-{a*k+r}-/13 := by
  rintro ⟨n, hn⟩
  omega

/-! @problem 5.9
@title ∀∃：对每个数找一个更大的
@level 1
@tags 逻辑, 量词, use
@desc 对任意实数 x，存在实数 y 使得 x < y 且 y < x + 1。
@hint1 先 `intro x`，再给出 y 的具体取值。
@hint2 取 y = x + 1/2：`use x + 1 / 2`。
@hint3 剩下的合取用 `constructor <;> linarith`。
-/
theorem ex_forall_exists_between : ∀ x : ℝ, ∃ y : ℝ, x < y ∧ y < x + 1 := by
  intro x
  use x + 1 / 2
  constructor <;> linarith
