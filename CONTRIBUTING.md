# Contributing

Thanks for helping improve the campaign decision agent.

## Setup
- Python 3.9 or newer.
- No third-party Python runtime dependencies.
- The upstream dataset is optional for unit tests and required for full-run validation.

## Validation
Run `make test`. For decision-logic changes, obtain the official challenge data as described in `DATASET_NOTICE.md` and run `make validate`.

Preserve exact request coverage, JSON output shape, budget reconciliation, evidence cutoff behavior, eligibility constraints, and worked-example regression. Include evaluator results for material decision changes.

## Data handling
Do not alter source challenge inputs to make tests pass. Do not commit credentials, private session exports, unlicensed media, or unrelated user data. The MIT license covers only original solution code.