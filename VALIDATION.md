# Validation record

The complete challenge dataset was available in the development workspace but is intentionally excluded from this public source distribution. The following checks were run after correcting dated ad-limit ordering.

## Full challenge run

```text
Wrote 500 plans to output.csv
coverage=True; passed=500/500; sample_agreement=37/37
```

The evaluator checks case coverage, JSON shape, budget reconciliation, scope eligibility and caps, campaign-ad identity, confirmed primary evidence, secondary guardrails, dated ad caps, shared caps, full-budget reservation constraints, and agreement with the 37 supplied worked examples.

## Public unit suite

```text
Ran 4 tests
OK
```

The tests cover contribution-term parsing, Unicode-safe JSON serialization, missing-term handling, and latest-effective-date ordering. CI repeats them on Python 3.9–3.12.

## Interpretation
These are deterministic software and data-contract checks. They do not establish causal campaign lift, forecast accuracy, legal compliance, or correctness of every creative recommendation. Reproduction requires separately obtaining the upstream dataset.