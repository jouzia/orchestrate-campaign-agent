# Technical audit: allocation and evidence edge cases

**Reviewed branch:** `main`  
**Reviewed source:** `43febb2a0a1a0d376f23e209d835eec22f66a7df`  
**Scope:** evidence selection, ranking, allocation constraints, comparison summaries, and evaluator coverage.  
**Dataset inspection:** the supplied HackerRank December 2026 SQLite dataset, kept outside this repository.

## Executive result

No planner allocation defect was demonstrated by the independently reproduced historical 500-case dataset run (500/500 cases and 37/37 worked samples) or by the current 44-test CI suite. A false-positive condition in the evaluator's full-budget no-allocation check was identified and corrected. The full dataset result remains tied to its historical source commit; it has not been rerun against the current source. A follow-up inspection of the actual SQLite schemas and records narrowed two findings from possible edge cases to **unobserved in the supplied dataset**:

- Same-day duplicate outcome/secondary reports for the same delivery and metric are prevented by database uniqueness constraints.
- No ad-limit record in the supplied dataset has a NULL monetary cap, so the capacity-only/newer-NULL-cap scenario does not occur.

The query patterns could still encounter different upstream databases or future schema versions. The implementation was not changed without evidence that those cases are part of the input contract.

## Findings and dataset verification

### 1. Same-day report ties — not representable under the supplied schema

**Location:** `code/tools.py`, `EvidenceStore.latest()`.

The query orders matching reports by `reported_on DESC` and takes one row without a secondary sort key. However, the supplied schemas enforce:

- `outcome_reports`: `UNIQUE(delivery_id, event, reported_on)`
- `secondary_reports`: `UNIQUE(delivery_id, metric, reported_on)`

A grouped duplicate check on the supplied database found **zero** duplicate key groups in both tables. Therefore, two records for the same delivery, same measure, and same report date cannot coexist in this dataset. The missing tie-breaker is not an observed ambiguity for the current input.

**Decision:** no query change. If a future source drops these uniqueness constraints, define a conflict policy or use a documented sequence/version field; do not infer recency from report IDs.

### 2. Nullable monetary spend-cap rows — schema permits them, supplied data does not use them

**Locations:** `code/tools.py`, `EvidenceStore.limits()`; `code/agent.py`, candidate cap selection; `code/evaluation/main.py`, ad-cap audit.

The `ad_limits` schema allows `max_spend_usd` to be NULL when another limit field is populated. The supplied database contains **792** ad-limit rows:

- **792/792** have a non-NULL `max_spend_usd`.
- **0** are capacity-only rows with a NULL monetary cap.
- **18** rows contain both a monetary cap and a remaining-capacity value; the other **774** contain a monetary cap only.
- There are **194** repeated `(scope_id, ad_id)` histories, but **zero** duplicate `(scope_id, ad_id, effective_on, reported_on)` ordering-key groups.

Thus the proposed “newer NULL cap hides an older monetary cap” case does not occur in the supplied dataset. The planner and evaluator select the latest eligible row using `effective_on DESC, reported_on DESC`; the supplied histories do not establish what a NULL monetary cap should mean in a different dataset.

**Decision:** no planner/evaluator change. If a future dataset includes NULL monetary caps, the source contract must specify whether NULL means “no cap,” “unchanged,” or “not specified” before selecting a carry-forward or replacement rule. Any resulting behavior change must be made consistently in planner and evaluator.

### 3. A/B comparison summaries preserve outcome and secondary-evidence states

**Location:** `code/agent.py`, completed comparison aggregation.

**Resolved:** each arm classifies outcome evidence as `confirmed`, `pending`, `partial_window`, or `unavailable`. The classifier now counts confirmed reports rather than summing outcome values, so a confirmed zero-outcome report remains valid evidence; when it is paired with a missing report, the arm is correctly marked `partial_window`.

Secondary guardrail evidence is classified independently and exposed through a `secondary_statuses` map. Partial, pending, and unavailable secondary evidence is no longer rendered as though the available denominator represented a complete confirmed rate. Finding text labels the status and available denominator. Cost-per-outcome ratios are shown only for arms with confirmed outcome evidence; incomplete outcome windows are explicitly marked as unsuitable for a confirmed ratio.

Regression tests cover missing versus pending outcomes, confirmed zero outcomes combined with missing reports, and partial, pending, confirmed, and unavailable secondary evidence.

**Scope:** this changes comparison reporting only. It does not change candidate eligibility, ranking, spend caps, or allocation amounts.

### 4. Allocation boundary combinations

