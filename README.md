# Evidence-Grounded Campaign Decision Agent

A deterministic Python campaign planner that turns dated delivery and outcome evidence into auditable budget recommendations. Developed against the HackerRank Orchestrate December 2026 challenge as an independent engineering project.

## Quick start

Python 3.10+; no third-party runtime dependencies.

```bash
python -m unittest discover -s tests -v
```

For a dataset-backed run, obtain the upstream challenge dataset and place its `dataset/` directory at the repository root, then run:

```bash
make validate
```

See `DATASET_NOTICE.md` before redistributing challenge materials. The dataset and creative media are intentionally not bundled in this repository.

## Decision capabilities

- Cutoff-aware retrieval of delivery, outcome, secondary-metric, comparison, and dated spend-limit evidence.
- Evidence states that distinguish confirmed, pending, partial-window, and unavailable outcomes.
- Objective-aware ranking for cost per outcome, confirmed outcome volume, and net contribution.
- Dated per-unit contribution terms, incentive adjustments, and full-budget reservation projections using signed finance terms.
- Per-placement, shared-ad, and scope spend caps; full-budget alternatives are indivisible and at most one can be funded.
- Completed A/B evidence summaries, controlled one-variable creative test proposals, and video-segment CTA signals.
- Structured evidence references and a deterministic CSV output contract.

## Repository map

- `code/agent.py` — planning and decision logic
- `code/tools.py` — SQLite evidence access
- `code/evaluation/main.py` — output, evidence, budget, and spend-constraint audit
- `tests/` — focused decision-helper regression tests
- `.github/workflows/validate.yml` — Python 3.10–3.12 CI

See `ARCHITECTURE.md` and `VALIDATION.md` for design and validation boundaries. A historical full-dataset development run reported 500/500 case checks and 37/37 worked-sample allocation matches. That historical result is not a GitHub Actions result; reproduce the current source against the separately obtained dataset with `make validate`.

The MIT license applies only to original solution code. Upstream challenge datasets, specifications, media, and trademarks remain subject to their own terms.