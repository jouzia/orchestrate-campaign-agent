# Evidence-Grounded Campaign Decision Agent

A deterministic Python campaign budget planner that converts dated performance evidence into auditable budget-allocation plans, applies secondary-metric guardrails and spend limits, and records evidence references.

Developed against the HackerRank Orchestrate — December 2026 challenge. This is an independent engineering project, not an official HackerRank solution or a claim that a challenge submission was accepted.

## Features

- As-of date filtering for delivery, outcome, secondary-metric, comparison, and limit evidence.
- Explicit confirmed, pending, partial, and unavailable evidence states.
- Cost-per-outcome, confirmed-outcome, and net-value objectives.
- Scope, ad-level, shared, and dated reservation constraints.
- Effective-dated signed contribution terms and full-budget reservation projections.
- Structured evidence references and auditable decision metrics.
- Offline Python standard-library runtime; no LLM, API key, or external service.

## Quick start

Python 3.9+; no third-party runtime dependencies.

```bash
python -m unittest discover -s tests -v
```

For the complete scored run, obtain the upstream challenge dataset and place its `dataset/` directory at the repository root, then run `make validate`. See `DATASET_NOTICE.md` before redistributing any challenge materials.

## Validation record

The complete local challenge-data consistency run reported `coverage=True; passed=500/500; sample_agreement=37/37`. The fast public suite contains four unit tests. These are deterministic contract and regression checks, not causal validation, forecast guarantees, or independent adjudication of every natural-language interpretation. The source dataset and generated scored traces are excluded from this public repository.

## Repository map

- `code/agent.py` — decision logic and plan generation
- `code/tools.py` — SQLite evidence access
- `code/evaluation/main.py` — output contract and constraint audit
- `tests/` — focused regression tests
- `.github/workflows/validate.yml` — Python 3.9–3.12 CI
- `ARCHITECTURE.md`, `VALIDATION.md`, `DATASET_NOTICE.md` — design, test evidence, and data provenance

## License

MIT applies only to original solution code authored for this project. Upstream challenge datasets, specifications, third-party media, and trademarks remain subject to their own terms.