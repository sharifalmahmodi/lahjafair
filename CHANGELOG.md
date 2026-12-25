# Changelog
## 0.4.0 — 2026-12-25
- Allocation feasibility contract. `allocate()` stated sum == budget,
  a_s <= n_pop and a per-dialect floor but validated none of them: on the
  real 192 Arabic strata (population 18,810), a budget of 20,691 returned
  sum 19,002 with all 192 strata allocated one phantom item over their
  population cap, and budget 50,000 returned the same 19,002 — silently,
  as a successful CLI/worker allocation. Aggregate-impossible dialect floors
  (0.25 x 6 dialects) were likewise violated silently (a dialect smaller
  than its floor saturates at its whole population — kept, now documented), negative n_pop returned a negative
  allocation, pilot_p outside [0, 1] was silently clamped, and
  non-positive costs crashed with raw ZeroDivisionError/math-domain
  errors. Such requests are now refused with `AllocationInfeasibleError`
  naming the constraint (CLI exits 3; worker jobs fail by name); integer
  rounding is cap-aware and repairs dialect floors. Feasible allocations
  are unchanged: byte-identical to legacy on all 38 swept feasible cases
  (budgets 384..18,810, all methods, cost variants), so headline
  allocation numbers stand. Pre-registered benchmark:
  `scripts/allocation_feasibility_benchmark.py`,
  `docs/allocation-feasibility.json` (bar B1 did not trip as written at
  budget = population + 1 — sum matched, one phantom item; recorded in
  the JSON).
## 0.3.0 — 2026-12-24
- Recorded-prediction identity contract. The pre-0.3.0 key `qid|dialect`
  omitted the domain, but qid repeats across domains: on the real
  21,945-item DialectalArabicMMLU set there are only 100 qids x 32 domains,
  so legacy keys collide on 100% of items (700 unique keys, max
  multiplicity 32). An oracle prediction set imported through legacy keys
  scored 27.8% instead of 100%; longest-choice predictions changed on
  73.1% of items and accuracy moved 27.55% -> 24.23%, flipping the
  MSA-minus-MAG gap sign. Canonical key is now `domain|qid|dialect`
  (`prediction_key()`); legacy `qid|dialect` / bare-`qid` keys are accepted
  only when they match exactly one item and refused when ambiguous;
  missing predictions are refused by default instead of silently
  defaulting to choice 0 (`--allow-missing-predictions` opts in, counted
  in the report as `prediction_keys`); non-integer or out-of-range values
  are refused. CLI exits 3 naming the problem. Pre-registered benchmark:
  `scripts/prediction_identity_benchmark.py`, `docs/prediction-identity.json`.
## 0.2.0 — 2026-12-23
- Paired (cluster) bootstrap for the MSA-minus-worst-dialect gap CI:
  resamples parallel (domain, qid) item clusters across dialects instead
  of resampling dialects independently, which destroyed item-difficulty
  correlation and inflated the interval. Falls back to independent
  resampling (reported in `method`) when item keys do not align.
  Pre-registered benchmark (`scripts/paired_bootstrap_benchmark.py`,
  `docs/paired-bootstrap.json`): known-truth coverage 96.0% at mean width
  6.97 pts vs independent 98.5% at 7.87 (200 trials, ratio 1.129); on the
  real 18,810 Arabic items with the longest-choice baseline, CI width
  1.43 vs 3.80 pts; correctness correlation vs MSA 0.76-0.91.
## 0.1.0 — 2026-12-20
- First release: dataset registry + ingest, leakage/bias audit, model adapters
  (built-in baselines, recorded predictions, OpenAI-compatible HTTP),
  per-dialect scoring with Wilson CIs and gap reporting, DHABT budget
  allocation, sequential regression gate, worker queue, Arabic RTL console,
  SDK, CLI, Docker Compose self-hosting.
