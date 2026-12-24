"""Pure helpers for independent dataset-evaluation checks."""
import math
import re


def has_fundable_full_budget_alternative(
    metrics, budget, scope_by_id, ad_caps, shared_ids, shared_cap, campaign_ad_ids
):
    """Check whether any positive, eligible alternative can take the full booking."""
    try:
        budget = float(budget)
    except (TypeError, ValueError):
        return False
    if not math.isfinite(budget) or budget <= 0:
        return False

    for item in metrics:
        if not isinstance(item, dict):
            continue
        ad_id = item.get("ad_variant_id")
        scope = item.get("scope")
        primary = item.get("primary")
        secondary = item.get("secondary")
        if not isinstance(scope, dict) or not isinstance(primary, dict) or not isinstance(secondary, dict):
            continue
        scope_id = scope.get("scope_id")
        value = primary.get("value")
        outcomes = item.get("qualifying_outcomes")
        if (not isinstance(ad_id, str) or not isinstance(scope_id, str)
                or ad_id not in campaign_ad_ids
                or primary.get("status") != "confirmed"
                or not isinstance(value, (int, float)) or isinstance(value, bool)
                or not math.isfinite(value) or value <= 0
                or not isinstance(outcomes, (int, float)) or isinstance(outcomes, bool)
                or not math.isfinite(outcomes) or outcomes <= 0
                or secondary.get("status") != "confirmed"
                or secondary.get("meets_limit") is not True):
            continue

        scope_row = scope_by_id.get(scope_id)
        if not isinstance(scope_row, dict) or not scope_row.get("eligible"):
            continue
        scope_cap = scope_row.get("max_spend_usd")
        try:
            if scope_cap is not None and (
                not math.isfinite(float(scope_cap)) or float(scope_cap) + 1e-9 < budget
            ):
                continue
            ad_cap = ad_caps.get((scope_id, ad_id))
            if ad_cap is not None and (
                not math.isfinite(float(ad_cap)) or float(ad_cap) + 1e-9 < budget
            ):
                continue
            if ad_id in shared_ids and shared_cap is not None and (
                not math.isfinite(float(shared_cap)) or float(shared_cap) + 1e-9 < budget
            ):
                continue
        except (TypeError, ValueError):
            continue
        return True
    return False


SUPPORTED_OBJECTIVES = frozenset({
    "max_confirmed_outcomes",
    "net_value",
    "cost_per_outcome",
})


def objective_order_is_valid(values, objective):
    """Check funded metric values follow a supported objective's sort direction."""
    if objective not in SUPPORTED_OBJECTIVES:
        return False
    if any(not isinstance(value, (int, float)) or isinstance(value, bool)
           or not math.isfinite(value) for value in values):
        return False
    expected = sorted(
        values,
        reverse=objective in ("max_confirmed_outcomes", "net_value"),
    )
    return values == expected


def normalize_allocations(items):
    """Return structurally safe allocation records and validation errors."""
    normalized, errors, seen = [], [], set()
    for index, item in enumerate(items):
        prefix = "allocation[" + str(index) + "]"
        if not isinstance(item, dict):
            errors.append(prefix + " must be a JSON object")
            continue
        ad_id = item.get("ad_variant_id")
        scope = item.get("scope")
        scope_id = scope.get("scope_id") if isinstance(scope, dict) else None
        if not isinstance(ad_id, str) or not ad_id:
            errors.append(prefix + " has an invalid ad_variant_id")
            continue
        if not isinstance(scope_id, str) or not scope_id:
            errors.append(prefix + " has an invalid scope.scope_id")
            continue
        raw_amount = item.get("allocation_usd")
        if isinstance(raw_amount, bool):
            errors.append(prefix + " has an invalid allocation_usd")
            continue
        try:
            amount = float(raw_amount)
        except (TypeError, ValueError):
            errors.append(prefix + " has an invalid allocation_usd")
            continue
        if not math.isfinite(amount):
            errors.append(prefix + " allocation_usd must be finite")
            continue
        if amount <= 0:
            errors.append(prefix + " allocation_usd must be positive")
        key = (ad_id, scope_id)
        if key in seen:
            errors.append(prefix + " duplicates an ad/scope allocation")
            continue
        seen.add(key)
        normalized.append({"ad_variant_id": ad_id, "scope": {"scope_id": scope_id},
                           "allocation_usd": amount})
    return normalized, errors


