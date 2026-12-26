# LahjaFair — dialect-fair Arabic LLM evaluation platform

**Your Arabic model does not have one accuracy. It has one per dialect — and
the average hides the worst.** Across 19 published models on
DialectalArabicMMLU (21,945 items), average accuracy falls from 62.8%
(English) to 51.9% (MSA) to **45.0% (Moroccan)**. LahjaFair is a self-hosted
evaluation platform that makes the release decision on the worst dialect and
its gap — and spends a fixed evaluation budget where that decision is made,
using **DHABT**, an original allocation + sequential-gate algorithm by
Sharif Ahmed Mohammed Musaed AL-MAHMODI.

![Dialect gap measured on real data](docs/screenshots/01-dialect-gap.png)
*Rendered from the real evaluation output in `docs/evaluation.json`.*

## Measured results (reproducible: `scripts/benchmark.py`)

| Question | Result |
|---|---|
| Gap-estimation RMSE at 1,400 items | **DHABT 0.0410** vs uniform 0.0437 vs plain Neyman 0.0429 |
| Worst-dialect RMSE at 1,400 | **DHABT 0.0306** vs uniform 0.0311 |
| Pooled RMSE at 1,400 | DHABT 0.0130 vs uniform 0.0129 — *slightly worse, by design trade-off* |
| Regression gate, 6-point dialect drop | **detects 67.3%** using 2,005 items avg vs fixed-budget 48.1% at 2,800 |
| Regression gate, no drop | stops at 1,830 items avg; false alarm 4.1% (within stated α=5%) |
| Real-data audit (21,945 items) | longest-choice heuristic scores 27.6% (chance 25%); 3,135 parallel item groups; 74 exact duplicates |
| Lexical overlap with MSA | Saudi 82.9% shared vocabulary vs Moroccan 52.4% |
| Recorded-prediction identity (0.3.0) | qid repeats across domains (100 qids x 32 domains), so the old `qid\|dialect` import key collided on **100%** of the 21,945 real items: an oracle imported through it scored **27.8%**, longest-choice predictions changed on **73.1%** of items (27.55% -> 24.23%). Canonical key is now `domain\|qid\|dialect`; ambiguous legacy keys and missing predictions are refused, not guessed (`scripts/prediction_identity_benchmark.py`, `docs/prediction-identity.json`) |
| Gap CI, paired vs independent bootstrap (0.2.0) | Items are parallel across dialects (correctness correlation vs MSA 0.76–0.91 on real items), so the gap CI now resamples item clusters, not dialects independently: known-truth coverage **96.0%** at width 6.97 pts vs independent 98.5% at 7.87 (200 trials); on real items width **1.43 vs 3.80 pts** (`scripts/paired_bootstrap_benchmark.py`, `docs/paired-bootstrap.json`) |
| Allocation feasibility (0.4.0) | `allocate()` stated sum = budget, per-stratum population caps and a dialect floor but validated none: on the real 192 Arabic strata (population 18,810) budget 20,691 returned sum **19,002** with **192 phantom items** over cap, budget 50,000 the same 19,002, silently. Aggregate-impossible floors and invalid inputs (negative `n_pop`, `pilot_p` outside [0,1], non-positive costs) are now refused by name; a dialect smaller than its floor saturates at its whole population (documented) (`AllocationInfeasibleError`, CLI exit 3); feasible allocations are byte-identical on all 38 swept cases (`scripts/allocation_feasibility_benchmark.py`, `docs/allocation-feasibility.json`) |

| Sequential gate contract (0.5.0) | The gate used the α=0.01 boundary (2.576) for **every** α≠0.05 at interim looks but hardcoded 1.959964 (α=0.05) at the final look: an α=0.01 gate DROPped at z=2.20, an α=0.10 gate was held to the α=0.01 boundary mid-run, α=0.001 still got 2.576, and a terminal DROP flipped to NO_DROP on an extra look. The exact normal quantile for the requested α now applies at every look, terminal decisions latch, and 14/14 invalid inputs (α outside (0,1), `max_items`≤0, NaN drop, zero/inf SE, items backwards/over max) are refused by name (`GateContractError`); default α=0.05 decisions match legacy on 224 swept cases except 3 zero-items DROPs, now CONTINUE (`scripts/gate_contract_benchmark.py`, `docs/gate-contract.json`) |

Allocation/sequential numbers are from a simulator calibrated on the 19
published per-dialect model profiles with modelled domain effects
(disclosed in `docs/benchmarks.md`); audit/lexical/baseline numbers are
measured directly on the real items. No field pilot yet — that is stated,
not hidden.

![DHABT allocation and sequential gate](docs/screenshots/02-dhabt-allocation-gate.png)
![Leakage and bias audit](docs/screenshots/03-leakage-audit.png)
![Paired bootstrap gap CI](docs/screenshots/04-paired-bootstrap.png)
*PIL rendering of the real benchmark output in `docs/paired-bootstrap.json`.*
![Recorded-prediction identity](docs/screenshots/05-prediction-identity.png)
*PIL rendering of the real benchmark output in `docs/prediction-identity.json`.*
![Allocation feasibility](docs/screenshots/06-allocation-feasibility.png)
*PIL rendering of the real benchmark output in `docs/allocation-feasibility.json`.*
![Sequential gate contract](docs/screenshots/07-gate-contract.png)
*PIL rendering of the real benchmark output in `docs/gate-contract.json`.*

