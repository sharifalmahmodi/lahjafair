# CLI reference
`lahjafair [--db PATH] <command>`
- `fetch NAME [--max-rows N]` — download DialectalArabicMMLU into the registry
- `ingest NAME items.jsonl` — register a JSONL item set
- `audit NAME` — leakage/bias audit (JSON)
- `allocate NAME --budget B [--method dhabt|uniform|neyman]`
- `evaluate NAME [--adapter longest|first|keyword|keyword-plain|recorded]
  [--predictions preds.json] [--report-ar]`
- `serve [--host H] [--port P]` — API + Arabic console
- `worker` — process queued jobs; `datasets`, `runs` — list registry/runs
