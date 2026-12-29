import Mathlib

/-! @set core -/

/-! # 第七层：集合与函数
目标：把“x ∈ s ∩ t”看成“x ∈ s ∧ x ∈ t”，把集合相等化归为“对每个 x 两边成员关系等价”（`ext`），
并会处理像 f '' s、原像 f ⁻¹' t、单射与满射。 -/

/-! @problem 7.1
@title 交集包含于每一部分
@level 1
@tags 集合, 子集, intro
@desc 对任意集合 s, t，有 s ∩ t ⊆ s。
@hint1 s ⊆ t 的意思是 ∀ x, x ∈ s → x ∈ t，所以先 `intro x hx`。
@hint2 hx : x ∈ s ∩ t 本质上是一个合取，`hx.1` 就是 x ∈ s。
@hint3 `intro x hx` 之后 `exact hx.1`。
-/
theorem ex_inter_subset_left {α : Type*} (s t : Set α) : s ∩ t ⊆ s := by
  intro x hx
  exact hx.1

/-! @problem 7.2
@title 每一部分包含于并集
@level 1
@tags 集合, 子集, 析取
@desc 对任意集合 s, t，有 s ⊆ s ∪ t。
@hint1 x ∈ s ∪ t 本质上是 x ∈ s ∨ x ∈ t。
@hint2 `intro x hx`，然后证明析取的左边。
@hint3 `exact Or.inl hx`
-/
theorem ex_subset_union_left {α : Type*} (s t : Set α) : s ⊆ s ∪ t := by
  intro x hx
  exact Or.inl hx

/-! @problem 7.3
@title 用 ext 证明集合相等
@level 1
@tags 集合, ext, 集合相等
@desc 交集可交换：s ∩ t = t ∩ s。
@hint1 两个集合相等，当且仅当它们有相同的元素：`ext x` 把目标变成 x ∈ s ∩ t ↔ x ∈ t ∩ s。
@hint2 `constructor` 拆成两个方向，每个方向都是“拆开合取再交换”。
@hint3 每个方向：`rintro ⟨h1, h2⟩` 然后 `exact ⟨h2, h1⟩`。
-/
theorem ex_inter_comm {α : Type*} (s t : Set α) : s ∩ t = t ∩ s := by
  ext x
  constructor
  · rintro ⟨h1, h2⟩
    exact ⟨h2, h1⟩
  · rintro ⟨h1, h2⟩
    exact ⟨h2, h1⟩

/-! @problem 7.4
@title 交对并的分配律
@level 2
@tags 集合, ext, rintro, 分配律
@desc s ∩ (t ∪ u) = (s ∩ t) ∪ (s ∩ u)。
@hint1 `ext x` 后 `constructor`，两个方向都需要分情况。
@hint2 → 方向：`rintro ⟨hs, ht | hu⟩` 一次拆出 x ∈ s 并对 t ∪ u 分情况。← 方向：`rintro (⟨hs, ht⟩ | ⟨hs, hu⟩)`。
@hint3 各情况分别 `exact Or.inl ⟨hs, ht⟩`、`exact Or.inr ⟨hs, hu⟩`、`exact ⟨hs, Or.inl ht⟩`、`exact ⟨hs, Or.inr hu⟩`。
-/
theorem ex_inter_union_distrib {α : Type*} (s t u : Set α) :
    s ∩ (t ∪ u) = (s ∩ t) ∪ (s ∩ u) := by
  ext x
  constructor
  · rintro ⟨hs, ht | hu⟩
    · exact Or.inl ⟨hs, ht⟩
    · exact Or.inr ⟨hs, hu⟩
  · rintro (⟨hs, ht⟩ | ⟨hs, hu⟩)
    · exact ⟨hs, Or.inl ht⟩
    · exact ⟨hs, Or.inr hu⟩

