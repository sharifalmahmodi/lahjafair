"""Reproduce docs/evaluation.json.

Real part: audit + lexical overlap + weak baselines on DialectalArabicMMLU
items (JSONL path argument; fetch with scripts/fetch_data.py).
Simulated part: allocation + sequential benchmarks calibrated on the 19
published model profiles (see simulator.py disclosure)."""
import argparse, collections, json, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from lahjafair.ingest import load_jsonl, audit_items
from lahjafair.text import lexical_overlap
from lahjafair.models import LongestChoice, FirstChoice, KeywordOverlap
from lahjafair.scoring import score_predictions
from lahjafair.simulator import allocation_benchmark, sequential_benchmark
from lahjafair.domain import PUBLISHED_AVERAGE

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("items_jsonl")
    ap.add_argument("--reps", type=int, default=200)
    ap.add_argument("--out", default="docs/evaluation.json")
    args = ap.parse_args()
    items = load_jsonl(args.items_jsonl)
    domains = sorted(set(it.domain for it in items))
    by_d = collections.defaultdict(list)
    for it in items: by_d[it.dialect].append(it)
    baselines = {}
    for adapter in (LongestChoice(), FirstChoice(), KeywordOverlap(False), KeywordOverlap(True)):
        r = score_predictions(items, adapter.predict(items))
        baselines[adapter.name] = {"overall": r["overall_accuracy"],
            "by_dialect": {d: v["accuracy"] for d, v in r["by_dialect"].items()}}
    result = {
        "dataset": {"name": "MBZUAI/Dialectal-Arabic-MMLU", "license": "CC BY 4.0",
                    "n_items": len(items), "domains": len(domains),
                    "published_average_accuracy_pct": PUBLISHED_AVERAGE},
        "audit": audit_items(items),
        "lexical_overlap_vs_msa": lexical_overlap(by_d),
        "weak_baselines_real_items": baselines,
        "allocation_benchmark": allocation_benchmark(domains, reps=args.reps),
        "allocation_ablations_1400": {
            "no_dialect_floor": allocation_benchmark(domains, budgets=(1400,), reps=args.reps,
                                                     alloc_kwargs={"dialect_floor": 0.0})["1400"]["dhabt"],
            "no_pilot_shrinkage": allocation_benchmark(domains, budgets=(1400,), reps=args.reps,
                                                       alloc_kwargs={"shrink": False})["1400"]["dhabt"],
            "equal_weights": allocation_benchmark(domains, budgets=(1400,), reps=args.reps,
                                                  alloc_kwargs={"worst_weight":1.0,"msa_weight":1.0,"gap_weight":0.0})["1400"]["dhabt"],
        },
        "robustness": {
            "domain_sd_0.3": allocation_benchmark(domains, budgets=(1400,), reps=args.reps, domain_sd=0.3)["1400"],
            "domain_sd_1.0": allocation_benchmark(domains, budgets=(1400,), reps=args.reps, domain_sd=1.0)["1400"],
            "mag_cost_2x": allocation_benchmark(domains, budgets=(1400,), reps=args.reps, costs={"MAG":2.0})["1400"],
        },
        "sequential_gate": sequential_benchmark(domains, reps=760),
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps({"n": len(items), "out": args.out}))
if __name__ == "__main__": main()
