"""Calibrated simulator for allocation + sequential-gate benchmarks.

Population structure is real (dialect x domain strata of
DialectalArabicMMLU: 7 varieties x 32 domains, 3,135 items each).
Model profiles are the 19 published per-dialect accuracies. Domain and
item difficulty effects are modelled (logit-normal, disclosed) because
item-level correctness of those models is not published; every claim made
from this simulator is comparative across allocation methods on identical
draws, never an absolute field claim.
"""
import math, random, collections
from .domain import PUBLISHED_PROFILES, ARABIC_VARIETIES, DIALECT_ONLY
from .dhabt import allocate, stratified_estimate, shrink_estimates, SequentialGate

def _logit(p): return math.log(p/(1-p))
def _sig(x): return 1/(1+math.exp(-x))

def build_strata(domains, domain_sd=0.65, seed=7, items_per_dialect=3135):
    rng = random.Random(seed)
    offsets = [rng.gauss(0, domain_sd) for _ in domains]
    mean = sum(offsets)/len(offsets); offsets = [o-mean for o in offsets]
    return offsets

def profile_strata(profile, domains, offsets, items_per_dialect=3135):
    strata = []
    per = items_per_dialect/len(domains)
    for d in ARABIC_VARIETIES:
        base = _logit(profile[d]/100)
        for dom, off in zip(domains, offsets):
            strata.append({"dialect": d, "domain": dom, "n_pop": per,
                           "true_p": _sig(base+off)})
    return strata

def _pilot(strata, pilot_per_stratum, rng):
    out = []
    for s in strata:
        k = sum(1 for _ in range(pilot_per_stratum) if rng.random() < s["true_p"])
        out.append({**s, "pilot_p": k/pilot_per_stratum, "pilot_n": pilot_per_stratum})
    return out

def allocation_benchmark(domains, budgets=(700,1400,2800), reps=300, seed=11,
                         domain_sd=0.65, pilot_per_stratum=8, costs=None, alloc_kwargs=None):
    offsets = build_strata(domains, domain_sd=domain_sd)
    methods = ["uniform", "neyman", "dhabt"]
    results = {b: {m: collections.defaultdict(float) for m in methods} for b in budgets}
    counts = {b: 0 for b in budgets}
    for name, profile in PUBLISHED_PROFILES.items():
        strata = profile_strata(profile, domains, offsets)
        true_d = {}
        for d in ARABIC_VARIETIES:
            rows = [s for s in strata if s["dialect"] == d]
            true_d[d] = sum(s["true_p"]*s["n_pop"] for s in rows)/sum(s["n_pop"] for s in rows)
        worst = min(DIALECT_ONLY, key=lambda d: true_d[d])
        for rep in range(reps):
            rng = random.Random(hash((seed, name, rep)) & 0xffffffff)
            pilot = _pilot(strata, pilot_per_stratum, rng)
            for b in budgets:
                for m in methods:
                    alloc = allocate(pilot, b, method=m, costs=costs, **(alloc_kwargs or {})) if m == "dhabt" else allocate(pilot, b, method=m, costs=costs)
                    correct = []
                    for s, a in zip(strata, alloc):
                        correct.append(sum(1 for _ in range(a) if rng.random() < s["true_p"]))
                    est = stratified_estimate(strata, alloc, correct)
                    r = results[b][m]
                    r["sq_worst"] += (est[worst]["accuracy"]-true_d[worst])**2
                    r["sq_gap"] += ((est["MSA"]["accuracy"]-est[worst]["accuracy"]) -
                                    (true_d["MSA"]-true_d[worst]))**2
                    pooled_est = sum(est[d]["accuracy"] for d in ARABIC_VARIETIES)/len(ARABIC_VARIETIES)
                    pooled_true = sum(true_d.values())/len(true_d)
                    r["sq_pooled"] += (pooled_est-pooled_true)**2
                    r["sq_max"] += max((est[d]["accuracy"]-true_d[d])**2 for d in ARABIC_VARIETIES)
                    # shrinkage variants on the same draw (dhabt alloc only)
                    if m == "dhabt":
                        for label, kw in (("shrink_plain", {"gap_aware": False}),
                                          ("shrink_gapaware", {"gap_aware": True})):
                            sh = shrink_estimates(est, **kw)
                            r[f"sq_worst_{label}"] += (sh[worst]["accuracy"]-true_d[worst])**2
                            r[f"sq_gap_{label}"] += ((sh["MSA"]["accuracy"]-sh[worst]["accuracy"]) -
                                                     (true_d["MSA"]-true_d[worst]))**2
                            r[f"bias_gap_{label}"] += ((sh["MSA"]["accuracy"]-sh[worst]["accuracy"]) -
                                                       (true_d["MSA"]-true_d[worst]))
                counts[b] += 1
    out = {}
    for b in budgets:
        out[str(b)] = {}
        for m in methods:
            r, n = results[b][m], counts[b]
            entry = {}
            for k, v in r.items():
                if k.startswith("sq_"): entry[k.replace("sq_","rmse_")] = round(math.sqrt(v/n),4)
                elif k.startswith("bias_"): entry[k] = round(v/n,4)
            out[str(b)][m] = entry
    return out

