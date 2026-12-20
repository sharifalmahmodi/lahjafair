"""Python SDK for a running LahjaFair server."""
import json, urllib.request

class LahjaFairClient:
    def __init__(self, base_url="http://127.0.0.1:8765", token=None):
        self.base = base_url.rstrip("/"); self.token = token
    def _call(self, method, path, body=None):
        req = urllib.request.Request(self.base+path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type":"application/json",
                     **({"Authorization":f"Bearer {self.token}"} if self.token else {})})
        with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)
    def health(self): return self._call("GET", "/health")
    def datasets(self): return self._call("GET", "/api/datasets")
    def evaluate(self, dataset, adapter="longest"):
        return self._call("POST", "/api/evaluate", {"dataset":dataset,"adapter":adapter})
    def allocate(self, dataset, budget, method="dhabt", pilot_accuracy=None):
        return self._call("POST", "/api/allocate",
                          {"dataset":dataset,"budget":budget,"method":method,
                           "pilot_accuracy":pilot_accuracy or {}})
    def runs(self): return self._call("GET", "/api/runs")
    def job(self, job_id): return self._call("GET", f"/api/jobs/{job_id}")
