import json, math, os, sys, tempfile, threading, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from lahjafair.domain import Item, PUBLISHED_PROFILES, PUBLISHED_AVERAGE
from lahjafair.text import normalize_arabic, tokens, lexical_overlap
from lahjafair.scoring import score_predictions, wilson, mcnemar, bootstrap_gap_ci
from lahjafair.dhabt import (allocate, stratified_estimate, shrink_estimates,
                             SequentialGate, AllocationInfeasibleError,
                             GateContractError)
from lahjafair.ingest import audit_items, load_jsonl, dump_jsonl
from lahjafair.models import (LongestChoice, KeywordOverlap, RecordedPredictions,
                             PredictionIdentityError, prediction_key)
from lahjafair.store import Store
from lahjafair.worker import process_one
from lahjafair.report import arabic_report

def sample_items():
    items = []
    for d in ("MSA","EGY","MAG"):
        for i in range(20):
            items.append(Item(d, str(i), f"سؤال {d} رقم {i} عن العاصمة؟",
                              ["القاهرة", "الرياض مدينة كبيرة", "بغداد", "دمشق"], i % 4,
                              "geography" if i % 2 else "history"))
    return items

def strata(pilot=None):
    pilot = pilot or PUBLISHED_AVERAGE
    return [{"dialect": d, "domain": f"dom{j}", "n_pop": 98,
             "pilot_p": pilot[d]/100, "pilot_n": 30}
            for d in ("MSA","EGY","KSA","MAG","SYR","UAE") for j in range(32)]

def test_item_validation():
    try:
        Item("XXX","1","q",["a","b"],0).validate(); assert False
    except ValueError: pass
    try:
        Item("MSA","1","q",["a"],0).validate(); assert False
    except ValueError: pass

def test_normalize_folds():
    assert normalize_arabic("الإسكندريةُ") == "الاسكندريه"
    assert tokens("أهلا بالعالم!") == ["اهلا","بالعالم"]

def test_wilson_bounds():
    p, lo, hi = wilson(50, 100); assert lo < p < hi
    assert wilson(0, 0) == (0.0, 0.0, 1.0)

def test_scoring_gap():
    items = sample_items()
    preds = [it.answer if it.dialect != "MAG" else (it.answer+1) % 4 for it in items]
    r = score_predictions(items, preds)
    assert r["worst_dialect"] == "MAG" and r["msa_gap_points"] == 100.0
    assert r["by_dialect"]["MSA"]["accuracy"] == 1.0

def test_mcnemar_and_bootstrap():
    items = sample_items()
    good = [it.answer for it in items]; bad = [(it.answer+1) % 4 for it in items]
    assert mcnemar(items, good, bad)["a_only"] == len(items)
    ci = bootstrap_gap_ci(items, good, reps=100)
    assert ci["ci95"][0] <= ci["gap_points_median"] <= ci["ci95"][1] + 1

def test_allocate_total_and_floors():
    for method in ("uniform","neyman","dhabt"):
        alloc = allocate(strata(), 1400, method=method)
        assert sum(alloc) == 1400 and all(a >= 2 for a in alloc)
    alloc = allocate(strata(), 1400, method="dhabt")
    by_d = {}
    for s, a in zip(strata(), alloc): by_d[s["dialect"]] = by_d.get(s["dialect"],0)+a
    assert by_d["MAG"] > by_d["EGY"]  # worst dialect gets more
    assert all(v >= 140 for v in by_d.values())  # 10% floor

def test_allocate_costs_and_caps():
    alloc = allocate(strata(), 2800, method="dhabt", costs={"MAG": 4.0})
    assert sum(alloc) == 2800
    small = [{"dialect":"MSA","domain":"a","n_pop":10,"pilot_p":.5,"pilot_n":5},
             {"dialect":"MAG","domain":"a","n_pop":1000,"pilot_p":.5,"pilot_n":5}]
    alloc = allocate(small, 500, method="dhabt")
    assert alloc[0] <= 10 and sum(alloc) == 500

