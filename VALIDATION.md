# Validation record

## Continuous integration

GitHub Actions compiles the Python source and runs **26 tests** on Python 3.10, 3.11, and 3.12. The suite covers JSON serialization, evidence-state classification, threshold boundaries, invalid operators, dated contribution parsing, whole-outcome reservation projections, and allocation-cap arithmetic. Integration tests exercise shared-ad caps, independent scope/ad caps, full-budget reservation selection, and the rule that pending secondary evidence cannot be funded, and confirmed zero outcomes are not confused with missing evidence, and future-dated contribution terms are not used.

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

## Historical full-run baseline

The recovered full development implementation was executed locally against the complete challenge dataset and reported:

```text
coverage=True; passed=500/500; sample_agreement=37/37
```

This result documents the earlier complete development run and its matching evaluator. It is not a CI result and should not be represented as proof that every later refactor has independently reproduced the same score. Run `make validate` against the upstream dataset to verify the checked-out commit.

## Boundaries and limitations

These checks establish deterministic contract and constraint consistency, not causal campaign lift, forecast calibration, legal compliance, or the correctness of every natural-language creative interpretation. Creative hypotheses are proposals for controlled tests; video CTA engagement is not evidence of qualifying conversion lift. The challenge dataset and media are not redistributed here; consult `DATASET_NOTICE.md`.