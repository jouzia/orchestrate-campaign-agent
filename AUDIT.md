# Technical audit: allocation and evidence edge cases

**Reviewed branch:** `main`  
**Reviewed source:** `8c4fb46294e5f92867fea05bf5258ded9269e282`  
**Scope:** evidence selection, ranking, allocation constraints, comparison summaries, and evaluator coverage.  
**Dataset inspection:** the supplied HackerRank December 2026 SQLite dataset, kept outside this repository.

## Executive result

No allocation defect was demonstrated by the existing 26-test suite or the independently reproduced 500-case dataset run (500/500 cases and 37/37 worked samples). A follow-up inspection of the actual SQLite schemas and records narrowed two findings from possible edge cases to **unobserved in the supplied dataset**:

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

### 3. A/B comparison summaries collapse missing and pending outcomes

**Location:** `code/agent.py`, completed comparison aggregation.

For each test arm, an absent outcome row or an outcome with a NULL count sets one boolean. The displayed label is then `pending/partial`, so unavailable evidence and unsettled evidence are conflated.

**Risk:** comparison summaries can overstate that evidence is merely pending when the source record is actually missing or unavailable. This does not currently make a placement fundable; the primary allocation path uses separate evidence-state logic.

**Recommended action:** reuse the confirmed/pending/partial/unavailable classification for each arm and include the state in structured comparison output.

### 4. Regression coverage should include boundary combinations

The existing integration tests cover a shared cap, a full-budget booking, independent ad/scope caps, partial outcome evidence, future-dated terms, incentive wording, and pending secondary evidence. Add targeted tests if the relevant input semantics are adopted or generalized:

- Missing versus unsettled outcome evidence in an A/B arm.
- One shared-ad cap spanning multiple scopes.
- Multiple allocations competing for one scope cap and one shared cap.
- Decimal-cent rounding at a cap boundary.
- Same-day duplicate reports only if a supported input schema can actually contain them.
- Newer NULL monetary caps only after the NULL/carry-forward semantics are specified.

## Verified baseline

- GitHub Actions passed the 26-test suite across Python 3.10, 3.11, and 3.12 on the reviewed documentation commits.
- Full dataset run on source commit `387f1162ac67ab458e416fd13e2fb4cc8a02f0cd`: 500/500 cases passed; 37/37 worked-sample allocations matched.
- The dataset-backed inspection in this follow-up confirmed the report uniqueness constraints and the ad-limit row distributions stated above.
- The full dataset run and database inspection were local; the challenge dataset is not included in this repository.

## Audit decision

**No production allocation logic changed.** The two data-selection concerns were not present in the supplied dataset, and the A/B summary issue is a reporting-state distinction rather than a demonstrated funding error. Avoiding speculative changes preserves the validated allocation behavior. The A/B state distinction remains the clearest contained hardening opportunity.
