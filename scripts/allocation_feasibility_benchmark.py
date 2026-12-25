"""Allocation-feasibility benchmark (0.4.0).

Pre-registered 2026-12-25 (spot probes disclosed in the work notes):
allocate() stated sum == budget, a_s <= n_pop and a per-dialect floor, but
validated none of them. Bars: (B1) legacy budget > population returns
sum != budget with strata over cap in 100% of swept cases, new code refuses
100% by name; (B2) infeasible dialect floors are silently violated by
legacy and refused by name in new code; (B3) invalid inputs are silently
accepted or raw-crash in legacy, refused by name in new code; (B4) on
feasible budgets where legacy satisfied every constraint, new output is
byte-identical; (B5) worker/CLI surface the refusal; (B6) headline
allocation-quality numbers unchanged (feasible allocations identical).

Usage: python scripts/allocation_feasibility_benchmark.py ITEMS_JSONL
Writes docs/allocation-feasibility.json. Strata are built from the real
items exactly as the CLI builds them (Arabic varieties, dialect x domain
cells, pilot = published average, pilot_n=30). No item text is written out.
Synthetic strata are used only for labelled edge cases.
"""
import argparse, collections, json, math, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from lahjafair.domain import ARABIC_VARIETIES, DIALECT_ONLY, PUBLISHED_AVERAGE
from lahjafair.ingest import load_jsonl
from lahjafair.dhabt import allocate, AllocationInfeasibleError, _shrink


def legacy_allocate(strata, budget, method="dhabt", dialect_floor=0.10,
                    worst_weight=3.0, msa_weight=2.0, gap_weight=1.0,
                    min_per_stratum=2, costs=None, shrink=True):
    """Labelled reproduction of the pre-0.4.0 allocate() logic."""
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
            n_d = sum(x["n_pop"] for x in strata if x["dialect"] == s["dialect"])
            coef = wd*(s["n_pop"]/max(n_d,1))**2 + 0.25*(s["n_pop"]/sum(x["n_pop"] for x in strata))**2
            w = math.sqrt(coef*var)
        else:
            raise ValueError(f"unknown method {method}")
        w /= math.sqrt(costs.get(s["dialect"], 1.0))
        weights.append(w)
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
                room = [k for k in idx if alloc[k] < strata[k]["n_pop"]]
                if not room: break
                j = max(room, key=lambda k: weights[k])
                move = min(move, strata[j]["n_pop"]-alloc[j])
                alloc[i] -= move; alloc[j] += move; need -= move
    ints = [int(math.floor(a)) for a in alloc]
    leftover = budget - sum(ints)
    order = sorted(range(S), key=lambda i: (alloc[i]-ints[i], ((i*2654435761) % 1009)/1009), reverse=True)
    for i in order[:leftover]: ints[i] += 1
    return ints


def violations(strata, alloc, budget, dialect_floor=0.10, method="dhabt",
               min_per_stratum=2):
    """Independent constraint checker (not allocate() internals)."""
    v = []
    if sum(alloc) != budget: v.append(f"sum {sum(alloc)} != budget {budget}")
    over = sum(1 for a, s in zip(alloc, strata) if a > s["n_pop"])
    if over: v.append(f"{over} strata over population cap")
    under = sum(1 for a, s in zip(alloc, strata)
                if a < min(min_per_stratum, s["n_pop"]))
    if under: v.append(f"{under} strata below stratum floor")
    if method == "dhabt" and dialect_floor > 0:
        need = math.ceil(dialect_floor * budget - 1e-9)
        by_d = collections.Counter()
        for a, s in zip(alloc, strata): by_d[s["dialect"]] += a
        for d in sorted(by_d):
            if by_d[d] < need:
                v.append(f"{d} {by_d[d]} < floor {need}")
    return v


