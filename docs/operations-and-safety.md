# Operations and safety
- Self-host with Compose; set `LAHJAFAIR_TOKEN`; back up the SQLite volume.
- Private prompts/items never leave the host; model API keys are caller-env
  only and never stored or logged.
- Audit log records dataset/run actions; dataset fingerprints detect drift.
- Gate decisions are advisory: a human approves releases. The gate reports
  its α and items spent with every decision.
- Failure behaviour: unknown dialect/adapter and under-floor budgets fail
  loudly; worker jobs record failures instead of dropping them.
- Runbook: `/health` for liveness, `/metrics` for run counts; restart api
  and worker independently; jobs are claimed atomically from SQLite.
