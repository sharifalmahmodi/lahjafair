"""Command-line interface."""
import argparse, json, os, sys, collections
from .store import Store
from .ingest import load_jsonl, fetch_hf_rows, audit_items, dump_jsonl
from .models import ADAPTERS, RecordedPredictions, PredictionIdentityError
from .scoring import score_predictions, bootstrap_gap_ci
from .dhabt import allocate, AllocationInfeasibleError
from .domain import ARABIC_VARIETIES, PUBLISHED_AVERAGE
from .report import arabic_report

def main(argv=None):
    ap = argparse.ArgumentParser(prog="lahjafair", description="Dialect-fair Arabic LLM evaluation platform")
    ap.add_argument("--db", default=os.environ.get("LAHJAFAIR_DB", "lahjafair.db"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ingest"); p.add_argument("name"); p.add_argument("path")
    p = sub.add_parser("fetch"); p.add_argument("name"); p.add_argument("--max-rows", type=int)
    p = sub.add_parser("audit"); p.add_argument("name")
    p = sub.add_parser("evaluate"); p.add_argument("name")
    p.add_argument("--adapter", default="longest", choices=list(ADAPTERS)+["recorded"])
    p.add_argument("--predictions"); p.add_argument("--report-ar", action="store_true")
    p.add_argument("--allow-missing-predictions", action="store_true",
                   help="default items without a recorded prediction to choice 0 (counted in the report)")
    p = sub.add_parser("allocate"); p.add_argument("name"); p.add_argument("--budget", type=int, required=True)
    p.add_argument("--method", default="dhabt", choices=["dhabt","uniform","neyman"])
    p = sub.add_parser("serve"); p.add_argument("--host", default="127.0.0.1"); p.add_argument("--port", type=int, default=8765)
    p = sub.add_parser("worker")
    sub.add_parser("datasets"); sub.add_parser("runs")
    args = ap.parse_args(argv)
    store = Store(args.db)
    if args.cmd == "ingest":
        items = load_jsonl(args.path); store.add_dataset(args.name, items)
        print(json.dumps({"dataset": args.name, "n": len(items)}))
    elif args.cmd == "fetch":
        items = fetch_hf_rows(max_rows=args.max_rows); store.add_dataset(args.name, items)
        print(json.dumps({"dataset": args.name, "n": len(items)}))
    elif args.cmd == "audit":
        print(json.dumps(audit_items(store.get_items(args.name)), ensure_ascii=False, indent=1))
    elif args.cmd == "evaluate":
        items = store.get_items(args.name)
        if args.adapter == "recorded":
            mapping = json.load(open(args.predictions, encoding="utf-8"))
            adapter = RecordedPredictions(
                mapping, allow_missing=args.allow_missing_predictions)
        else:
            adapter = ADAPTERS[args.adapter]()
        try:
            preds = adapter.predict(items)
        except PredictionIdentityError as e:
            print(f"prediction identity error: {e}", file=sys.stderr); sys.exit(3)
        report = score_predictions(items, preds)
        if args.adapter == "recorded":
            report["prediction_keys"] = adapter.key_forms
        store.add_run(args.name, adapter.name, report)
        if args.report_ar: print(arabic_report(report, adapter.name))
        else: print(json.dumps(report, ensure_ascii=False, indent=1))
    elif args.cmd == "allocate":
        items = store.get_items(args.name)
        cells = collections.Counter((it.dialect, it.domain) for it in items)
        strata = [{"dialect": d, "domain": dom, "n_pop": n,
                   "pilot_p": PUBLISHED_AVERAGE.get(d, 50)/100, "pilot_n": 30}
                  for (d, dom), n in sorted(cells.items()) if d in ARABIC_VARIETIES]
        try:
            alloc = allocate(strata, args.budget, method=args.method)
        except AllocationInfeasibleError as e:
            print(f"allocation infeasible: {e}", file=sys.stderr); sys.exit(3)
        by_d = collections.Counter()
        for s, a in zip(strata, alloc): by_d[s["dialect"]] += a
        print(json.dumps({"method": args.method, "budget": args.budget,
                          "by_dialect": dict(by_d), "total": sum(alloc)}, ensure_ascii=False))
    elif args.cmd == "serve":
        from .server import serve; serve(store, args.host, args.port)
    elif args.cmd == "worker":
        from .worker import run_forever; run_forever(store)
    elif args.cmd == "datasets":
        print(json.dumps(store.list_datasets(), ensure_ascii=False))
    elif args.cmd == "runs":
        print(json.dumps(store.list_runs(10), ensure_ascii=False, indent=1))
if __name__ == "__main__": main()
