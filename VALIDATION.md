# Validation record

## Continuous integration

GitHub Actions compiles the Python source and runs **26 tests** on Python 3.10, 3.11, and 3.12. The suite covers JSON serialization, evidence-state classification, threshold boundaries, invalid operators, dated contribution parsing, whole-outcome reservation projections, and allocation-cap arithmetic. Integration tests exercise shared-ad caps, independent scope/ad caps, full-budget reservation selection, the rule that pending secondary evidence cannot be funded, confirmed zero outcomes versus missing evidence, and future-dated contribution terms.

The latest CI run for the validated source commit completed successfully on all three Python versions:

- Source commit: `387f1162ac67ab458e416fd13e2fb4cc8a02f0cd`
- Workflow run: [GitHub Actions run 49313900290](https://github.com/jouzia/orchestrate-campaign-agent/actions/runs/49313900290)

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
- Allocation and unallocated-budget agreement with all supplied worked examples.

## Latest independently reproduced full run

The complete dataset-backed validation was independently rerun against the exact source commit listed below. This is a local dataset-backed result, separate from the unit-test CI workflow.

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