def test_stratified_estimate_recovers():
    st = strata(); alloc = allocate(st, 1400, method="dhabt")
    correct = [round(a*s["pilot_p"]) for s, a in zip(st, alloc)]
    est = stratified_estimate(st, alloc, correct)
    assert abs(est["MAG"]["accuracy"] - 0.45) < 0.03
    assert est["MAG"]["se"] > 0

def test_shrinkage_gap_aware_preserves_gap():
    est = {"MSA":{"accuracy":.52,"se":.03},"MAG":{"accuracy":.40,"se":.03},
           "EGY":{"accuracy":.50,"se":.03}}
    plain = shrink_estimates(est, gap_aware=False)
    aware = shrink_estimates(est, gap_aware=True)
    gap_plain = plain["MSA"]["accuracy"]-plain["MAG"]["accuracy"]
    gap_aware = aware["MSA"]["accuracy"]-aware["MAG"]["accuracy"]
    assert gap_aware > gap_plain

def test_sequential_gate():
    gate = SequentialGate(max_items=2800)
    assert gate.decide(0.10, 0.01, 350) == "DROP"
    gate2 = SequentialGate(max_items=2800)
    assert gate2.decide(0.0, 0.01, 2800) == "NO_DROP"
    gate3 = SequentialGate(max_items=2800)
    # naive z=2.0 early must not decide under alpha spending
    assert gate3.decide(0.04, 0.02, 350) == "CONTINUE"

def test_sequential_gate_alpha_contract():
    # alpha is honoured at every look, including the final one (0.5.0):
    # pre-0.5.0 an alpha=0.01 gate DROPped at z=2.2 on the final look.
    assert SequentialGate(2800, alpha=0.01).decide(0.022, 0.01, 2800) == "NO_DROP"
    assert SequentialGate(2800, alpha=0.01).decide(0.03, 0.01, 2800) == "DROP"
    assert abs(SequentialGate(2800, alpha=0.10).boundary_z(1.0) - 1.644854) < 1e-6
    assert abs(SequentialGate(2800, alpha=0.001).boundary_z(1.0) - 3.290527) < 1e-6
    assert abs(SequentialGate(2800).boundary_z(1.0) - 1.959964) < 1e-6
    # no decision on zero items spent
    assert SequentialGate(2800).decide(0.10, 0.005, 0) == "CONTINUE"

def test_sequential_gate_terminal_latch():
    gate = SequentialGate(2800)
    assert gate.decide(0.10, 0.01, 350) == "DROP"
    assert gate.decide(0.0, 0.01, 2800) == "DROP"  # extra look cannot flip
    assert gate.looks == 1

def test_sequential_gate_refuses_invalid_by_name():
    import pytest
    for make in (lambda: SequentialGate(0), lambda: SequentialGate(-1),
                 lambda: SequentialGate(2800, alpha=0),
                 lambda: SequentialGate(2800, alpha=1.5),
                 lambda: SequentialGate(2800, min_drop=-0.5),
                 lambda: SequentialGate(2800, min_drop=2)):
        with pytest.raises(GateContractError):
            make()
    gate = SequentialGate(2800)
    for args in ((float("nan"), 0.01, 100), (0.10, 0.0, 2800),
                 (0.10, float("inf"), 100), (5.0, 0.01, 100),
                 (0.10, 0.01, -1), (0.10, 0.01, 2801)):
        with pytest.raises(GateContractError):
            gate.decide(*args)
    gate.decide(0.01, 0.02, 2000)
    with pytest.raises(GateContractError):
        gate.decide(0.01, 0.02, 100)  # items_used backwards

def test_audit_detects_bias():
    items = sample_items()
    a = audit_items(items, sample_per_dialect=10)
    assert a["n"] == 60 and a["parallel_qids"] == 20
    assert 0 <= a["longest_choice_accuracy"] <= 1

