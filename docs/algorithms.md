# Algorithms

## DHABT — Dialect-Honest Allocation under Budgeted Testing (original, by Sharif)

**Unsolved sub-problem.** Survey sampling optimises a pooled mean; LLM eval
platforms sample uniformly or by traffic. Neither optimises the quantity a
dialect release decision turns on — worst-dialect accuracy and the
MSA-minus-worst gap — under a hard item budget, per-dialect rating costs,
domain-coverage requirements and a noisy pilot. In the sources searched
(DialectalArabicMMLU, ArabicMMLU, HELM Arabic, Open Arabic LLM Leaderboard,
lm-eval-harness, LangSmith/Braintrust/Langfuse docs, Lahja regression
testing), no allocator with this objective + constraint combination was
found; that searched-source gap is the novelty claim, nothing stronger.

**Formulation.** Strata s = dialect × domain, population N_s, pilot accuracy
p̂_s shrunk toward the pooled pilot (strength 30). Choose integer a_s:

```
minimise  Σ_d w_d·Var(acc_d) + w_gap·Var(gap) + 0.25·Var(pooled)
s.t.      Σ a_s = B,  a_s ≥ 2,  Σ_{s∈d} a_s ≥ 0.10·B,  a_s ≤ N_s
```
w is raised for the pilot-worst dialect (3+1) and MSA (2+1), 1 elsewhere.
The objective is separable convex in a_s, so the unconstrained optimum is
weighted Neyman a_s ∝ sqrt(coef_s·p_s(1−p_s)/cost_d); floors/caps are then
repaired by water-filling and integer rounding that preserves the total.

**Sequential layer.** Batches are allocated by DHABT; after each batch the
worst-dialect drop estimate is tested against an alpha-spending boundary
z(t)=1.96/t^0.25 (t = information fraction) with a futility stop. This
controls false alarms near α while stopping early on clear signal —
naive fixed-z peeking is included as a baseline and is not recommended.

**Complexity.** O(S log S) allocation for S strata; O(batch) gate update.
**Edge cases.** Budget below stratum floors → explicit error; stratum cap
below floor → cap wins; missing pilot → pooled prior; cost multipliers
divide weights by sqrt(cost). **Failure mode.** If the pilot misidentifies
the worst dialect, weights are misdirected — shrinkage + floors bound the
damage, and the ablation table quantifies it.

**Defense in one breath.** "Uniform sampling spends equally where the
decision is already certain and where it is not. DHABT spends where the
release decision is actually made — the worst dialect and its gap to MSA —
without starving any dialect below a floor, and stops spending when the
sequential boundary has decided."

## Adapted ready-made algorithms (before/after, same draws)

- **Neyman allocation → decision-weighted Neyman (DHABT core):** gap RMSE
  at 1,400 items 0.0429 → 0.0410; worst-dialect 0.0310 → 0.0306; pooled
  0.0127 → 0.0130 (worse, declared trade-off).
- **Empirical-Bayes shrinkage → gap-aware shrinkage:** plain shrinkage
  biases the gap estimate by −0.0065; gap-aware adaptation reduces bias to
  −0.0050 but plain shrinkage keeps better RMSE (0.0367 vs 0.0376). Both
  printed; choose by whether bias or RMSE matters for your gate.
- **Alpha-spending (clinical trials) → dialect regression gate:** boundary
  exponent and futility rule adapted to batch eval costs; see benchmarks.
- **Arabic orthographic folding** for keyword baseline: 24.65% → 24.67%
  overall — negligible, printed as a negative result.

## Ready-made, as-is
Wilson intervals, McNemar paired test, bootstrap CIs, TF-IDF overlap,
token-Jaccard leakage audit.
