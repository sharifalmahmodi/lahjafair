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
from statistics import NormalDist
from .domain import ARABIC_VARIETIES, DIALECT_ONLY

class AllocationInfeasibleError(ValueError):
    """The requested allocation cannot satisfy its stated constraints.

    Raised instead of silently returning an allocation that invents items
    beyond the population, misses the budget, or violates a dialect floor
    (the pre-0.4.0 behaviour), and for invalid allocation inputs.
    """

def _shrink(pilot_p, pilot_n, pooled_p, strength=30.0):
    """Shrink a pilot stratum accuracy toward the pooled value."""
    if pilot_n <= 0: return pooled_p
    w = pilot_n/(pilot_n+strength)
    return w*pilot_p + (1-w)*pooled_p

def allocate(strata, budget, method="dhabt", dialect_floor=0.10,
             worst_weight=3.0, msa_weight=2.0, gap_weight=1.0,
             min_per_stratum=2, costs=None, shrink=True):
    """strata: list of dicts {dialect, domain, n_pop, pilot_p, pilot_n}.
    Returns list of integer allocations aligned with strata.

    Feasibility contract (0.4.0): the returned allocation always satisfies
    sum == budget, min(min_per_stratum, n_pop) <= a_s <= n_pop, and (for
    method="dhabt") each dialect receives at least
    ceil(dialect_floor * budget) items, capped at that dialect's whole
    population when the dialect is smaller than its floor (saturation).
    A request that cannot satisfy those constraints — budget above the
    total population, or dialect floors summing above the budget — is refused
    with AllocationInfeasibleError naming the constraint, as are invalid
    inputs (negative n_pop, pilot_p outside [0, 1], non-positive costs,
    NaN/inf values). Pre-0.4.0 such requests silently returned
    allocations that invented items beyond the population or violated
    the floor.
    """
    def _is_int(x): return isinstance(x, int) and not isinstance(x, bool)
    def _finite(x): return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
    if not strata: raise AllocationInfeasibleError("no strata supplied")
    if not _is_int(budget) or budget < 0:
        raise AllocationInfeasibleError(f"budget {budget!r} is not a non-negative integer")
    if method not in ("dhabt", "uniform", "neyman"):
        raise ValueError(f"unknown method {method}")
    if not _finite(dialect_floor) or not 0 <= dialect_floor <= 1:
        raise AllocationInfeasibleError(f"dialect_floor {dialect_floor!r} is outside [0, 1]")
    if not _is_int(min_per_stratum) or min_per_stratum < 0:
        raise AllocationInfeasibleError(f"min_per_stratum {min_per_stratum!r} is not a non-negative integer")
    for name, w in (("worst_weight", worst_weight), ("msa_weight", msa_weight),
                    ("gap_weight", gap_weight)):
        if not _finite(w) or w < 0:
            raise AllocationInfeasibleError(f"{name} {w!r} is not a finite non-negative number")
    for d, c in (costs or {}).items():
        if not _finite(c) or c <= 0:
            raise AllocationInfeasibleError(f"cost for {d!r} is {c!r}, not a finite positive number")
    for s in strata:
        if not _is_int(s["n_pop"]) or s["n_pop"] < 0:
            raise AllocationInfeasibleError(
                f"stratum {s.get('dialect')}/{s.get('domain')} has n_pop {s['n_pop']!r}, "
                "not a non-negative integer")
        if not _finite(s["pilot_p"]) or not 0 <= s["pilot_p"] <= 1:
            raise AllocationInfeasibleError(
                f"stratum {s.get('dialect')}/{s.get('domain')} has pilot_p {s['pilot_p']!r}, "
                "outside [0, 1]")
        pn = s.get("pilot_n", 0)
        if not _finite(pn) or pn < 0:
            raise AllocationInfeasibleError(
                f"stratum {s.get('dialect')}/{s.get('domain')} has pilot_n {pn!r}, "
                "not a finite non-negative number")
    S = len(strata)
    total_pop = sum(s["n_pop"] for s in strata)
    if budget > total_pop:
        raise AllocationInfeasibleError(
            f"budget {budget} exceeds the total population {total_pop} across "
            f"{S} strata; an allocation cannot invent {budget - total_pop} items "
            "that do not exist — lower the budget or add items")
    stratum_floors = [min(min_per_stratum, s["n_pop"]) for s in strata]
    if budget < sum(stratum_floors):
        raise AllocationInfeasibleError(
            f"budget {budget} is below the stratum floors "
            f"({sum(stratum_floors)} = {min_per_stratum} per stratum, capped by population)")
    if budget < S: raise AllocationInfeasibleError("budget smaller than number of strata")
    floor_items = {}
    if method == "dhabt" and dialect_floor > 0:
        need = math.ceil(dialect_floor * budget - 1e-9)
        for d in sorted(set(s["dialect"] for s in strata)):
            pop_d = sum(s["n_pop"] for s in strata if s["dialect"] == d)
            others_floor = sum(f for f, s in zip(stratum_floors, strata) if s["dialect"] != d)
            # A dialect smaller than its floor saturates: it is allocated
            # its whole population (the pre-0.4.0 behaviour, kept and now
            # documented) rather than refusing an otherwise sound request.
            floor_items[d] = min(need, pop_d, budget - others_floor)
        if need * len(floor_items) > budget:
            raise AllocationInfeasibleError(
                f"dialect floors sum to {need * len(floor_items)} items "
                f"({dialect_floor:.0%} x {len(floor_items)} dialects), above budget {budget}; "
                "lower dialect_floor")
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
    # integer rounding preserving the total and the population caps
    ints = [int(math.floor(a)) for a in alloc]
    leftover = budget - sum(ints)
    order = sorted(range(S), key=lambda i: (alloc[i]-ints[i], ((i*2654435761) % 1009)/1009), reverse=True)
    for i in order:
        if leftover <= 0: break
        if ints[i] < strata[i]["n_pop"]:
            ints[i] += 1; leftover -= 1
    if leftover != 0:
        raise AllocationInfeasibleError(
            f"internal: could not place {leftover} of budget {budget} within population caps")
    # rounding can drop a dialect below its floor even when the float
    # allocation met it; move single items from dialects above their floor
    for d, need in floor_items.items():
        while sum(ints[i] for i, s in enumerate(strata) if s["dialect"] == d) < need:
            by_d = collections.Counter()
            for i, s in enumerate(strata): by_d[s["dialect"]] += ints[i]
            donors = [i for i, s in enumerate(strata)
                      if s["dialect"] != d and ints[i] > stratum_floors[i]
                      and by_d[s["dialect"]] > floor_items.get(s["dialect"], 0)]
            room = [i for i, s in enumerate(strata)
                    if s["dialect"] == d and ints[i] < s["n_pop"]]
            if not donors or not room:
                raise AllocationInfeasibleError(
                    f"dialect floor for {d} ({need} items) cannot be met together "
                    "with the stratum floors and population caps")
            i = max(donors, key=lambda j: ints[j])
            j = max(room, key=lambda k: weights[k])
            ints[i] -= 1; ints[j] += 1
    # final verification: never return a constraint-violating allocation
    if sum(ints) != budget or any(
            not stratum_floors[i] <= ints[i] <= strata[i]["n_pop"] for i in range(S)):
        raise AllocationInfeasibleError("internal: allocation violates budget/floor/cap constraints")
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

