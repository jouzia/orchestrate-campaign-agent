"""Pure helpers for independent dataset-evaluation checks."""
import re


def parse_shared_cap(question, cutoff):
    """Return shared ad IDs and the latest shared cap effective by cutoff."""
    match = re.search(
        r"shared cap covers ((?:ad_\d+)(?:\s+and\s+ad_\d+)*) together",
        question, re.I,
    )
    if not match:
        return [], None
    shared_ids = re.findall(r"ad_\d+", match.group(1), re.I)
    dated_caps = [
        (day, float(amount.replace(",", "")))
        for day, amount in re.findall(
            r"(?:published and effective on )?(20\d{2}-\d{2}-\d{2})\s+(?:was|is)\s+\$([0-9,]+(?:\.[0-9]+)?)",
            question, re.I,
        )
        if day <= cutoff
    ]
    return shared_ids, sorted(dated_caps)[-1][1] if dated_caps else None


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
