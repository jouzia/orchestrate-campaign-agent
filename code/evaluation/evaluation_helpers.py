"""Pure helpers for independent dataset-evaluation checks."""
import re


def has_fundable_full_budget_alternative(
    metrics, budget, scope_by_id, ad_caps, shared_ids, shared_cap, campaign_ad_ids
):
    """Check whether any positive, eligible alternative can take the full booking."""
    for item in metrics:
        if not isinstance(item, dict):
            continue
        ad_id = item.get("ad_variant_id")
        scope_id = item.get("scope", {}).get("scope_id")
        primary = item.get("primary", {})
        secondary = item.get("secondary", {})
        value = primary.get("value")
        if (ad_id not in campaign_ad_ids
                or primary.get("status") != "confirmed"
                or not isinstance(value, (int, float))
                or isinstance(value, bool)
                or value <= 0
                or not item.get("qualifying_outcomes")
                or secondary.get("meets_limit") is not True):
            continue

        scope = scope_by_id.get(scope_id)
        if not scope or not scope.get("eligible"):
            continue
        scope_cap = scope.get("max_spend_usd")
        if scope_cap is not None and float(scope_cap) + 1e-9 < float(budget):
            continue

        ad_cap = ad_caps.get((scope_id, ad_id))
        if ad_cap is not None and float(ad_cap) + 1e-9 < float(budget):
            continue
        if (ad_id in shared_ids and shared_cap is not None
                and float(shared_cap) + 1e-9 < float(budget)):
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
    expected = sorted(
        values,
        reverse=objective in ("max_confirmed_outcomes", "net_value"),
    )
    return values == expected

import math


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
        try:
            amount = float(item["allocation_usd"])
        except (KeyError, TypeError, ValueError):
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
        key = (ad_id, scope_id)
        if key in indexed:
            errors.append(prefix + " duplicates an ad/scope metric")
            continue
        indexed[key] = item
    return indexed, errors
