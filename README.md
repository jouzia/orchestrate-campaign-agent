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
- `code/evaluation/evaluation_helpers.py` — independent full-budget fundability checks
- `tests/` — unit and end-to-end planner regression tests
- `.github/workflows/validate.yml` — Python 3.10–3.12 CI

The latest documented full-dataset run independently reproduced **500/500 case checks** and **37/37 worked-sample allocation matches** against the historical source commit `387f1162ac67ab458e416fd13e2fb4cc8a02f0cd`. The current 43-test suite passed GitHub Actions on Python 3.10, 3.11, and 3.12 at commit `7f227d47a36fd062ca59b81bef49d1dbe59098f2` ([workflow run 50623521790](https://github.com/jouzia/orchestrate-campaign-agent/actions/runs/50623521790)); the dataset-backed baseline has not yet been rerun against the current commit. See [VALIDATION.md](VALIDATION.md) for the exact scope and limitations, and [AUDIT.md](AUDIT.md) for reviewed edge cases and follow-up hardening items. The challenge dataset is not included, so a fresh dataset-backed run requires obtaining it separately.

The MIT license applies only to original solution code. Upstream challenge datasets, specifications, media, and trademarks remain subject to their own terms.
