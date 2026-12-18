# Technical audit: allocation and evidence edge cases

**Reviewed branch:** `main`  
**Reviewed source:** `35b7a90933ba45d6d993cfa120fa46db8e728cee`  
**Scope:** evidence selection, ranking, allocation constraints, comparison summaries, and evaluator coverage.

## Executive result

No allocation defect was demonstrated by the existing 26-test suite or the independently reproduced 500-case dataset run (500/500 cases and 37/37 worked samples). The review did identify several edge cases whose intended semantics should be made explicit before changing planner behavior. These are recorded as hardening items, not as confirmed failures in the supplied dataset.

## Findings

### 1. Same-day report ties have no deterministic tie-breaker

**Locations:** `code/tools.py`, `EvidenceStore.latest()`; outcome and secondary report lookups.

The query orders matching reports by `reported_on DESC` and then takes one row. If two reports for the same delivery and metric have the same report date, SQLite may return either row because no secondary ordering is specified.

**Risk:** repeated runs or different SQLite query plans could select different values when duplicate same-day reports exist.

**Recommended action:** inspect the upstream report schema and actual duplicate groups. If a reliable sequence/version field exists, use it as the tie-breaker. If not, define a conservative conflict policy (for example, mark conflicting same-day records ambiguous rather than selecting one arbitrarily). Do not invent recency from a report ID unless the upstream contract says IDs are ordered.

### 2. Nullable spend-cap rows need an explicit replacement rule

**Locations:** `code/tools.py`, `EvidenceStore.limits()`; `code/agent.py`, candidate cap selection; `code/evaluation/main.py`, ad-cap audit.

The planner and evaluator both select the single newest effective/reported ad-limit row. The schema permits `max_spend_usd` to be NULL when another limit field is supplied. Consequently, a newer capacity-only or finance-terms row can yield a NULL spend cap even when an older row contains a monetary cap.

**Risk:** whether the older monetary cap remains active depends on the upstream meaning of a NULL value. The current implementation treats the newest row as a complete replacement snapshot.

**Recommended action:** verify the challenge specification and inspect real histories containing mixed row types. Then document whether NULL means “no cap,” “unchanged,” or “not specified.” Update planner and evaluator together only after that meaning is established.

### 3. A/B comparison summaries collapse missing and pending outcomes

**Location:** `code/agent.py`, completed comparison aggregation.

For each test arm, any absent outcome row or outcome with a NULL count sets one boolean. The displayed label is then `pending/partial`, so a permanently unavailable report is described in the same way as an unsettled report.

**Risk:** comparison summaries can overstate that evidence is merely pending when the source record is actually missing or unavailable. This does not currently make a placement fundable; the primary allocation path uses separate evidence-state logic.

**Recommended action:** reuse the same confirmed/pending/partial/unavailable classification for each arm and include the state in the structured comparison output.

### 4. Regression coverage should include boundary combinations

The existing integration tests cover a shared cap, a full-budget booking, independent ad/scope caps, partial outcome evidence, future-dated terms, incentive wording, and pending secondary evidence. Add targeted tests after the data semantics above are confirmed:

- Two same-day outcome reports for one delivery and metric.
- A newer NULL monetary cap following an older non-NULL cap.
- A missing outcome report versus an unsettled report in an A/B arm.
- One shared-ad cap spanning multiple scopes.
- Multiple allocations competing for one scope cap and one shared cap.
- Decimal-cent rounding at a cap boundary.

## Verified baseline

- GitHub Actions on the reviewed documentation commit: 26 tests passed across Python 3.10, 3.11, and 3.12.
- Full dataset run on source commit `387f1162ac67ab458e416fd13e2fb4cc8a02f0cd`: 500/500 cases passed; 37/37 worked-sample allocations matched.
- The full dataset run was local and separate from CI; the challenge dataset is not included in this repository.

## Audit decision

**No production allocation logic changed in this audit.** The first two findings depend on upstream data semantics, so changing them without inspecting the source contract could make the planner less correct. The next engineering step is to inspect those specific data patterns and then add narrowly scoped regression tests before modifying selection logic.
