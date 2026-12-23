"""Scoring: per-dialect/domain accuracy, Wilson CIs, gaps, paired tests."""
import math, collections, random
from .domain import ARABIC_VARIETIES, DIALECT_ONLY

def wilson(k, n, z=1.959964):
    if n == 0: return (0.0, 0.0, 1.0)
    p = k/n; d = 1 + z*z/n
    c = (p + z*z/(2*n))/d
    h = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))/d
    return (p, max(0.0, c-h), min(1.0, c+h))

def score_predictions(items, preds):
    """items: list[Item]; preds: list[int] aligned. Returns report dict."""
    if len(items) != len(preds): raise ValueError("items/preds length mismatch")
    by_d, by_dom, by_cell = collections.defaultdict(lambda:[0,0]), collections.defaultdict(lambda:[0,0]), collections.defaultdict(lambda:[0,0])
    for it, p in zip(items, preds):
        ok = 1 if p == it.answer else 0
        for key, table in ((it.dialect, by_d), (it.domain, by_dom), ((it.dialect, it.domain), by_cell)):
            table[key][0] += ok; table[key][1] += 1
    def pack(table):
        out = {}
        for k, (c, n) in sorted(table.items(), key=lambda kv: str(kv[0])):
            p, lo, hi = wilson(c, n)
            out[str(k)] = {"correct": c, "n": n, "accuracy": round(p,4),
                           "ci95": [round(lo,4), round(hi,4)]}
        return out
    dialects = pack(by_d)
    present = [d for d in ARABIC_VARIETIES if d in dialects]
    worst = min(present, key=lambda d: dialects[d]["accuracy"]) if present else None
    report = {"n": len(items), "by_dialect": dialects, "by_domain": pack(by_dom),
              "by_cell": pack(by_cell)}
    if worst and "MSA" in dialects:
        report["worst_dialect"] = worst
        report["msa_gap_points"] = round(100*(dialects["MSA"]["accuracy"]-dialects[worst]["accuracy"]), 2)
        dialect_accs = [dialects[d]["accuracy"] for d in DIALECT_ONLY if d in dialects]
        report["dialect_mean"] = round(sum(dialect_accs)/len(dialect_accs),4) if dialect_accs else None
        report["fairness_minmax_ratio"] = round(min(dialect_accs)/max(dialect_accs),4) if dialect_accs else None
    total_c = sum(v[0] for v in by_d.values()); total_n = sum(v[1] for v in by_d.values())
    report["overall_accuracy"] = round(total_c/total_n,4) if total_n else 0.0
    return report

def mcnemar(items, preds_a, preds_b):
    """Paired comparison of two models on the same items (exact-ish z)."""
    b = c = 0
    for it, pa, pb in zip(items, preds_a, preds_b):
        oka, okb = pa == it.answer, pb == it.answer
        if oka and not okb: b += 1
        if okb and not oka: c += 1
    if b + c == 0: return {"a_only":0,"b_only":0,"z":0.0,"p_approx":1.0}
    z = (abs(b-c)-1)/math.sqrt(b+c)
    p = math.erfc(abs(z)/math.sqrt(2))
    return {"a_only": b, "b_only": c, "z": round(z,3), "p_approx": round(p,6)}

def bootstrap_gap_ci(items, preds, reps=1000, seed=7, paired=True):
    """Bootstrap CI for MSA-minus-worst-dialect gap (points).

    Items in dialect benchmarks are usually parallel: the same
    (domain, qid) appears in MSA and every dialect, so correctness is
    correlated through item difficulty. Resampling dialects independently
    destroys that correlation and inflates the gap variance. With
    ``paired=True`` (default) each replicate resamples item keys once and
    takes that item in every dialect (cluster bootstrap); it falls back to
    independent resampling when keys do not align across dialects, and
    reports which mode was used in ``method``.
    """
    rng = random.Random(seed)
    by_d = collections.defaultdict(dict)
    for it, p in zip(items, preds):
        by_d[it.dialect][(it.domain, it.qid)] = 1 if p == it.answer else 0
    if "MSA" not in by_d: raise ValueError("MSA items required")
    dialects = [d for d in DIALECT_ONLY if d in by_d]
    if not dialects: raise ValueError("at least one dialect required")
    keys = None
    if paired:
        common = set(by_d["MSA"])
        for d in dialects: common &= set(by_d[d])
        # Paired resampling is only honest when (nearly) every item aligns.
        if common and len(common) >= 0.9 * max(len(by_d[d]) for d in ["MSA"]+dialects):
            keys = sorted(common, key=str)
    gaps = []
    if keys:
        cols = {d: [by_d[d][k] for k in keys] for d in ["MSA"]+dialects}
        n = len(keys)
        for _ in range(reps):
            idx = [rng.randrange(n) for _ in range(n)]
            means = {d: sum(map(col.__getitem__, idx))/n for d, col in cols.items()}
            gaps.append(100*(means["MSA"]-min(means[d] for d in dialects)))
        method = "paired-cluster"
    else:
        cols = {d: list(by_d[d].values()) for d in ["MSA"]+dialects}
        for _ in range(reps):
            means = {d: sum(col[rng.randrange(len(col))] for _ in col)/len(col)
                     for d, col in cols.items()}
            gaps.append(100*(means["MSA"]-min(means[d] for d in dialects)))
        method = "independent"
    gaps.sort()
    return {"gap_points_median": round(gaps[len(gaps)//2],2),
            "ci95": [round(gaps[int(.025*reps)],2), round(gaps[int(.975*reps)-1],2)],
            "method": method, "n_clusters": len(keys) if keys else None}
