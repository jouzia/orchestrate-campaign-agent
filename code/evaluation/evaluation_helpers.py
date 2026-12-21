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
