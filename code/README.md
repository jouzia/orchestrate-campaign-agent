# Implementation

`agent.py` contains the deterministic decision logic: evidence-state handling, objective ranking, signed net-contribution calculations, full-budget reservation projections, shared and per-placement caps, A/B summaries, and creative test proposals. `tools.py` exposes cutoff-aware SQLite evidence queries. `main.py` generates the root `output.csv`. `evaluation/main.py` audits the output contract, evidence eligibility, budget reconciliation, and allocation constraints.

The runtime uses only the Python standard library. Full generation and evaluation expect the upstream challenge `dataset/` directory at the repository root; see the root `DATASET_NOTICE.md`.