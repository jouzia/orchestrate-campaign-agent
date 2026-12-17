# Architecture and decision flow

The planner is a deterministic offline Python application. It uses the Python standard library and does not call an LLM or external service.

## Data flow

1. `code/main.py` reads the scored requests from `dataset/marketing_requests.csv`.
2. `EvidenceStore` opens the SQLite evidence stores and filters delivery, outcome, secondary-metric, comparison, and dated-limit records by each request's `as_of` cutoff.
3. `agent.plan()` aggregates evidence for each campaign-ad/scope pair, preserves incomplete evidence states, evaluates the requested primary objective and secondary guardrail, and constructs candidate placements.
4. Candidate ranking and allocation apply the remaining campaign budget, scope limits, dated ad limits, and any explicit shared-ad cap. Full-budget reservation alternatives are treated as indivisible bookings.
5. The planner summarizes completed A/B comparisons, may propose a controlled single-variable creative test, and treats video-segment CTA response as an engagement cue only.
6. `agent.run()` writes the eight-column `output.csv` contract.
7. `code/evaluation/main.py` audits case coverage, JSON structure, evidence eligibility, objective ordering, budget reconciliation, and spend constraints.

## Evidence semantics

- A missing or unsettled outcome is not converted into a confirmed zero.
- Pending outcome evidence takes precedence over partial evidence; incomplete windows are distinguished from unavailable evidence.
- A placement is fundable only when the scope is eligible, qualifying outcomes are confirmed, and the secondary metric is confirmed and passes the requested operator/threshold.
- Cost-per-outcome is minimized; confirmed outcome volume and positive net contribution are maximized.
- Signed per-unit contribution terms are used only when their effective date is no later than the decision cutoff. Incentives are deducted unless the terms explicitly state that credits are already included.
- Full-budget reservations use whole-outcome projections from historical delivery and signed finance terms; at most one full-budget alternative can be funded.
- Evidence references retain source record identifiers to support auditability.

## Validation boundary

The evaluator checks deterministic data and contract constraints. It is not a causal-lift evaluation, forecast-calibration study, legal-compliance review, or independent adjudication of every natural-language interpretation. Full challenge reproduction requires separately obtaining the upstream dataset.