# Benchmarks

Reproduce: `python scripts/fetch_data.py items.jsonl && python scripts/benchmark.py items.jsonl`
(~5 min; writes `docs/evaluation.json`). Real-item measurements and
calibrated-simulation comparisons are labelled separately throughout.

## Real items (DialectalArabicMMLU, 21,945 items, CC BY 4.0)
- Published 19-model averages: ENG 62.8, MSA 51.9, UAE 49.8, EGY 48.9,
  KSA 48.2, SYR 46.6, MAG 45.0 (arXiv:2510.27543, Table 5) — their numbers.
- Audit: 3,135 parallel groups (same item in all 7 varieties), 74 exact
  duplicates, answer positions 5082/5474/5796/5593, longest-choice accuracy
  27.6% vs 25% chance.
- Lexical overlap with MSA (shared vocabulary): KSA 82.9%, UAE 74.5%,
  EGY 73.5%, SYR 65.2%, MAG 52.4%.
- Weak baselines (smoke tests, near chance): longest 27.6%, keyword plain
  24.7%, keyword adapted 24.7%, first-choice 23.2%.

## Allocation (simulation calibrated on 19 published profiles, identical draws)
| Budget | Method | Worst RMSE | Gap RMSE | Pooled RMSE |
|---:|---|---:|---:|---:|
| 700 | uniform / Neyman / **DHABT** | .0451/.0428/**.0427** | .0629/.0622/**.0592** | .0181/.0183/.0182 |
| 1400 | uniform / Neyman / **DHABT** | .0311/.0310/**.0306** | .0437/.0429/**.0410** | .0129/**.0127**/.0130 |
| 2800 | uniform / Neyman / **DHABT** | .0222/.0223/**.0217** | .0310/.0309/**.0288** | **.0091**/.0091/.0093 |

Ablations at 1,400 (gap RMSE): full DHABT .0410; no dialect floor .0403
(better RMSE, worse fairness guarantee — floor kept deliberately); no pilot
shrinkage .0416; equal weights .0442. Robustness: DHABT gap RMSE beats
uniform at domain-effect sd 0.3 (.0416 vs .0449), sd 1.0 (.0391 vs .0424),
and with Moroccan rating cost 2× (.0429 vs .0450).

## Sequential regression gate (6-point Moroccan drop scenario)
| Method | Detection | Mean items | False alarm (no drop) | Mean items (no drop) |
|---|---:|---:|---:|---:|
| Fixed uniform 2,800 | 48.1% | 2,800 | 0.5% | 2,800 |
| Naive peeking | 62.8% | 1,896 | 4.2% | 2,717 |
| **DHABT sequential** | **67.3%** | 2,005 | 4.1% | **1,830** |

Fixed-budget false alarm is lower because it is over-conservative for this
effect size; DHABT controls false alarm within the stated α=5% while
detecting more and spending less. Naive peeking detects less than DHABT at
similar spend because its batches are uniform.

## Load (measured locally, `docs/load.json`)
Ingest 21,945 items 0.51s; allocate 1,400 mean 0.26s via API; evaluate
21,945 items (longest baseline) 0.28s.

## Allocation feasibility (0.4.0, real strata)
On the real 192 Arabic dialect x domain strata (population 18,810):
legacy budget 20,691 returned sum 19,002 with 192 phantom items over
population caps; budget 50,000 returned the same 19,002. Aggregate-impossible
dialect floors and invalid inputs were silently violated/accepted or
raw-crashed; all are now refused by name (a dialect smaller than its
floor saturates at its whole population, documented); feasible allocations are
byte-identical to legacy on 38/38 swept cases (budgets 384..18,810, all
methods, cost variants), so the allocation-quality table above stands
unchanged. Reproduce: `python scripts/allocation_feasibility_benchmark.py
items.jsonl` (writes `docs/allocation-feasibility.json`).

## What is NOT claimed
No field pilot, no paying customer, no accuracy claim for any real LLM.
Simulation domain/item effects are modelled; comparative conclusions only.

## Sequential gate contract (0.5.0)

Legacy (0.4.0, measured live before the fix): alpha=0.01 gate DROP at
z=2.20 on the final look (its own boundary 2.576); alpha=0.10 half-budget
boundary 3.063, identical to alpha=0.01; alpha=0.001 final boundary
2.576; terminal DROP flipped to NO_DROP on an extra look; drop_se=0 at
max_items returned CONTINUE; 14/14 invalid inputs silently decided or
unnamed-crashed. Fixed: exact alpha quantile at every look
(alpha=0.01 final NO_DROP at z=2.20, alpha=0.10 half-budget 1.956,
alpha=0.001 final 3.291), latched terminal decisions, 14/14 refused by
name (`GateContractError`). Default alpha=0.05 equivalence: 224 swept
cases, 3 mismatches, all legacy DROP on zero items spent (now CONTINUE).
Reproduce: `python scripts/gate_contract_benchmark.py`
(`docs/gate-contract.json`).
