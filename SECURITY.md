# Security
- The API token is read from `LAHJAFAIR_TOKEN`; never commit it.
- Model API keys are passed by the caller via environment and never stored.
- Evaluation items may contain private prompts: self-host, restrict the
  console, and treat the SQLite file as sensitive.
- Report vulnerabilities privately to the maintainer via GitHub.
