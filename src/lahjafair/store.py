"""SQLite store: datasets, items, runs, jobs, audit log."""
import sqlite3, json, time, hashlib

SCHEMA = """
CREATE TABLE IF NOT EXISTS datasets(id INTEGER PRIMARY KEY, name TEXT UNIQUE, created REAL, n_items INTEGER);
CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, dataset_id INTEGER, dialect TEXT, qid TEXT,
  question TEXT, choices TEXT, answer INTEGER, domain TEXT);
CREATE INDEX IF NOT EXISTS idx_items_ds ON items(dataset_id, dialect);
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, dataset_id INTEGER, model TEXT, created REAL, report TEXT);
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, kind TEXT, payload TEXT, status TEXT, created REAL, result TEXT);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, ts REAL, actor TEXT, action TEXT, detail TEXT);
"""
class Store:
    def __init__(self, path="lahjafair.db"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA); self.db.commit()
    def audit(self, actor, action, detail=""):
        self.db.execute("INSERT INTO audit(ts,actor,action,detail) VALUES(?,?,?,?)",
                        (time.time(), actor, action, str(detail)[:500])); self.db.commit()
    def add_dataset(self, name, items, actor="cli"):
        cur = self.db.execute("INSERT OR REPLACE INTO datasets(name,created,n_items) VALUES(?,?,?)",
                              (name, time.time(), len(items)))
        ds = cur.lastrowid
        self.db.execute("DELETE FROM items WHERE dataset_id=?", (ds,))
        self.db.executemany("INSERT INTO items(dataset_id,dialect,qid,question,choices,answer,domain) VALUES(?,?,?,?,?,?,?)",
            [(ds, it.dialect, it.qid, it.question, json.dumps(it.choices, ensure_ascii=False), it.answer, it.domain) for it in items])
        self.db.commit(); self.audit(actor, "dataset.add", f"{name} n={len(items)}")
        return ds
    def get_items(self, name):
        from .domain import Item
        row = self.db.execute("SELECT id FROM datasets WHERE name=?", (name,)).fetchone()
        if not row: raise KeyError(f"dataset {name} not found")
        rows = self.db.execute("SELECT * FROM items WHERE dataset_id=? ORDER BY id", (row["id"],)).fetchall()
        return [Item(r["dialect"], r["qid"], r["question"], json.loads(r["choices"]), r["answer"], r["domain"]) for r in rows]
    def list_datasets(self):
        return [dict(r) for r in self.db.execute("SELECT name,n_items,created FROM datasets ORDER BY name")]
    def add_run(self, dataset, model, report, actor="cli"):
        row = self.db.execute("SELECT id FROM datasets WHERE name=?", (dataset,)).fetchone()
        cur = self.db.execute("INSERT INTO runs(dataset_id,model,created,report) VALUES(?,?,?,?)",
                              (row["id"] if row else None, model, time.time(), json.dumps(report, ensure_ascii=False)))
        self.db.commit(); self.audit(actor, "run.add", f"{dataset} {model}")
        return cur.lastrowid
    def list_runs(self, limit=50):
        return [{"id":r["id"],"model":r["model"],"created":r["created"],
                 "report":json.loads(r["report"])} for r in
                self.db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,))]
    def enqueue(self, kind, payload):
        cur = self.db.execute("INSERT INTO jobs(kind,payload,status,created) VALUES(?,?,?,?)",
                              (kind, json.dumps(payload, ensure_ascii=False), "queued", time.time()))
        self.db.commit(); return cur.lastrowid
    def claim_job(self):
        row = self.db.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
        if not row: return None
        self.db.execute("UPDATE jobs SET status='running' WHERE id=?", (row["id"],)); self.db.commit()
        return {"id": row["id"], "kind": row["kind"], "payload": json.loads(row["payload"])}
    def finish_job(self, job_id, result, status="done"):
        self.db.execute("UPDATE jobs SET status=?, result=? WHERE id=?",
                        (status, json.dumps(result, ensure_ascii=False), job_id)); self.db.commit()
    def job(self, job_id):
        row = self.db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return dict(row) if row else None
    def fingerprint(self, name):
        items = self.get_items(name)
        h = hashlib.sha256()
        for it in items: h.update(f"{it.dialect}|{it.qid}|{it.question}|{it.answer}\n".encode())
        return h.hexdigest()