## Why this exists

400M+ people speak Arabic; customers write in Egyptian, Gulf, Levantine and
Maghrebi dialect, while most benchmarks test MSA and most dashboards show a
pooled score. A model swap that looks fine on average can quietly break
Moroccan or Syrian users. Evaluation is also expensive — human rating and
API calls — so teams sample uniformly and learn the least about the dialect
most at risk. LahjaFair fixes both: per-dialect scoring with confidence
intervals, a budget allocator that oversamples the decision-critical strata
under fairness floors, a sequential gate that stops early at controlled
error, and a leakage audit that catches parallel-item contamination before
it inflates your numbers.

## The system (not a script)

Dataset registry + ingest (JSONL, Hugging Face) · leakage/bias audit ·
model adapters (built-in baselines, recorded predictions from any LLM,
OpenAI-compatible HTTP endpoint) · per-dialect/domain scoring with Wilson
CIs, McNemar paired tests, paired-cluster bootstrap gap CIs · **DHABT** allocation and
sequential regression gate · background worker queue · SQLite store with
audit log and dataset fingerprints · Arabic RTL operations console ·
Python SDK · CLI · Docker Compose self-hosting · token auth · `/health`
and `/metrics`. Core is stdlib-only Python ≥3.10.

## Quickstart

```bash
pip install .
lahjafair fetch dialectal-mmlu            # DialectalArabicMMLU, CC BY 4.0
lahjafair audit dialectal-mmlu            # leakage / bias audit
lahjafair allocate dialectal-mmlu --budget 1400
lahjafair evaluate dialectal-mmlu --adapter longest --report-ar
lahjafair serve                           # Arabic console at 127.0.0.1:8765
```

Evaluate your own model by importing its predictions
(`--adapter recorded --predictions preds.json`, keys
`domain|qid|dialect` — qid alone repeats across domains; ambiguous legacy
keys and missing predictions are refused, see 0.3.0 above) or via
an OpenAI-compatible endpoint adapter. API keys are read from the
environment by the caller and never stored.

## DHABT in one paragraph (defense explanation)

DHABT (Dialect-Honest Allocation under Budgeted Testing) minimises a
weighted sum of per-dialect estimation variances — with raised weights on
the pilot-worst dialect and on MSA, the two endpoints of the gap — subject
to a fairness floor per dialect, domain-coverage floors, finite-population
caps and per-dialect rating costs. Pilot variances are shrunk toward the
pooled value so a noisy pilot cannot hijack the budget; the weighted-Neyman
closed form is repaired to satisfy floors/caps by water-filling. A
sequential layer then evaluates in batches under an alpha-spending
boundary, so a clear regression (or clear safety) stops spending early.
Full formulation, complexity, ablations and failure cases:
[`docs/algorithms.md`](docs/algorithms.md).

## Algorithm provenance

| Component | Source | What changed / evidence |
|---|---|---|
| Neyman allocation | Ready-made (survey sampling) | Adapted: decision-weighted objective (worst dialect + gap endpoints), fairness/domain floors, costs, pilot shrinkage. Gap RMSE 0.0429 → 0.0410 at 1,400 |
| Empirical-Bayes shrinkage | Ready-made | Adapted gap-aware form: less shrinkage far below the pooled mean. Gap bias −0.0065 → −0.0050; plain shrinkage still wins RMSE (printed) |
| Alpha-spending sequential test | Ready-made (clinical trials) | Adapted boundary + futility stop + DHABT batch allocation for dialect regression gates |
| **DHABT** | **From scratch by Sharif** | Joint formulation above; ablations in `docs/benchmarks.md` |
| Wilson CI, McNemar, bootstrap | Ready-made, as-is | — |

## Limits, honestly

- No pilot with a paying team yet; allocation gains are comparative
  simulation on calibrated profiles, not field impact.
- The simulator models domain/item difficulty; item-level correctness of
  the 19 published models is not public.
- Built-in answerers are weak baselines (near chance) — they exist to
  smoke-test pipelines, not to rank models. Real models plug in via
  recorded predictions or HTTP.
- Five dialects + MSA in the bundled benchmark; the platform itself is
  variety-agnostic, but dialect claims need dialect data.

## Docs

[Algorithms](docs/algorithms.md) · [Benchmarks](docs/benchmarks.md) ·
[Architecture](docs/architecture.md) · [Prior art & market](docs/prior-art-and-market.md) ·
[Operations & safety](docs/operations-and-safety.md) · [CLI](docs/cli-reference.md) ·
[FAQ](docs/faq.md) · [Scorecard & harsh judge](docs/scorecard-and-harsh-judge.md)

## License & disclosure

MIT. Dataset: DialectalArabicMMLU (MBZUAI), CC BY 4.0, fetched at runtime,
not redistributed here. Built with AI assistance; algorithm design,
measurements and claims are the author's responsibility. Cite via
`CITATION.cff`.