def index_decision_metrics(items):
    """Build a safe ad/scope metric index, rejecting malformed and duplicate rows."""
    indexed, errors = {}, []
    for index, item in enumerate(items):
        prefix = "decision_metrics[" + str(index) + "]"
        if not isinstance(item, dict):
            errors.append(prefix + " must be a JSON object")
            continue
        ad_id = item.get("ad_variant_id")
        scope = item.get("scope")
        scope_id = scope.get("scope_id") if isinstance(scope, dict) else None
        if not isinstance(ad_id, str) or not ad_id or not isinstance(scope_id, str) or not scope_id:
            errors.append(prefix + " has an invalid ad/scope identity")
            continue
        primary, secondary = item.get("primary"), item.get("secondary")
        if not isinstance(primary, dict) or not isinstance(secondary, dict):
            errors.append(prefix + " must contain primary and secondary objects")
            continue
        primary_value = primary.get("value")
        secondary_value = secondary.get("value")
        outcomes = item.get("qualifying_outcomes")
        meets_limit = secondary.get("meets_limit")
        numeric_values_valid = all(
            value is None or (
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and math.isfinite(value)
            )
            for value in (primary_value, secondary_value, outcomes)
        )
        if (not numeric_values_valid or
                (outcomes is not None and outcomes < 0) or
                not isinstance(primary.get("status"), str) or
                not isinstance(secondary.get("status"), str) or
                (meets_limit is not None and not isinstance(meets_limit, bool))):
            errors.append(prefix + " contains invalid metric values or statuses")
            continue
        key = (ad_id, scope_id)
        if key in indexed:
            errors.append(prefix + " duplicates an ad/scope metric")
            continue
        indexed[key] = item
    return indexed, errors


def normalize_evidence_refs(items, allocations):
    """Validate evidence-reference records and links to funded ad/scope identities."""
    normalized, errors, seen = [], [], set()
    for index, item in enumerate(items):
        prefix = "evidence_refs[" + str(index) + "]"
        if not isinstance(item, dict):
            errors.append(prefix + " must be a JSON object")
            continue
        source_id = item.get("source_id")
        detail = item.get("detail")
        if not isinstance(source_id, str) or not source_id.strip():
            errors.append(prefix + " has an invalid source_id")
            continue
        if not isinstance(detail, str) or not detail.strip():
            errors.append(prefix + " has an invalid detail")
            continue
        if source_id in seen:
            errors.append(prefix + " duplicates a source_id")
            continue
        seen.add(source_id)
        normalized.append({"source_id": source_id, "detail": detail})

    referenced_ids = {item["source_id"] for item in normalized}
    for index, allocation in enumerate(allocations):
        ad_id = allocation["ad_variant_id"]
        scope_id = allocation["scope"]["scope_id"]
        if ad_id not in referenced_ids:
            errors.append("allocation[" + str(index) + "] ad_variant_id is missing from evidence_refs")
        if scope_id not in referenced_ids:
            errors.append("allocation[" + str(index) + "] scope_id is missing from evidence_refs")
    return normalized, errors


def validate_evidence_source_ids(items, valid_source_ids):
    """Reject evidence references whose IDs do not resolve to source records."""
    errors = []
    valid_source_ids = set(valid_source_ids)
    for index, item in enumerate(items):
        source_id = item["source_id"]
        if source_id not in valid_source_ids:
            errors.append(
                "evidence_refs[" + str(index) + "] source_id does not resolve: " + source_id
            )
    return errors
