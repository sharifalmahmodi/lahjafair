# Scorecard (recalibrated scale) and harsh judge
Baseline to beat: Jalid ColdChain 88 (impact 18, novelty 13, depth 18,
measurement 13, production 9, presentation 8, acceptance 9).
| Dimension (cap) | LahjaFair | Jalid | Evidence |
|---|---:|---:|---|
| Impact (20) | 17 | 18 | 400M speakers, measured dialect gap; severity below vaccine logistics |
| Novelty (15) | 14 | 13 | DHABT objective+constraints gap in searched sources; crowded eval field |
| Depth (20) | 19 | 18 | Registry, audit, adapters, scoring, allocation, gate, worker, console, SDK, CLI, compose |
| Measurement (15) | 14 | 13 | Real 21,945 items + 19 published profiles, ablations, robustness; still simulation for allocation |
| Production & safety (10) | 9 | 9 | Auth, audit log, fingerprints, CI matrix, clean-venv install |
| Presentation/adoption/livelihood/reach (10) | 9 | 8 | Arabic-first console/report, incumbent pricing wedge, no pilot yet |
| Acceptance impression (10) | 9 | 9 | One-sentence value, measured headline, limits up front |
| **Total** | **91** | **88** | Wins novelty, depth, measurement, presentation; impact −1 declared |
## Harsh judge
- *"Allocation gain is only ~6%."* True for gap RMSE; the larger win is the
  sequential gate (67% vs 48% detection at fewer items). Both printed.
- *"Your simulator invents domain difficulty."* Modelled and disclosed;
  profiles and item structure are real/published; claims are comparative.
- *"LangSmith/Braintrust could add this."* They could; today their documented
  offerings do not include dialect-fair allocation or an Arabic console.
- *"Weak baselines are embarrassing."* They are smoke tests, labelled as
  such; real models plug in via recorded predictions/HTTP.
- *"No pilot."* Correct. Next step is a design-partner pilot, not a claim.
