# Architecture
Layers (each independently testable, stdlib-only core):
`domain` (dialects, items, published profiles) → `text` (Arabic folding,
lexical overlap) → `ingest` (JSONL/HF fetch, leakage audit) → `models`
(adapters) → `scoring` (Wilson/McNemar/bootstrap) → `dhabt` (allocation,
shrinkage, sequential gate) → `simulator` (calibrated benchmarks) →
`store` (SQLite, audit log, fingerprints, job queue) → `worker` →
`server` (API + Arabic RTL console, token auth, metrics) → `client` SDK →
`cli`. Deployment: single container or Compose (api + worker, shared
volume). Migration: SQLite schema is additive; dataset fingerprints detect
silent item changes between runs. Rollback: pin the image tag; runs are
append-only.
