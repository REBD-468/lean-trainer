# 示例讲义：可直接导入的 Markdown（格式 3）

这份文件演示练习器如何从普通讲义里识别题目。导入：

```
lean-trainer import examples/sample_handout.md
```

## 预备定义

下面这个定义不含 sorry，会作为共享定义，被后面引用它的题目自动带入。

```lean
def IsEven (n : ℕ) : Prop := ∃ k, n = 2 * k
```

### 1 偶数加偶数 ★

**数学题**：两个偶数之和是偶数。

```lean
theorem ex_even_add (a b : ℕ) (ha : IsEven a) (hb : IsEven b) : IsEven (a + b) := by
  sorry
```

**策略提示**：先把 ha、hb 拆开得到 a = 2k、b = 2m。

用 `obtain ⟨k, rfl⟩ := ha` 拆开，然后 `use k + m`。

最后目标是 2k + 2m = 2(k + m)，用 `ring`。

<!-- solution -->
```lean
  obtain ⟨k, rfl⟩ := ha
  obtain ⟨m, rfl⟩ := hb
  exact ⟨k + m, by ring⟩
```

### 2 平方非负的推论 ★★

**数学题**：对任意实数 a, b，2ab ≤ a² + b²。

```lean
example (a b : ℝ) : 2 * a * b ≤ a ^ 2 + b ^ 2 := by
  sorry
```

**策略提示**：(a − b)² ≥ 0 展开即可。

```lean
  nlinarith [sq_nonneg (a - b)]
```
