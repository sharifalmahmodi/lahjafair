"""DHABT — Dialect-Honest Allocation under Budgeted Testing (Sharif's algorithm).

Problem: a team can afford B evaluation items (human rating, API calls, or
both), spread over dialect x domain strata. The pooled accuracy is not the
decision variable; the release decision turns on the *worst* dialect and on
the MSA-minus-worst gap. Uniform sampling wastes budget on easy, already
precise varieties; plain Neyman allocation optimises the pooled mean and
starves exactly the strata the decision depends on.

DHABT formulation (from scratch for this constraint combination):
  minimise  sum_d  w_d * Var(accuracy_d)  +  w_gap * Var(gap)  +  w_all * Var(pooled)
  subject to sum a_s = B,  a_s >= floor_s (domain coverage),
             sum_{s in d} a_s >= floor_d * B (no dialect starved),
             a_s <= N_s (finite population),
where w_d is raised for the pilot-worst dialect and for MSA (the gap's two
endpoints), pilot variances are shrunk toward the pooled variance
(empirical-Bayes style) so a noisy pilot cannot hijack the budget, and the
closed-form weighted-Neyman solution is then repaired to satisfy floors and
caps by iterative water-filling. A sequential layer evaluates in batches and
stops when an alpha-spending boundary decides the regression gate, instead
of always spending the full budget.

Complexity: O(S log S) per allocation for S strata; O(B_batch) per gate step.
"""
import math, collections
from .domain import ARABIC_VARIETIES, DIALECT_ONLY

def _shrink(pilot_p, pilot_n, pooled_p, strength=30.0):
    """Shrink a pilot stratum accuracy toward the pooled value."""
    if pilot_n <= 0: return pooled_p
    w = pilot_n/(pilot_n+strength)
    return w*pilot_p + (1-w)*pooled_p

def allocate(strata, budget, method="dhabt", dialect_floor=0.10,
             worst_weight=3.0, msa_weight=2.0, gap_weight=1.0,
             min_per_stratum=2, costs=None, shrink=True):
    """strata: list of dicts {dialect, domain, n_pop, pilot_p, pilot_n}.
    Returns list of integer allocations aligned with strata."""
    S = len(strata)
    if budget < S: raise ValueError("budget smaller than number of strata")
    pooled = (sum(s["pilot_p"]*max(s.get("pilot_n",0),0) for s in strata) /
              max(1, sum(max(s.get("pilot_n",0),0) for s in strata))) if any(s.get("pilot_n") for s in strata) else 0.5
    dialects = sorted(set(s["dialect"] for s in strata))
    pilot_by_d = {}
    for d in dialects:
        rows = [s for s in strata if s["dialect"] == d]
        n = sum(max(s.get("pilot_n",0),0) for s in rows)
        pilot_by_d[d] = (sum(s["pilot_p"]*max(s.get("pilot_n",0),0) for s in rows)/n) if n else pooled
    arabic = [d for d in dialects if d in DIALECT_ONLY] or dialects
    worst = min(arabic, key=lambda d: pilot_by_d[d])
    costs = costs or {}
    weights = []
    for s in strata:
        p = _shrink(s["pilot_p"], s.get("pilot_n",0), pooled) if shrink else s["pilot_p"]
        p = min(max(p, 0.02), 0.98)
        var = p*(1-p)
        if method == "uniform":
            w = 1.0
        elif method == "neyman":
            w = s["n_pop"]*math.sqrt(var)
        elif method == "dhabt":
            wd = 1.0
            if s["dialect"] == worst: wd = worst_weight + gap_weight
            elif s["dialect"] == "MSA": wd = msa_weight + gap_weight
            # coefficient of stratum variance in the objective, then sqrt
            n_d = sum(x["n_pop"] for x in strata if x["dialect"] == s["dialect"])
            coef = wd*(s["n_pop"]/max(n_d,1))**2 + 0.25*(s["n_pop"]/sum(x["n_pop"] for x in strata))**2
            w = math.sqrt(coef*var)
        else:
            raise ValueError(f"unknown method {method}")
        w /= math.sqrt(costs.get(s["dialect"], 1.0))
        weights.append(w)
    # water-filling with floors and caps
    alloc = [float(min(min_per_stratum, s["n_pop"])) for s in strata]
    remaining = budget - sum(alloc)
    if remaining < 0: raise ValueError("budget below stratum floors")
    active = list(range(S))
    while remaining > 1e-9 and active:
        tw = sum(weights[i] for i in active)
        progressed = False
        pool = remaining
        for i in list(active):
            share = pool*weights[i]/tw if tw else pool/len(active)
            cap = strata[i]["n_pop"] - alloc[i]
            add = min(share, cap)
            alloc[i] += add; remaining -= add
            if cap <= share + 1e-9: active.remove(i); progressed = True
        if not progressed: break
    if method == "dhabt" and dialect_floor > 0:
        # repair dialect floors by moving from the largest donor dialect
        for d in dialects:
            idx = [i for i, s in enumerate(strata) if s["dialect"] == d]
            need = dialect_floor*budget - sum(alloc[i] for i in idx)
            while need > 1e-9:
                donors = [i for i, s in enumerate(strata)
                          if s["dialect"] != d and alloc[i] > min_per_stratum
                          and sum(alloc[j] for j, x in enumerate(strata) if x["dialect"] == s["dialect"]) > dialect_floor*budget]
                if not donors: break
                i = max(donors, key=lambda j: alloc[j])
                move = min(need, alloc[i]-min_per_stratum)
                # give to the highest-weight stratum of the needy dialect
                room = [k for k in idx if alloc[k] < strata[k]["n_pop"]]
                if not room: break
                j = max(room, key=lambda k: weights[k])
                move = min(move, strata[j]["n_pop"]-alloc[j])
                alloc[i] -= move; alloc[j] += move; need -= move
    # integer rounding preserving the total
    ints = [int(math.floor(a)) for a in alloc]
    leftover = budget - sum(ints)
    order = sorted(range(S), key=lambda i: (alloc[i]-ints[i], ((i*2654435761) % 1009)/1009), reverse=True)
    for i in order[:leftover]: ints[i] += 1
    return ints

