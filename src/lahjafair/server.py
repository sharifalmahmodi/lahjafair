"""HTTP API + Arabic RTL operations console (stdlib http.server)."""
import json, os, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .worker import process_one
from .domain import DIALECTS

CONSOLE = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<title>LahjaFair — منصة تقييم عادلة للهجات</title>
<style>body{font-family:system-ui,sans-serif;margin:2rem;background:#faf7f2;color:#1c1917}
.card{background:#fff;border:1px solid #e7e0d4;border-radius:12px;padding:1rem 1.25rem;margin:1rem 0}
table{border-collapse:collapse}td,th{border:1px solid #e7e0d4;padding:.35rem .7rem}
.badge{background:#0f766e;color:#fff;border-radius:999px;padding:.1rem .6rem}</style></head>
<body><h1>LahjaFair <span class="badge">DHABT</span></h1>
<p>منصة تقييم نماذج الذكاء الاصطناعي بعدالة بين اللهجات العربية: القرار على أضعف لهجة، لا على المتوسط.</p>
<div class="card"><h2>مجموعات البيانات</h2><div id="ds">…</div></div>
<div class="card"><h2>آخر التشغيلات</h2><div id="runs">…</div></div>
<script>
async function load(){const ds=await(await fetch('/api/datasets')).json();
document.getElementById('ds').innerHTML='<table><tr><th>الاسم</th><th>البنود</th></tr>'+
ds.datasets.map(d=>`<tr><td>${d.name}</td><td>${d.n_items}</td></tr>`).join('')+'</table>';
const runs=await(await fetch('/api/runs')).json();
document.getElementById('runs').innerHTML=runs.runs.slice(0,5).map(r=>
`<p>${r.model}: دقة كلية ${(100*r.report.overall_accuracy).toFixed(1)}٪`+
(r.report.worst_dialect?` | أضعف لهجة ${r.report.worst_dialect} | فجوة الفصحى ${r.report.msa_gap_points} نقطة`:'')+'</p>').join('')||'لا تشغيلات بعد';}
load();</script></body></html>"""

def make_handler(store, token=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else (
                json.dumps(body, ensure_ascii=False).encode() if ctype == "application/json" else body.encode())
            self.send_response(code); self.send_header("Content-Type", ctype+"; charset=utf-8")
            self.send_header("Content-Length", str(len(data))); self.end_headers()
            self.wfile.write(data)
        def _auth_ok(self):
            return token is None or self.headers.get("Authorization") == f"Bearer {token}"
        def do_GET(self):
            if self.path == "/": return self._send(200, CONSOLE, "text/html")
            if self.path == "/health":
                return self._send(200, {"status":"ok","service":"lahjafair","time":time.time()})
            if self.path == "/metrics":
                runs = store.list_runs(1000)
                return self._send(200, f"# lahjafair runs\nlahjafair_runs_total {len(runs)}\n", "text/plain")
            if not self._auth_ok(): return self._send(401, {"error":"unauthorized"})
            if self.path == "/api/datasets": return self._send(200, {"datasets": store.list_datasets()})
            if self.path == "/api/runs": return self._send(200, {"runs": store.list_runs(20)})
            if self.path.startswith("/api/jobs/"):
                job = store.job(int(self.path.rsplit("/",1)[1]))
                return self._send(200 if job else 404, job or {"error":"not found"})
            return self._send(404, {"error":"not found"})
        def do_POST(self):
            if not self._auth_ok(): return self._send(401, {"error":"unauthorized"})
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            if self.path == "/api/evaluate":
                job_id = store.enqueue("evaluate", body)
                process_one(store)
                return self._send(202, {"job_id": job_id, "job": store.job(job_id)})
            if self.path == "/api/allocate":
                job_id = store.enqueue("allocate", body)
                process_one(store)
                job = store.job(job_id)
                result = json.loads(job["result"]) if job and job["result"] else {}
                return self._send(200, {"job_id": job_id, **result})
            return self._send(404, {"error":"not found"})
    return Handler

def serve(store, host="127.0.0.1", port=8765, token=None):
    token = token if token is not None else os.environ.get("LAHJAFAIR_TOKEN")
    server = ThreadingHTTPServer((host, port), make_handler(store, token))
    print(f"LahjaFair console at http://{host}:{port}/")
    server.serve_forever()