def test_models():
    items = sample_items()
    assert len(LongestChoice().predict(items)) == len(items)
    assert len(KeywordOverlap(True).predict(items)) == len(items)
    rec = RecordedPredictions({prediction_key(it): it.answer for it in items})
    assert rec.predict(items) == [it.answer for it in items]
    assert rec.key_forms["canonical"] == len(items)

def test_recorded_prediction_identity():
    # qid repeats across domains: legacy qid|dialect cannot identify an item
    items = [Item("MSA", "1", "q1", ["a", "b"], 0, "algebra"),
             Item("MSA", "1", "q2", ["a", "b"], 1, "anatomy")]
    try:
        RecordedPredictions({"1|MSA": 0}).predict(items); assert False
    except PredictionIdentityError: pass
    rec = RecordedPredictions({"algebra|1|MSA": 0, "anatomy|1|MSA": 1})
    assert rec.predict(items) == [0, 1]
    # legacy keys still work when they match exactly one item
    assert RecordedPredictions({"1|MSA": 1}).predict(items[:1]) == [1]
    assert RecordedPredictions({"1": 1}).predict(items[:1]) == [1]
    # missing predictions are refused, not defaulted to choice 0
    try:
        RecordedPredictions({"algebra|1|MSA": 0}).predict(items); assert False
    except PredictionIdentityError: pass
    rec = RecordedPredictions({"algebra|1|MSA": 0}, allow_missing=True)
    assert rec.predict(items) == [0, 0] and rec.missing == 1
    # invalid values are refused
    for bad in (2, -1, "1", 1.0, True):
        try:
            RecordedPredictions({"algebra|1|MSA": bad,
                                 "anatomy|1|MSA": 1}).predict(items); assert False
        except PredictionIdentityError: pass

def test_store_worker_roundtrip():
    with tempfile.TemporaryDirectory() as td:
        store = Store(os.path.join(td, "t.db"))
        store.add_dataset("demo", sample_items())
        assert store.list_datasets()[0]["n_items"] == 60
        assert len(store.fingerprint("demo")) == 64
        job_id = store.enqueue("evaluate", {"dataset":"demo","adapter":"longest"})
        out = process_one(store)
        assert out["status"] == "done" and store.job(job_id)["status"] == "done"
        assert store.list_runs()[0]["report"]["n"] == 60
        store.enqueue("allocate", {"dataset":"demo","budget":48})
        out = process_one(store)
        assert out["result"]["total"] == 48

def test_jsonl_roundtrip():
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "x.jsonl")
        dump_jsonl(sample_items(), path)
        assert len(load_jsonl(path)) == 60

def test_arabic_report():
    items = sample_items()
    r = score_predictions(items, [it.answer for it in items])
    text = arabic_report(r, "demo")
    assert "أضعف لهجة" in text and "MSA" in text

def test_published_profiles_shape():
    assert len(PUBLISHED_PROFILES) == 19
    assert PUBLISHED_AVERAGE["MAG"] == 45.0 and PUBLISHED_AVERAGE["ENG"] == 62.8

def test_lexical_overlap():
    items = sample_items()
    by_d = {}
    for it in items: by_d.setdefault(it.dialect, []).append(it)
    ov = lexical_overlap(by_d)
    assert ov["MSA"]["jaccard_vs_ref"] == 1.0

def test_server_api():
    from lahjafair.server import make_handler
    from http.server import ThreadingHTTPServer
    with tempfile.TemporaryDirectory() as td:
        store = Store(os.path.join(td, "t.db"))
        store.add_dataset("demo", sample_items())
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(store, token="secret"))
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health") as r:
                assert json.load(r)["status"] == "ok"
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/datasets",
                                         headers={"Authorization":"Bearer secret"})
            with urllib.request.urlopen(req) as r:
                assert json.load(r)["datasets"][0]["name"] == "demo"
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/datasets"); assert False
            except urllib.error.HTTPError as e:
                assert e.code == 401
        finally:
            srv.shutdown()