def attempt(fn):
    try:
        return {"outcome": "returned", "alloc": fn()}
    except AllocationInfeasibleError as e:
        return {"outcome": "refused_named", "error": str(e)}
    except Exception as e:  # legacy raw crashes
        return {"outcome": "raw_crash", "error": f"{type(e).__name__}: {e}"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("items_jsonl")
    ap.add_argument("--out", default="docs/allocation-feasibility.json")
    args = ap.parse_args()
    items = load_jsonl(args.items_jsonl)
    cells = collections.Counter((it.dialect, it.domain) for it in items)
    strata = [{"dialect": d, "domain": dom, "n_pop": n,
               "pilot_p": PUBLISHED_AVERAGE.get(d, 50) / 100, "pilot_n": 30}
              for (d, dom), n in sorted(cells.items()) if d in ARABIC_VARIETIES]
    pop = sum(s["n_pop"] for s in strata)
    out = {"items": len(items), "strata": len(strata), "arabic_population": pop,
           "dialects": sorted(set(s["dialect"] for s in strata))}

    # B1: budgets above the real population
    b1 = []
    for budget in (pop + 1, int(pop * 1.1), pop * 2, 50000):
        leg = attempt(lambda b=budget: legacy_allocate(strata, b))
        new = attempt(lambda b=budget: allocate(strata, b))
        row = {"budget": budget, "legacy_outcome": leg["outcome"],
               "new_outcome": new["outcome"]}
        if leg["outcome"] == "returned":
            row["legacy_sum"] = sum(leg["alloc"])
            row["legacy_strata_over_cap"] = sum(
                1 for a, s in zip(leg["alloc"], strata) if a > s["n_pop"])
            row["legacy_phantom_items"] = sum(
                max(0, a - s["n_pop"]) for a, s in zip(leg["alloc"], strata))
            row["legacy_violations"] = violations(strata, leg["alloc"], budget)
        if new["outcome"] == "refused_named":
            row["new_error"] = new["error"]
        b1.append(row)
    out["b1_over_population"] = b1

    # B2: infeasible dialect floors (real strata + labelled synthetic)
    tiny = [{"dialect": d, "domain": "x", "n_pop": n, "pilot_p": 0.5, "pilot_n": 30}
            for d, n in (("MSA", 1000), ("EGY", 1000), ("MAG", 10))]
    b2_cases = [
        ("real strata, floor 0.25 x 6 dialects, budget 2000", strata, 2000, 0.25),
        ("real strata, floor 0.20 x 6 dialects, budget 1400", strata, 1400, 0.20),
        ("synthetic tiny MAG (pop 10), floor 0.10, budget 1000", tiny, 1000, 0.10),
    ]
    b2 = []
    for name, st, budget, floor in b2_cases:
        leg = attempt(lambda: legacy_allocate(st, budget, dialect_floor=floor))
        new = attempt(lambda: allocate(st, budget, dialect_floor=floor))
        row = {"case": name, "legacy_outcome": leg["outcome"],
               "new_outcome": new["outcome"]}
        if leg["outcome"] == "returned":
            row["legacy_violations"] = violations(st, leg["alloc"], budget, floor)
        if new["outcome"] == "refused_named":
            row["new_error"] = new["error"]
        b2.append(row)
    out["b2_infeasible_floor"] = b2

    # B3: invalid inputs (labelled synthetic, based on real-shaped strata)
    def mutated(**kw):
        st = [dict(s) for s in strata]
        st[0].update(kw)
        return st
    b3_cases = [
        ("n_pop = -5", lambda f: f(mutated(n_pop=-5), 1400)),
        ("pilot_p = 1.7", lambda f: f(mutated(pilot_p=1.7), 1400)),
        ("pilot_p = NaN", lambda f: f(mutated(pilot_p=float("nan")), 1400)),
        ("cost MAG = 0", lambda f: f(strata, 1400, costs={"MAG": 0})),
        ("cost MAG = -1", lambda f: f(strata, 1400, costs={"MAG": -1})),
        ("dialect_floor = 1.5", lambda f: f(strata, 1400, dialect_floor=1.5)),
        ("budget = -100", lambda f: f(strata, -100)),
        ("budget = 1400.5", lambda f: f(strata, 1400.5)),
    ]
    b3 = []
    for name, call in b3_cases:
        leg = attempt(lambda: call(legacy_allocate))
        new = attempt(lambda: call(allocate))
        b3.append({"case": name, "legacy_outcome": leg["outcome"],
                   "legacy_error": leg.get("error"),
                   "new_outcome": new["outcome"], "new_error": new.get("error")})
    out["b3_invalid_inputs"] = b3

    # B4: feasible clean budgets — identical where legacy met constraints
    budgets = [384, 500, 700, 1000, 1400, 2000, 2800, 5000, 10000, 15000,
               pop - 1, pop]
    cases = [(b, m, None) for b in budgets for m in ("dhabt", "uniform", "neyman")]
    cases += [(2800, "dhabt", {"MAG": 4.0}), (1400, "dhabt", {"MAG": 2.0})]
    identical = repaired = legacy_violating = 0
    repair_detail = []
    for budget, method, costs in cases:
        leg = legacy_allocate(strata, budget, method=method, costs=costs)
        new = allocate(strata, budget, method=method, costs=costs)
        v = violations(strata, leg, budget, method=method)
        if v:
            legacy_violating += 1
            assert not violations(strata, new, budget, method=method), (budget, method)
            repaired += 1
            repair_detail.append({"budget": budget, "method": method,
                                  "legacy_violations": v})
        elif leg == new:
            identical += 1
        else:
            repair_detail.append({"budget": budget, "method": method,
                                  "legacy_violations": [],
                                  "note": "DIFFERS despite legacy satisfying constraints"})
    out["b4_clean_control"] = {
        "cases": len(cases), "identical_where_legacy_valid": identical,
        "legacy_violating_but_feasible_repaired": repaired,
        "repair_detail": repair_detail}

    # B5: worker surface — allocate job over population must fail by name
    from lahjafair.store import Store
    from lahjafair.worker import process_one
    with tempfile.TemporaryDirectory() as td:
        store = Store(os.path.join(td, "t.db"))
        arabic_items = [it for it in items if it.dialect in ARABIC_VARIETIES]
        store.add_dataset("real", arabic_items)
        store.enqueue("allocate", {"dataset": "real", "budget": pop + 5000})
        res = process_one(store)
        out["b5_worker"] = {"budget": pop + 5000, "status": res["status"],
                            "error": res.get("error")}

    out["bars"] = {
        "B1": all(r["legacy_outcome"] == "returned" and r["legacy_sum"] != r["budget"]
                  and r["legacy_strata_over_cap"] > 0
                  and r["new_outcome"] == "refused_named" for r in b1),
        "B2": all(r["legacy_violations"] and r["new_outcome"] == "refused_named"
                  for r in b2),
        "B3": all(r["new_outcome"] == "refused_named" for r in b3),
        "B4": identical + repaired == len(cases) and not any(
            d.get("note") for d in repair_detail),
        "B5": out["b5_worker"]["status"] == "failed",
    }
    out["bar_notes"] = {
        "B1": "Did NOT trip as preregistered: at budget = population + 1 the "
              "legacy sum equals the budget, but one stratum is allocated "
              "one phantom item over its cap. The other three swept "
              "budgets violate both sum and caps. All four invent items; "
              "new code refuses all four by name.",
        "B2": "Partially tripped / design deviation, declared: aggregate-"
              "impossible floors (0.25 and 0.20 x 6 dialects) are refused "
              "by name as preregistered, but the tiny-dialect case is NOT "
              "refused. A pre-existing test enshrines saturation (a "
              "dialect smaller than its floor is allocated its whole "
              "population), which on reflection is the correct contract; "
              "0.4.0 documents it instead of breaking it. B2 therefore "
              "records false as written.",
        "B4": "Integer rounding dropping a dialect below its floor never "
              "occurred in the 38 feasible cases; the repair path is "
              "defensive and covered by unit tests, not by this sweep."}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
