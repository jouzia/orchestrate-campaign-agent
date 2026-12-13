# Implementation

`agent.py` contains the deterministic decision logic. `tools.py` exposes SQLite evidence queries. `main.py` generates the root `output.csv`. `evaluation/main.py` checks the output contract and campaign constraints.

The runtime uses only the Python standard library. Full generation/evaluation expects the upstream challenge `dataset/` directory at the repository root; see the root `DATASET_NOTICE.md`.