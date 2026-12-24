"""Recorded-prediction identity benchmark (0.3.0).

Pre-registered 2026-12-24 (spot check disclosed in the work notes):
legacy `qid|dialect` keys collide on >50% of real items and an oracle
imported through them scores <50%; longest-choice predictions imported
through legacy keys change >25% of predictions and move accuracy >1pt.
After the fix, canonical `domain|qid|dialect` keys reproduce direct
predictions exactly and ambiguous/missing/invalid keys are refused.

Usage: python scripts/prediction_identity_benchmark.py ITEMS_JSONL
Writes docs/prediction-identity.json. Items: DialectalArabicMMLU
(CC BY 4.0) via scripts/fetch_data.py; no item text is written out.
"""
import argparse, collections, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from lahjafair.ingest import load_jsonl
from lahjafair.models import (LongestChoice, RecordedPredictions,
                              PredictionIdentityError, prediction_key)

def legacy_import(items, preds):
    """Reproduce the pre-0.3.0 import: dict keyed qid|dialect, missing -> 0."""
    mapping = {f"{it.qid}|{it.dialect}": p for it, p in zip(items, preds)}
    return [mapping.get(f"{it.qid}|{it.dialect}", 0) for it in items], len(mapping)

def accuracy(items, preds):
    return round(sum(p == it.answer for it, p in zip(items, preds)) / len(items), 4)

def refused(fn):
    try:
        fn(); return False
    except PredictionIdentityError:
        return True

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("items_jsonl")
    ap.add_argument("--out", default="docs/prediction-identity.json")
    args = ap.parse_args()
    items = load_jsonl(args.items_jsonl)

    key_counts = {}
    for name, key in (("qid", lambda it: it.qid),
                      ("qid|dialect", lambda it: f"{it.qid}|{it.dialect}"),
                      ("domain|qid|dialect", prediction_key)):
        c = collections.Counter(key(it) for it in items)
        key_counts[name] = {
            "unique_keys": len(c), "max_multiplicity": max(c.values()),
            "items_in_colliding_keys": sum(v for v in c.values() if v > 1),
            "colliding_share": round(
                sum(v for v in c.values() if v > 1) / len(items), 4)}

    oracle = [it.answer for it in items]
    oracle_legacy, legacy_map_size = legacy_import(items, oracle)
    longest = LongestChoice().predict(items)
    longest_legacy, _ = legacy_import(items, longest)
    by_dialect = {}
    for d in sorted({it.dialect for it in items}):
        idx = [i for i, it in enumerate(items) if it.dialect == d]
        by_dialect[d] = {
            "direct": accuracy([items[i] for i in idx], [longest[i] for i in idx]),
            "legacy_imported": accuracy([items[i] for i in idx],
                                        [longest_legacy[i] for i in idx])}

    canonical = {prediction_key(it): p for it, p in zip(items, longest)}
    adapter = RecordedPredictions(canonical)
    canonical_preds = adapter.predict(items)
    legacy_mapping = {f"{it.qid}|{it.dialect}": p for it, p in zip(items, longest)}
    partial = dict(canonical); partial.pop(next(iter(partial)))
    bad_range = dict(canonical); bad_range[next(iter(bad_range))] = 99
    bad_type = dict(canonical); bad_type[next(iter(bad_type))] = "1"

    result = {
        "n_items": len(items),
        "domains": len({it.domain for it in items}),
        "unique_qids": len({it.qid for it in items}),
        "key_collisions": key_counts,
        "oracle_accuracy_legacy_keys": accuracy(items, oracle_legacy),
        "oracle_accuracy_canonical_keys": accuracy(
            items, RecordedPredictions(
                {prediction_key(it): it.answer for it in items}).predict(items)),
        "legacy_mapping_size": legacy_map_size,
        "longest_choice_direct_accuracy": accuracy(items, longest),
        "longest_choice_legacy_imported_accuracy": accuracy(items, longest_legacy),
        "longest_choice_predictions_changed_share": round(
            sum(a != b for a, b in zip(longest, longest_legacy)) / len(items), 4),
        "longest_choice_by_dialect": by_dialect,
        "canonical_reproduces_direct_exactly": canonical_preds == longest,
        "ambiguous_legacy_key_refused": refused(
            lambda: RecordedPredictions(legacy_mapping).predict(items)),
        "missing_prediction_refused_by_default": refused(
            lambda: RecordedPredictions(partial).predict(items)),
        "out_of_range_prediction_refused": refused(
            lambda: RecordedPredictions(bad_range).predict(items)),
        "non_integer_prediction_refused": refused(
            lambda: RecordedPredictions(bad_type).predict(items)),
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps(result, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
