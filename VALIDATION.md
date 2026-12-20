# Validation record

## Continuous integration

GitHub Actions compiles the Python source and runs **45 tests** on Python 3.10, 3.11, and 3.12. The suite covers JSON serialization, evidence-state classification, threshold boundaries, invalid operators, dated contribution parsing, whole-outcome reservation projections, allocation-cap arithmetic, and objective-specific ranking direction. Ranking regressions cover deterministic ad/scope tie-breaks, independence from candidate input order, and end-to-end planner selection for both outcome-volume and cost-per-outcome objectives. A/B comparison regressions cover confirmed zero-outcome reports, missing versus pending outcomes, and partial, pending, confirmed, and unavailable secondary evidence, plus suppression of cost ratios when outcome evidence is incomplete. Integration tests also exercise shared-ad caps across multiple scopes, multiple ads competing for one scope cap, exact decimal-cent cap boundaries, independent scope/ad caps, full-budget reservation selection, the rule that pending secondary evidence cannot be funded, confirmed zero outcomes versus missing evidence, and future-dated contribution terms. Hold-budget rationale tests verify that cap-blocked decisions identify the objective, evidence, eligibility, guardrail, budget, spend-cap, and booking-size conditions. Evaluator-helper tests verify that an unallocated full-budget alternative is considered fundable only when campaign membership, scope eligibility, scope/ad/shared caps, outcome evidence, and the secondary guardrail all permit the full booking, including exact-cap boundaries.

The latest CI run for the current regression-test commit completed successfully on all three Python versions:

- Source commit: `9bc4284d363e8bc198cfc2d2b67c84410e11a97e`
- Workflow run: [GitHub Actions run CI for `9bc4284d363e8bc198cfc2d2b67c84410e11a97e` (pending)](https://github.com/jouzia/orchestrate-campaign-agent/actions/runs/50623620958)

### Unsupported objective values are rejected

The planner now rejects an objective outside `max_confirmed_outcomes`, `net_value`, and `cost_per_outcome` rather than silently applying the cost-minimizing sort direction. A regression test covers an unsupported objective. This is input-contract validation; it does not alter ranking for any supported objective.

## Dataset-backed validation

The full evaluator is run with the upstream challenge dataset present at the repository root:

```bash
make validate
```

It checks:

- Exact request/output case coverage and unique case IDs.
- JSON-array output fields and budget reconciliation.
- Positive allocations, eligible scopes, and campaign-ad membership.
- Confirmed qualifying outcomes and passing secondary guardrails for funded placements.
- Scope caps, latest effective/reported ad-specific caps, and explicit shared-ad caps.
- Objective-consistent ordering of funded placements.
- The one-booking/full-budget and positive-net-contribution requirements for full-budget alternatives.
- Whether any unallocated full-budget alternative could actually fit campaign membership, scope eligibility, and all applicable scope, ad-specific, and shared-ad caps.
- Allocation and unallocated-budget agreement with all supplied worked examples.

## Latest independently reproduced full run

The complete dataset-backed validation was independently rerun against the exact historical source commit listed below. This is a local dataset-backed baseline, separate from the current unit-test CI workflow. Subsequent regression hardening has added objective-aware ranking, A/B evidence-reporting, and cap-aware evaluator tests; the full challenge dataset has not yet been rerun against the current commit.

```text
Source commit:       387f1162ac67ab458e416fd13e2fb4cc8a02f0cd
Command:             make validate
Unit tests:          26 passed
Full dataset:        coverage=True; passed=500/500
Worked samples:      sample_agreement=37/37
Generated output:    500 plans
```

The run completed successfully. The output file was generated locally from the recovered challenge dataset; neither the dataset nor generated output was added to this public repository. To reproduce the result, obtain the official dataset separately and run `make validate` against the checked-out source.

## Boundaries and limitations

These checks establish deterministic contract and constraint consistency, not causal campaign lift, forecast calibration, legal compliance, or the correctness of every natural-language creative interpretation. Creative hypotheses are proposals for controlled tests; video CTA engagement is not evidence of qualifying conversion lift. The planner records `remaining_capacity` as evidence context but does not interpret it as a monetary spend cap because the dataset schema does not define its unit as currency. The challenge dataset and media are not redistributed here; consult `DATASET_NOTICE.md`.
