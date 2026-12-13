# Evidence-Grounded Campaign Decision Agent

A deterministic Python campaign budget planner using dated performance evidence, secondary-metric guardrails, and spend constraints. Developed against the HackerRank Orchestrate December 2026 challenge as an independent engineering project.

## Quick start

Python 3.10+; no third-party runtime dependencies.

```bash
python -m unittest discover -s tests -v
```

For a dataset-backed run, obtain the upstream challenge dataset and place its `dataset/` directory at the repository root, then run `make validate`. See `DATASET_NOTICE.md` before redistributing challenge materials.

## Components

- `code/agent.py` — deterministic planning engine
- `code/tools.py` — SQLite evidence access
- `code/evaluation/main.py` — basic output contract and budget audit
- `tests/` — focused unit tests
- `.github/workflows/validate.yml` — Python 3.10–3.12 CI

See `ARCHITECTURE.md` and `VALIDATION.md` for design, validation scope, and known limitations. The current public implementation is a cleaned baseline and does not yet reproduce every specialized decision path from the full development version. The historical 500/500 full-dataset result belongs to that earlier implementation and is not claimed as a test result for this repository's current commit.

The MIT license applies only to original solution code. Upstream challenge datasets, specifications, media, and trademarks remain subject to their own terms.