The integration tests cover a shared cap, a full-budget booking, independent ad/scope caps, partial outcome evidence, missing-versus-pending A/B outcomes, future-dated terms, incentive wording, pending secondary evidence, a shared cap spanning multiple scopes, multiple ads competing for one scope cap, and exact decimal-cent boundaries. The first three allocation-boundary gaps identified in the earlier audit are now covered. Remaining tests should target same-day duplicate reports only if a supported input schema can actually contain them, and newer NULL monetary caps only after NULL/carry-forward semantics are specified.

### 5. Objective ranking is explicit and deterministic

**Location:** `code/agent.py`, `rank_candidates()` and candidate allocation.

**Resolved:** candidate ordering is now centralized in a pure helper. `max_confirmed_outcomes` and `net_value` rank larger scores first; `cost_per_outcome` ranks smaller scores first. Equal scores use stable lexical tie-breaks by ad ID and then scope ID. This makes the selected order independent of the order in which evidence rows happen to be returned.

Regression coverage verifies all three objective directions, equal-score tie-breaks, invariance under reversed candidate input, and end-to-end planner selection where the outcome-volume and cost-per-outcome objectives prefer different ads.

**Scope:** this establishes deterministic objective application, not causal lift, forecast quality, or that a historical score predicts future campaign performance. The full challenge dataset has not yet been rerun against this ranking refactor.

### 6. Full-budget evaluator checks now account for actual fundability

**Location:** `code/evaluation/main.py` and `code/evaluation/evaluation_helpers.py`.

**Resolved:** the previous no-allocation check treated any positive confirmed metric with a passing secondary guardrail as a fundable full-budget alternative. It did not verify whether the scope was eligible, whether scope/ad/shared caps could cover the full booking, or whether the ad belonged to the requested campaign. This could incorrectly fail an otherwise valid run when every positive alternative was blocked by a real constraint.

The evaluator now raises the “left budget unallocated” error only when at least one alternative has confirmed positive net contribution, qualifying outcomes, a passing secondary guardrail, campaign-ad membership, an eligible scope, and enough capacity under the scope, latest ad-specific, and shared-ad caps. Shared-cap parsing is centralized and applies the same cutoff-date rule as the planner.

Pure-helper regression tests cover a fundable candidate, ineligible scopes, scope and ad caps, shared-cap membership, campaign-ad membership, invalid evidence/guardrails, exact full-budget cap boundaries, and future-dated shared-cap terms.

**Scope:** this corrects independent validation logic; it does not change planner allocation decisions. The full challenge dataset has not yet been rerun against the current evaluator.

### 7. Hold-budget rationales now identify the relevant constraint classes

**Location:** `code/agent.py`, final rationale construction.

**Resolved:** the previous no-allocation rationale said that no placement had both confirmed outcomes and a passing secondary guardrail. That was incomplete when valid evidence existed but eligibility, available budget, objective value, or spend caps prevented funding. The revised rationale identifies the requested objective, evidence, eligibility, secondary guardrail, available budget, applicable spend caps, and requested booking size as the conditions that must all be satisfied.

An integration regression test uses confirmed outcomes and a passing guardrail with a zero ad cap, verifies that no allocation is made, and checks that the hold-budget rationale explicitly identifies spend-cap and booking-size constraints.

**Scope:** this improves explanation text only; it does not change candidate selection or allocation amounts.

## Verified baseline

- GitHub Actions passed the current 42-test suite across Python 3.10, 3.11, and 3.12 at source commit `43febb2a0a1a0d376f23e209d835eec22f66a7df` (workflow run [50623620958](https://github.com/jouzia/orchestrate-campaign-agent/actions/runs/50623620958)).
- Historical full dataset run on source commit `387f1162ac67ab458e416fd13e2fb4cc8a02f0cd`: 26 unit tests passed; 500/500 cases passed; 37/37 worked-sample allocations matched. This dataset-backed result has not been reproduced against the current source.
- The dataset-backed inspection in this follow-up confirmed the report uniqueness constraints and the ad-limit row distributions stated above.
- The full dataset run and database inspection were local; the challenge dataset is not included in this repository.

## Audit decision

**No planner allocation-cap or eligibility rules changed.** The ranking refactor makes the existing score direction and lexical tie-break behavior explicit; it preserves the prior tuple-sort ordering. The evaluator's full-budget assertion is now cap-aware and avoids false positives when no complete booking can fit. The two data-selection concerns were not present in the supplied dataset. A/B reporting hardening does not change funding decisions.