/-! @problem 7.5
@title 像保持包含关系
@level 2
@tags 集合, 像, rintro
@desc 若 s ⊆ t，则 f '' s ⊆ f '' t。（f '' s 是 s 在 f 下的像）
@hint1 y ∈ f '' s 的意思是：存在 x ∈ s 使 f x = y。
@hint2 `rintro y ⟨x, hx, rfl⟩` 直接把 y 替换成 f x。
@hint3 然后 `exact ⟨x, h hx, rfl⟩`。
-/
theorem ex_image_mono {α β : Type*} (f : α → β) (s t : Set α) (h : s ⊆ t) :
    f '' s ⊆ f '' t := by
  rintro y ⟨x, hx, rfl⟩
  exact ⟨x, h hx, rfl⟩

/-! @problem 7.6
@title 集合包含于像的原像
@level 2
@tags 集合, 像, 原像
@desc s ⊆ f ⁻¹' (f '' s)。（f ⁻¹' t 是 t 在 f 下的原像，x ∈ f ⁻¹' t 就是 f x ∈ t）
@hint1 `intro x hx`，目标 x ∈ f ⁻¹' (f '' s) 按定义就是 f x ∈ f '' s。
@hint2 要证 f x 在像里，需要找一个 s 中的元素映到 f x，x 自己就行。
@hint3 `exact ⟨x, hx, rfl⟩`
-/
theorem ex_subset_preimage_image {α β : Type*} (f : α → β) (s : Set α) :
    s ⊆ f ⁻¹' (f '' s) := by
  intro x hx
  exact ⟨x, hx, rfl⟩

/-! @problem 7.7
@title 单射的复合仍是单射
@level 2
@tags 函数, 单射, 复合
@desc 若 f 和 g 都是单射，则 g ∘ f 也是单射。
@hint1 `Function.Injective h` 的意思是：∀ a b, h a = h b → a = b。先 `intro x y hxy`。
@hint2 hxy : (g ∘ f) x = (g ∘ f) y 就是 g (f x) = g (f y)。先用 g 的单射性得到 f x = f y。
@hint3 `exact hf (hg hxy)`
-/
theorem ex_injective_comp {α β γ : Type*} (f : α → β) (g : β → γ)
    (hf : Function.Injective f) (hg : Function.Injective g) : Function.Injective (g ∘ f) := by
  intro x y hxy
  exact hf (hg hxy)

/-! @problem 7.8
@title 一次函数是单射
@level 2
@tags 函数, 单射, linarith
@desc 函数 x ↦ {{a}}x + {{b}}（ℝ → ℝ）是单射。
@param a 2..9 = 3
@param b 1..9 = 7
@hint1 `intro x y h`，h 说两个函数值相等。
@hint2 h 里的函数写法可能还没化简，可以先把它改写成清楚的形式：`have h' : {{a}} * x + {{b}} = {{a}} * y + {{b}} := h`。
@hint3 然后 `linarith`。
-/
theorem ex_linear_injective : Function.Injective (fun x : ℝ => /-{a}-/3 * x + /-{b}-/7) := by
  intro x y h
  have h' : /-{a}-/3 * x + /-{b}-/7 = /-{a}-/3 * y + /-{b}-/7 := h
  linarith

/-! @problem 7.9
@title 一次函数是满射
@level 2
@tags 函数, 满射, use, ring
@desc 函数 x ↦ 3x + 7（ℝ → ℝ）是满射。
@hint1 `Function.Surjective f` 的意思是：∀ y, ∃ x, f x = y。先 `intro y`，再解方程 3x + 7 = y。
@hint2 `use (y - 7) / 3`。剩下的目标可以用 `show` 写成清楚的形式。
@hint3 `show 3 * ((y - 7) / 3) + 7 = y` 之后 `ring`。
-/
theorem ex_linear_surjective : Function.Surjective (fun x : ℝ => 3 * x + 7) := by
  intro y
  use (y - 7) / 3
  show 3 * ((y - 7) / 3) + 7 = y
  ring
