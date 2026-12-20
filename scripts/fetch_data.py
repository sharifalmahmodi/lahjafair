"""Fetch DialectalArabicMMLU (CC BY 4.0) to JSONL via HF rows API."""
import argparse, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from lahjafair.ingest import fetch_hf_rows, dump_jsonl
ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--max-rows", type=int)
a = ap.parse_args()
items = fetch_hf_rows(max_rows=a.max_rows)
dump_jsonl(items, a.out); print(len(items))