class GateContractError(ValueError):
    """A sequential-gate request violates its stated contract.

    Raised instead of silently deciding at the wrong alpha, accepting
    impossible inputs, or flipping a terminal decision on an extra look
    (the pre-0.5.0 behaviour)."""

def _gate_finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)

class SequentialGate:
    """Sequential regression gate with O'Brien-Fleming-style alpha spending.

    Feed per-dialect drop estimates; the gate decides DROP / NO_DROP /
    CONTINUE for the worst dialect at controlled false-alarm rate, instead
    of naive repeated peeking at a fixed z threshold.

    Contract (0.5.0): the two-sided normal base quantile is computed for
    the requested alpha (any value in (0, 1)) and is the same at interim
    and final looks — pre-0.5.0 every alpha != 0.05 used the alpha=0.01
    boundary at interim looks while the final look hardcoded the
    alpha=0.05 value, so an alpha=0.01 gate could DROP at z=2.2.
    Constructor and decide() inputs are validated by name
    (GateContractError); items_used must be non-decreasing and within
    [0, max_items]; a terminal DROP/NO_DROP is latched — later calls
    return it without counting another look, so extra peeking cannot
    flip the decision or spend more alpha."""
    def __init__(self, max_items, alpha=0.05, min_drop=0.02):
        if not isinstance(max_items, int) or isinstance(max_items, bool) or max_items <= 0:
            raise GateContractError(
                f"max_items {max_items!r} is not a positive integer")
        if not _gate_finite(alpha) or not 0 < alpha < 1:
            raise GateContractError(f"alpha {alpha!r} is outside (0, 1)")
        if not _gate_finite(min_drop) or not 0 <= min_drop <= 1:
            raise GateContractError(f"min_drop {min_drop!r} is outside [0, 1]")
        self.max_items = max_items; self.alpha = alpha; self.min_drop = min_drop
        self.base_z = NormalDist().inv_cdf(1 - alpha/2)
        self.spent = 0; self.looks = 0; self.decision = None
    def boundary_z(self, info_fraction):
        # O'Brien-Fleming-like: very conservative early, base_z at the end
        if not _gate_finite(info_fraction) or not 0 < info_fraction <= 1:
            raise GateContractError(
                f"info_fraction {info_fraction!r} is outside (0, 1]")
        t = max(info_fraction, 0.01)
        return self.base_z/(t**0.25)
    def decide(self, drop_estimate, drop_se, items_used):
        if not _gate_finite(drop_estimate) or not -1 <= drop_estimate <= 1:
            raise GateContractError(
                f"drop_estimate {drop_estimate!r} is not a finite accuracy "
                "difference in [-1, 1]")
        if not _gate_finite(drop_se) or drop_se <= 0:
            raise GateContractError(
                f"drop_se {drop_se!r} is not a finite positive standard error")
        if not isinstance(items_used, int) or isinstance(items_used, bool) \
                or not 0 <= items_used <= self.max_items:
            raise GateContractError(
                f"items_used {items_used!r} is not an integer in "
                f"[0, {self.max_items}]")
        if items_used < self.spent:
            raise GateContractError(
                f"items_used went backwards ({self.spent} -> {items_used}); "
                "looks must be cumulative")
        if self.decision is not None:
            return self.decision
        self.looks += 1; self.spent = items_used
        z = drop_estimate/drop_se
        if items_used > 0:
            bound = self.boundary_z(items_used/self.max_items)
            if z > bound and drop_estimate > self.min_drop:
                self.decision = "DROP"; return self.decision
        if items_used >= self.max_items:
            self.decision = "DROP" if (z > self.base_z
                                        and drop_estimate > self.min_drop) else "NO_DROP"
            return self.decision
        # futility: even the optimistic end cannot reach min_drop
        if drop_estimate + 1.0*drop_se < self.min_drop and items_used > 0.3*self.max_items:
            self.decision = "NO_DROP"; return self.decision
        return "CONTINUE"