def test_bootstrap_paired_cluster():
    # Parallel items: correctness perfectly correlated across dialects
    # (same items right everywhere, MSA shifted by a constant gap), so the
    # paired gap is constant and its CI must be far narrower than the
    # independent-resampling CI, which destroys the correlation.
    items, preds = [], []
    for d in ("MSA", "EGY", "MAG"):
        for i in range(200):
            it = Item(d, str(i), f"q{i}", ["a", "b", "c", "d"], 0, "dom")
            items.append(it)
            right = (i % 2 == 0) if d == "MSA" else (i % 4 == 0)
            preds.append(0 if right else 1)
    paired = bootstrap_gap_ci(items, preds, reps=400, paired=True)
    indep = bootstrap_gap_ci(items, preds, reps=400, paired=False)
    assert paired["method"] == "paired-cluster" and paired["n_clusters"] == 200
    assert indep["method"] == "independent"
    pw = paired["ci95"][1] - paired["ci95"][0]
    iw = indep["ci95"][1] - indep["ci95"][0]
    assert pw < 0.85 * iw, (paired, indep)

def test_bootstrap_falls_back_when_unaligned():
    items, preds = [], []
    for d, off in (("MSA", 0), ("MAG", 10000)):
        for i in range(50):
            items.append(Item(d, str(off + i), f"q{i}", ["a", "b"], 0, "dom"))
            preds.append(0 if i % 2 else 1)
    ci = bootstrap_gap_ci(items, preds, reps=100)
    assert ci["method"] == "independent" and ci["n_clusters"] is None


def test_allocation_feasibility_contract():
    st = strata()  # 192 strata, population 192*98 = 18816
    pop = sum(s["n_pop"] for s in st)
    # budget above population is refused, not filled with phantom items
    for budget in (pop + 1, pop * 2, 50000):
        try:
            allocate(st, budget); assert False
        except AllocationInfeasibleError as e:
            assert "exceeds the total population" in str(e)
    # exactly the population is feasible and exact
    alloc = allocate(st, pop)
    assert sum(alloc) == pop and all(a == s["n_pop"] for a, s in zip(alloc, st))
    # infeasible dialect floors are refused by name
    try:
        allocate(st, 2000, dialect_floor=0.25); assert False
    except AllocationInfeasibleError as e:
        assert "dialect floors sum" in str(e)
    # a dialect smaller than its floor saturates at its whole population
    tiny = [{"dialect": d, "domain": "x", "n_pop": n, "pilot_p": .5, "pilot_n": 30}
            for d, n in (("MSA", 1000), ("EGY", 1000), ("MAG", 10))]
    alloc = allocate(tiny, 1000)
    assert alloc[2] == 10 and sum(alloc) == 1000
    # invalid inputs are refused by name, not silently accepted / raw crash
    bad = [dict(st[0], n_pop=-5), dict(st[0], pilot_p=1.7),
           dict(st[0], pilot_p=float("nan"))]
    for first in bad:
        try:
            allocate([first] + st[1:], 1400); assert False
        except AllocationInfeasibleError: pass
    for kwargs in ({"costs": {"MAG": 0}}, {"costs": {"MAG": -1}},
                   {"dialect_floor": 1.5}):
        try:
            allocate(st, 1400, **kwargs); assert False
        except AllocationInfeasibleError: pass
    for budget in (-100, 1400.5):
        try:
            allocate(st, budget); assert False
        except AllocationInfeasibleError: pass
    # feasible allocations still satisfy every constraint, all methods
    for method in ("dhabt", "uniform", "neyman"):
        alloc = allocate(st, 1400, method=method)
        assert sum(alloc) == 1400
        assert all(2 <= a <= s["n_pop"] for a, s in zip(alloc, st))

def test_worker_allocate_over_population_fails_by_name():
    with tempfile.TemporaryDirectory() as td:
        store = Store(os.path.join(td, "t.db"))
        store.add_dataset("demo", sample_items())  # 60 items
        store.enqueue("allocate", {"dataset": "demo", "budget": 10000})
        out = process_one(store)
        assert out["status"] == "failed"
        assert "exceeds the total population" in out["error"]
