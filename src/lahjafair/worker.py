"""Background worker: executes queued evaluation / allocation jobs."""
import time, collections
from .models import ADAPTERS
from .scoring import score_predictions
from .dhabt import allocate
from .domain import ARABIC_VARIETIES

def process_one(store):
    job = store.claim_job()
    if not job: return None
    try:
        p = job["payload"]
        if job["kind"] == "evaluate":
            items = store.get_items(p["dataset"])
            adapter = ADAPTERS[p.get("adapter","longest")]()
            report = score_predictions(items, adapter.predict(items))
            run_id = store.add_run(p["dataset"], adapter.name, report, actor="worker")
            result = {"run_id": run_id, "overall_accuracy": report["overall_accuracy"]}
        elif job["kind"] == "allocate":
            items = store.get_items(p["dataset"])
            cells = collections.Counter((it.dialect, it.domain) for it in items)
            pilot = p.get("pilot_accuracy", {})
            strata = [{"dialect": d, "domain": dom, "n_pop": n,
                       "pilot_p": pilot.get(d, 0.5), "pilot_n": 30}
                      for (d, dom), n in sorted(cells.items()) if d in ARABIC_VARIETIES]
            alloc = allocate(strata, int(p["budget"]), method=p.get("method","dhabt"))
            result = {"allocation": [{"dialect": s["dialect"], "domain": s["domain"], "items": a}
                                     for s, a in zip(strata, alloc) if a > 0],
                      "total": sum(alloc)}
        else:
            raise ValueError(f"unknown job kind {job['kind']}")
        store.finish_job(job["id"], result)
        return {"job_id": job["id"], "status": "done", "result": result}
    except Exception as e:
        store.finish_job(job["id"], {"error": str(e)}, status="failed")
        return {"job_id": job["id"], "status": "failed", "error": str(e)}

def run_forever(store, poll_seconds=2.0):
    while True:
        if process_one(store) is None: time.sleep(poll_seconds)
