# Architecture and decision flow

The public planner is a deterministic offline Python application. It does not call an LLM or external service.

## Data flow

1. `code/main.py` reads scored requests from `dataset/marketing_requests.csv`.
2. `EvidenceStore` opens the eight SQLite evidence stores and filters delivery, outcome, secondary-metric, comparison, and dated limit records by each request's `as_of` cutoff.
3. `agent.plan()` aggregates outcome and secondary-metric evidence for each campaign-ad/scope pair, evaluates eligibility and spend caps, ranks eligible candidates against the requested objective, and builds a structured plan.
4. `agent.run()` writes one result per case to the eight-column `output.csv` contract.
5. `code/evaluation/main.py` checks case coverage, JSON-array fields, and budget reconciliation.

## Evidence semantics

- A missing or unsettled outcome is not treated as a confirmed zero.
- A placement is fundable only when outcome evidence is confirmed, the scope is eligible, and the secondary metric is confirmed and passes its requested operator/limit.
- Cost-per-outcome is minimized; confirmed outcomes and net value are ranked in descending order.
- Evidence references retain source record identifiers to support auditability.
- Video CTA response is treated as an engagement signal, not proof of conversion.

## Validation boundary

The public evaluator checks output structure and budget reconciliation. It is not a causal-lift evaluation, forecast-calibration study, legal-compliance review, or independent adjudication of every natural-language interpretation. Full challenge reproduction requires separately obtaining the upstream dataset.
