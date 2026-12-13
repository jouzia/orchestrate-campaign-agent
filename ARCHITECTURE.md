# Architecture and decision flow

The campaign planner is deterministic and offline; it does not call an LLM or external service.

1. `code/main.py` loads scored requests and opens eight SQLite evidence stores through `EvidenceStore`.
2. `EvidenceStore` retrieves records eligible by each request's `as_of` cutoff. Dated ad-limit records are ordered newest-first by effective and reported dates.
3. `agent.plan()` computes outcome and secondary-metric status for each campaign-ad/scope pair, records evidence references, checks eligibility and spend caps, ranks candidates, and produces a structured plan.
4. `agent.run()` writes one result per case to the eight-column `output.csv` contract and emits local scored traces.
5. `code/evaluation/main.py` audits coverage, JSON shape, budget reconciliation, campaign/scope eligibility, evidence status, secondary guardrails, dated/shared caps, full-budget reservation logic, and worked-example regression.

## Semantics
- Missing or unsettled outcomes are not treated as zero confirmed outcomes.
- Secondary guardrails must be confirmed and pass before a placement is fundable.
- Cost-per-outcome is minimized; confirmed outcomes and positive net contribution are maximized.
- Full-budget reservation alternatives are mutually exclusive and funded only when projected net contribution is positive and the secondary guardrail passes.
- Video CTA response is an engagement signal, not proof of conversion.
- Key claims should be traceable through `evidence_refs_json` to source record identifiers.

## Validation boundary
The evaluator provides deterministic consistency checks over supplied challenge data. Passing does not establish causal lift, forecast calibration, legal compliance, or correctness of every natural-language recommendation.