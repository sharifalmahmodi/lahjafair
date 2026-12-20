# Contributing
1. `pip install -e .` and `python -m pytest tests -q` must pass.
2. New allocation/gate changes need a benchmark row in `docs/benchmarks.md`
   on identical draws, including where the change loses.
3. Never add a dialect claim without per-dialect numbers and CIs.
4. Keep the core stdlib-only; optional integrations live in adapters.
