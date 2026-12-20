"""Ingest + leakage/bias audit for evaluation item sets."""
import json, collections, math, urllib.request, urllib.parse
from .domain import Item
from .text import tokens

def load_jsonl(path):
    items = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line: items.append(Item.from_dict(json.loads(line)))
    return items

def dump_jsonl(items, path):
    with open(path, "w", encoding="utf-8") as f:
        for it in items: f.write(json.dumps(it.to_dict(), ensure_ascii=False)+"\n")

def fetch_hf_rows(dataset="MBZUAI/Dialectal-Arabic-MMLU", split="test", page=100, max_rows=None):
    """Fetch via the HF datasets-server rows API (stdlib only)."""
    items, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"dataset":dataset,"config":"default","split":split,
                                    "offset":offset,"length":page})
        with urllib.request.urlopen(f"https://huggingface.co/api/datasets-server/rows?{q}", timeout=60) as r:
            data = json.load(r)
        rows = data.get("rows", [])
        if not rows: break
        for row in rows: items.append(Item.from_dict(row["row"]))
        offset += len(rows)
        if max_rows and len(items) >= max_rows: return items[:max_rows]
        if offset >= data.get("num_rows_total", 0): break
    return items

def audit_items(items, sample_per_dialect=400, seed=7):
    """Answer-position bias, length bias, parallel-qid structure, duplicates."""
    import random
    rng = random.Random(seed)
    by_d = collections.defaultdict(list)
    for it in items: by_d[it.dialect].append(it)
    pos = collections.Counter(it.answer for it in items)
    longest_correct = sum(1 for it in items
                          if max(range(len(it.choices)), key=lambda i: len(it.choices[i])) == it.answer)
    qids = collections.defaultdict(set)
    for it in items: qids[(it.domain, it.qid)].add(it.dialect)
    parallel = sum(1 for v in qids.values() if len(v) > 1)
    seen, dup = set(), 0
    for it in items:
        key = (it.dialect, it.question.strip())
        if key in seen: dup += 1
        seen.add(key)
    # Near-duplicate leakage: token-Jaccard of sampled items vs MSA items.
    msa = by_d.get("MSA", [])
    msa_sets = [set(tokens(it.question+" "+" ".join(it.choices))) for it in msa]
    inv = collections.defaultdict(list)
    for i, s in enumerate(msa_sets):
        for t in s: inv[t].append(i)
    leakage = {}
    for d, group in sorted(by_d.items()):
        if d == "MSA" or not msa: continue
        sample = group if len(group) <= sample_per_dialect else rng.sample(group, sample_per_dialect)
        bests = []
        for it in sample:
            s = set(tokens(it.question+" "+" ".join(it.choices)))
            cand = collections.Counter()
            for t in s:
                for i in inv.get(t, []): cand[i] += 1
            best = 0.0
            for i, inter in cand.most_common(20):
                union = len(s | msa_sets[i])
                if union: best = max(best, inter/union)
            bests.append(best)
        leakage[d] = {"sampled": len(sample),
                      "mean_best_jaccard_vs_msa": round(sum(bests)/len(bests),4) if bests else 0,
                      "share_jaccard_ge_0.8": round(sum(1 for b in bests if b >= .8)/len(bests),4) if bests else 0}
    return {"n": len(items),
            "by_dialect": {d: len(v) for d, v in sorted(by_d.items())},
            "domains": len(set(it.domain for it in items)),
            "answer_position_counts": {str(k): pos[k] for k in sorted(pos)},
            "longest_choice_accuracy": round(longest_correct/len(items),4) if items else 0,
            "parallel_qids": parallel, "unique_qids": len(qids),
            "exact_duplicates": dup, "leakage_vs_msa": leakage,
            "mean_question_chars": {d: round(sum(len(it.question) for it in v)/len(v),1)
                                    for d, v in sorted(by_d.items())}}
