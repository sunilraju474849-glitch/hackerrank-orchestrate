# HackerRank Orchestrate — December 2026

This repository contains a deterministic, evidence-first baseline for the December 2026 “Are the Campaigns Working?” challenge.

## Input setup
Extract the supplied `hackerrank-orchestrate-december26-main.zip` so this repository contains the challenge `dataset/` directory (CSV, campaign briefs, and SQLite databases). The large media directory is not required by the current baseline. Do not commit credentials or private API keys.

## Run
Requires Python 3.10+; no third-party packages.

```bash
python code/main.py
python code/evaluation/main.py
```

The first command generates `output.csv` at the repository root. The second writes per-case contract verdicts to `code/evaluation/evaluation.md`.

## Method
- Uses only eligible scopes and deliveries on or before each request's `as_of` cutoff.
- Joins deliveries to outcome reports by `delivery_id` and the request's exact `success_event`.
- Excludes outcome reports not settled by the cutoff.
- Uses secondary numerator/denominator reports only when published and settled by the cutoff; pending or missing results do not pass the safety limit.
- Applies scope and ad-specific spend/capacity limits where present.
- Ranks eligible candidates by cost per outcome, net value per dollar, or confirmed outcome volume.
- Preserves unsupported budget as unallocated and emits evidence source IDs.

## Known limitations
This is a deterministic baseline, not a fully validated final submission. The 500 requests include scenario-specific requirements such as stress tests, cross-market aggregation, pending-variant comparisons, booking order, custom contribution terms, and creative inspection. Those require additional specialized logic and human review. The current evaluator checks output coverage, JSON validity, allocation structure, and budget reconciliation; it does not prove every semantic decision correct. The baseline does not inspect media pixels or infer creative causality.

## Reproducibility
No LLM/API calls are made. Model calls, tokens, and model cost are zero. Results depend on the exact challenge release dataset.
