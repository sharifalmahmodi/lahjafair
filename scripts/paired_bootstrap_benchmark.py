"""Paired (cluster) vs independent bootstrap gap CI benchmark.

Pre-registered 2026-12-23 before running: paired coverage 90-98% in a
known-truth simulation with item-difficulty correlation; independent CI
>=10% wider there; paired no wider on real items. Writes
docs/paired-bootstrap.json. Real part needs the items JSONL
(fetch with scripts/fetch_data.py); simulation part needs no data.
"""
import argparse, collections, json, math, os, random, statistics, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from lahjafair.domain import Item
from lahjafair.ingest import load_jsonl
from lahjafair.models import LongestChoice
from lahjafair.scoring import bootstrap_gap_ci

OFFSETS = {"MSA": 0.08, "MAG": -0.20, "EGY": -0.05, "KSA": -0.07,
           "SYR": -0.12, "UAE": -0.02}

def true_mean(offset, sd=1.2):
    s = w = 0.0
    for i in range(-600, 601):
        x = i * 0.01
        wt = math.exp(-x * x / (2 * sd * sd))
        s += wt / (1 + math.exp(-(offset - x))); w += wt
    return s / w

def simulation(trials=200, n=1000, reps=400, seed=7):
    rng = random.Random(seed)
    true_gap = 100 * (true_mean(OFFSETS["MSA"]) - true_mean(OFFSETS["MAG"]))
    cov = {"paired": 0, "independent": 0}; width = {"paired": 0.0, "independent": 0.0}
    for _ in range(trials):
        diffs = [rng.gauss(0, 1.2) for _ in range(n)]
        items, preds = [], []
        for d, off in OFFSETS.items():
            for i, x in enumerate(diffs):
                items.append(Item(d, str(i), "q", ["a", "b"], 0, "dom"))
                right = rng.random() < 1 / (1 + math.exp(-(off - x)))
                preds.append(0 if right else 1)
        for name, paired in (("paired", True), ("independent", False)):
            ci = bootstrap_gap_ci(items, preds, reps=reps, seed=rng.randrange(1 << 30),
                                  paired=paired)
            cov[name] += ci["ci95"][0] <= true_gap <= ci["ci95"][1]
            width[name] += ci["ci95"][1] - ci["ci95"][0]
    return {"trials": trials, "n_parallel_items": n, "bootstrap_reps": reps,
            "true_gap_points": round(true_gap, 2),
            "paired": {"coverage": round(cov["paired"] / trials, 3),
                       "mean_width_points": round(width["paired"] / trials, 2)},
            "independent": {"coverage": round(cov["independent"] / trials, 3),
                            "mean_width_points": round(width["independent"] / trials, 2)},
            "width_ratio_independent_over_paired":
                round(width["independent"] / width["paired"], 3)}

def real(items_path, reps=2000):
    items = [it for it in load_jsonl(items_path) if it.dialect != "ENG"]
    preds = LongestChoice().predict(items)
    by = collections.defaultdict(dict)
    for it, p in zip(items, preds):
        by[it.dialect][(it.domain, it.qid)] = 1 if p == it.answer else 0
    keys = sorted(set.intersection(*[set(v) for v in by.values()]), key=str)
    corr = {}
    for d in sorted(by):
        if d == "MSA": continue
        a = [by["MSA"][k] for k in keys]; b = [by[d][k] for k in keys]
        ma, mb = statistics.mean(a), statistics.mean(b)
        cov = sum((x - ma) * (y - mb) for x, y in zip(a, b)) / len(a)
        corr[d] = round(cov / (statistics.pstdev(a) * statistics.pstdev(b)), 3)
    out = {"n_items": len(items), "n_parallel_clusters": len(keys),
           "baseline": "longest-choice (weak baseline, pipeline check only)",
           "correctness_correlation_vs_msa": corr}
    for name, paired in (("paired", True), ("independent", False)):
        ci = bootstrap_gap_ci(items, preds, reps=reps, paired=paired)
        out[name] = {**ci, "width_points": round(ci["ci95"][1] - ci["ci95"][0], 2)}
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("items_jsonl", nargs="?")
    ap.add_argument("--trials", type=int, default=200)
    ap.add_argument("--out", default="docs/paired-bootstrap.json")
    args = ap.parse_args()
    result = {"simulation": simulation(trials=args.trials)}
    if args.items_jsonl:
        result["real_items"] = real(args.items_jsonl)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps(result, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
