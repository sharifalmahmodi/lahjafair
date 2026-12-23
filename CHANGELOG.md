# Changelog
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
