# CLI reference
`lahjafair [--db PATH] <command>`
- `fetch NAME [--max-rows N]` — download DialectalArabicMMLU into the registry
- `ingest NAME items.jsonl` — register a JSONL item set
- `audit NAME` — leakage/bias audit (JSON)
- `allocate NAME --budget B [--method dhabt|uniform|neyman]`
- `evaluate NAME [--adapter longest|first|keyword|keyword-plain|recorded]
  [--predictions preds.json] [--allow-missing-predictions] [--report-ar]` —
  recorded predictions are keyed `domain|qid|dialect`; ambiguous legacy
  `qid|dialect`/`qid` keys, missing predictions (unless explicitly allowed,
  then defaulted to choice 0 and counted), and non-integer/out-of-range
  values are refused with exit code 3
- `serve [--host H] [--port P]` — API + Arabic console
- `worker` — process queued jobs; `datasets`, `runs` — list registry/runs
