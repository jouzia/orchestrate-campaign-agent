# Validation record

## Current public repository

The current public implementation has nine focused unit tests covering JSON serialization, threshold boundary semantics, invalid operators, and evidence-status classification. GitHub Actions compiles the Python sources and runs the suite on Python 3.10, 3.11, and 3.12.

The dataset-backed evaluator checks case coverage, JSON-array fields, and budget reconciliation. It is intentionally a basic contract check, not the full original challenge evaluator.

## Historical development result

An earlier development implementation was run against the complete challenge dataset and reported:

```text
coverage=True; passed=500/500; sample_agreement=37/37
```

That result belongs to the earlier full challenge implementation and its evaluator. It has not been reproduced against the current public repository commit and must not be interpreted as a CI result for this source tree.

## Known limitations

- The public evaluator does not reproduce all original challenge-specific semantic checks.
- The public planner does not yet implement every specialized decision path from the full development version (including all signed-contribution and full-budget reservation scenarios).
- Creative recommendations are limited to observed video-segment engagement signals; they do not establish conversion lift.
- Full reproduction requires separately obtaining the upstream dataset.

These are deterministic software and data-contract checks. They do not establish causal campaign lift, forecast accuracy, legal compliance, or correctness of every natural-language recommendation.