def sequential_benchmark(domains, max_items=2800, batch=350, reps=600, seed=13,
                         drop_dialect="MAG", drop_points=0.06, domain_sd=0.65):
    """Regression gate: baseline profile vs same profile with a dialect drop.
    Compares fixed-budget uniform, naive peeking, and DHABT sequential."""
    offsets = build_strata(domains, domain_sd=domain_sd)
    scenarios = {"no_drop": 0.0, "dialect_drop": drop_points}
    out = {}
    for scen, drop in scenarios.items():
        stats = {m: {"items":0.0,"alarm":0} for m in ("fixed_uniform","naive_peek","dhabt_sequential")}
        total = 0
        for name, profile in list(PUBLISHED_PROFILES.items()):
            base_strata = profile_strata(profile, domains, offsets)
            new_profile = dict(profile)
            new_profile[drop_dialect] = max(5.0, profile[drop_dialect]-100*drop)
            new_strata = profile_strata(new_profile, domains, offsets)
            for rep in range(reps//len(PUBLISHED_PROFILES)+1):
                rng = random.Random(hash((seed, scen, name, rep)) & 0xffffffff)
                total += 1
                for method in stats:
                    gate = SequentialGate(max_items=max_items)
                    # paired items: same strata draws for base/new (correlation via shared uniforms)
                    used = 0; decision = "CONTINUE"
                    # cumulative correct counts per dialect for new model; baseline known from full run
                    cum_k = collections.defaultdict(int); cum_n = collections.defaultdict(int)
                    pilot = _pilot(base_strata, 8, rng)
                    while used < max_items and decision == "CONTINUE":
                        step = min(batch, max_items-used)
                        if method == "dhabt_sequential":
                            alloc = allocate(pilot, step, method="dhabt", min_per_stratum=1)
                        else:
                            alloc = allocate(pilot, step, method="uniform", min_per_stratum=1)
                        for s_new, s_base, a in zip(new_strata, base_strata, alloc):
                            if a == 0: continue
                            k = sum(1 for _ in range(a) if rng.random() < s_new["true_p"])
                            cum_k[s_new["dialect"]] += k; cum_n[s_new["dialect"]] += a
                        used += step
                        d = drop_dialect
                        if cum_n[d] == 0: continue
                        p_new = cum_k[d]/cum_n[d]
                        p_base = profile[d]/100
                        drop_est = p_base - p_new
                        se = math.sqrt(max(p_new*(1-p_new),1e-6)/cum_n[d])
                        if method == "fixed_uniform":
                            if used >= max_items:
                                decision = "DROP" if (drop_est/se > 1.959964 and drop_est > 0.02) else "NO_DROP"
                        elif method == "naive_peek":
                            if drop_est/se > 1.959964 and drop_est > 0.02: decision = "DROP"
                            elif used >= max_items: decision = "NO_DROP"
                        else:
                            decision = gate.decide(drop_est, se, used)
                    stats[method]["items"] += used
                    if decision == "DROP": stats[method]["alarm"] += 1
        out[scen] = {m: {"mean_items": round(v["items"]/total),
                         "alarm_rate": round(v["alarm"]/total,4)} for m, v in stats.items()}
        out[scen]["runs"] = total
    return out
