# Prior art and market
**Problem scale.** 400M+ Arabic speakers; Arabic is ~0.6–1% of web content
while its speakers are ~5% of web users (W3Techs/ESCWA figures reported
2026). Dialect performance gaps are measured, not anecdotal: 19 models
average 62.8% English → 51.9% MSA → 45.0% Moroccan on DialectalArabicMMLU.
**Incumbents.** Benchmarks (ArabicMMLU, HELM Arabic, Open Arabic LLM
Leaderboard, DialectalArabicMMLU) publish scores but do not allocate a
team's private eval budget or gate its releases. Eval platforms (LangSmith
$39/seat/mo, Braintrust $249/mo, Langfuse self-host) trace and score, with
no dialect-fair allocation or Arabic-first console in their documented
offerings. Lahja (2026) does per-language regression testing with LLM
judges — closest neighbour; LahjaFair differs by budget allocation,
sequential stopping, leakage audit and self-hosted platform shape.
**Payer.** Arab AI product teams, sovereign-model programmes, banks and
government services shipping Arabic chat/voice: they already pay per-seat
eval tooling and per-item human rating. Pricing model (not yet sold):
self-host free core; paid support/hosted console per team, benchmarked
against $39/seat and $249/mo incumbents. No revenue is claimed.
**Wedge.** Run beside existing tracing: import recorded predictions, get
per-dialect gate + allocation plan in minutes, Arabic report for stakeholders.