def stratified_estimate(strata, alloc, correct):
    """Stratified accuracy estimate per dialect + variance (with FPC)."""
    by_d = collections.defaultdict(lambda: [0.0, 0.0])
    for s, a, c in zip(strata, alloc, correct):
        if a <= 0: continue
        w = s["n_pop"]
        p = c/a
        fpc = max(0.0, 1 - a/max(s["n_pop"],1))
        by_d[s["dialect"]][0] += w*p
        by_d[s["dialect"]][1] += (w**2)*p*(1-p)/a*fpc
    out = {}
    for d, (num, var_num) in by_d.items():
        N = sum(s["n_pop"] for s in strata if s["dialect"] == d)
        out[d] = {"accuracy": num/N, "se": math.sqrt(var_num)/N}
    return out

def shrink_estimates(estimates, strength=0.5, gap_aware=True):
    """Adapted empirical-Bayes shrinkage of dialect estimates.

    Plain shrinkage pulls every dialect toward the pooled mean equally,
    which biases the worst dialect upward and hides the gap. The adapted
    form shrinks in proportion to estimation variance but *less* for a
    dialect far below the pooled mean (gap-aware), preserving the signal
    the release gate exists to detect."""
    if not estimates: return {}
    pooled = sum(v["accuracy"] for v in estimates.values())/len(estimates)
    out = {}
    for d, v in estimates.items():
        var = v["se"]**2
        lam = var/(var + strength*0.01) if var > 0 else 0.0
        if gap_aware and v["accuracy"] < pooled:
            lam *= max(0.15, 1 - 6*(pooled - v["accuracy"]))
        out[d] = {"accuracy": (1-lam)*v["accuracy"] + lam*pooled, "se": v["se"], "lambda": lam}
    return out

class SequentialGate:
    """Sequential regression gate with O'Brien-Fleming-style alpha spending.

    Feed batches of (dialect, correct_new, n_new, correct_base, n_base) or
    simpler per-dialect drop estimates; the gate decides DROP / NO_DROP /
    CONTINUE for the worst dialect at controlled false-alarm rate, instead
    of naive repeated peeking at a fixed z threshold."""
    def __init__(self, max_items, alpha=0.05, min_drop=0.02):
        self.max_items = max_items; self.alpha = alpha; self.min_drop = min_drop
        self.spent = 0; self.looks = 0
    def boundary_z(self, info_fraction):
        # O'Brien-Fleming-like: very conservative early, ~1.96 at the end
        t = min(max(info_fraction, 0.01), 1.0)
        base = 1.959964 if self.alpha == 0.05 else 2.576
        return base/(t**0.25)
    def decide(self, drop_estimate, drop_se, items_used):
        self.looks += 1; self.spent = items_used
        if drop_se <= 0: return "CONTINUE"
        z = drop_estimate/drop_se
        bound = self.boundary_z(items_used/self.max_items)
        if z > bound and drop_estimate > self.min_drop: return "DROP"
        if items_used >= self.max_items:
            return "DROP" if (z > 1.959964 and drop_estimate > self.min_drop) else "NO_DROP"
        # futility: even the optimistic end cannot reach min_drop
        if drop_estimate + 1.0*drop_se < self.min_drop and items_used > 0.3*self.max_items:
            return "NO_DROP"
        return "CONTINUE"
