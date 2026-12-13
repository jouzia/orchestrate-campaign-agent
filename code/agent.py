import csv
import json
from pathlib import Path
from tools import EvidenceStore

FIELDS = ["case_id", "allocations_json", "unallocated_budget_usd",
          "decision_metrics_json", "creative_recommendations_json",
          "comparisons_json", "evidence_refs_json", "rationale"]


def js(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def secondary_passes(value, operator, limit):
    """Return whether a measured secondary metric passes its requested threshold."""
    operations = {
        "<=": lambda left, right: left <= right,
        ">=": lambda left, right: left >= right,
        "<": lambda left, right: left < right,
        ">": lambda left, right: left > right,
    }
    if operator not in operations:
        raise ValueError("Unsupported secondary operator: " + str(operator))
    if value is None:
        return None
    return operations[operator](float(value), float(limit))


def outcome_status(missing, pending, confirmed_count):
    """Classify evidence without converting pending or missing results to zero."""
    if pending:
        return "pending"
    if missing and confirmed_count:
        return "partial_window"
    if missing:
        return "unavailable"
    return "confirmed"


def plan(request, db, root):
    case_id, cutoff = request["case_id"], request["as_of"]
    event, metric = request["success_event"], request["secondary_metric"]
    operator, limit = request["secondary_operator"], float(request["secondary_limit_pct"])
    budget, objective = float(request["budget_usd"]), request["objective"]
    metrics, candidates, refs, deliveries = [], [], [], []
    scopes = db.scopes(case_id)
    ads = {row["ad_id"]: row for row in db.ads(request["campaign_id"])}
    refs.append({"source_id": case_id, "detail": "Decision cutoff " + cutoff +
                 "; objective " + objective + "; event " + event + "."})
    for scope in scopes:
        sid = scope["scope_id"]
        refs.append({"source_id": sid, "detail": "Scope eligibility and cap: " +
                     str(scope["eligible"]) + ", " + str(scope["max_spend_usd"])})
        for ad_id, ad in ads.items():
            records = db.deliveries(sid, ad_id, cutoff)
            deliveries.extend(records)
            if not records:
                continue
            spend = sum(float(row["spend_usd"]) for row in records)
            outcomes, numerator, denominator = 0, 0, 0
            missing, pending, secondary_missing = False, False, False
            outcome_refs, secondary_refs = [], []
            for delivery in records:
                result = db.outcome(delivery["delivery_id"], event, cutoff)
                if not result:
                    missing = True
                elif result["count"] is None:
                    if result.get("settles_on") and result["settles_on"] > cutoff:
                        pending = True
                    else:
                        missing = True
                    outcome_refs.append(result["report_id"])
                else:
                    outcomes += int(result["count"])
                    outcome_refs.append(result["report_id"])
                result = db.secondary(delivery["delivery_id"], metric, cutoff)
                if not result:
                    secondary_missing = True
                elif result["numerator"] is None or not result["denominator"]:
                    secondary_missing = True
                else:
                    numerator += int(result["numerator"])
                    denominator += int(result["denominator"])
                    secondary_refs.append(result["report_id"])
            status = outcome_status(missing, pending, outcomes)
            sec_status = "confirmed" if denominator and not secondary_missing else "unavailable"
            sec_value = round(100 * numerator / denominator, 2) if sec_status == "confirmed" else None
            meets = secondary_passes(sec_value, operator, limit)
            value = None
            if status == "confirmed":
                if objective == "cost_per_outcome" and outcomes:
                    value = round(spend / outcomes, 2)
                elif objective == "max_confirmed_outcomes":
                    value = outcomes
                elif objective == "net_value" and request.get("outcome_value_usd"):
                    value = round(outcomes * (float(request["outcome_value_usd"]) -
                                  float(request.get("incentive_cost_usd") or 0)), 2)
            metrics.append({"ad_variant_id": ad_id, "scope": {"scope_id": sid},
                            "spend_usd": round(spend, 2),
                            "qualifying_outcomes": outcomes if status != "unavailable" else None,
                            "primary": {"name": objective, "value": value, "status": status},
                            "secondary": {"name": metric, "value": sec_value, "status": sec_status,
                                          "operator": operator, "limit": limit, "meets_limit": meets}})
            refs.extend({"source_id": ref, "detail": ad_id + " outcome evidence."}
                        for ref in outcome_refs)
            refs.extend({"source_id": ref, "detail": ad_id + " secondary evidence."}
                        for ref in secondary_refs)
            if not scope["eligible"] or status != "confirmed" or not outcomes or meets is not True:
                continue
            if objective == "net_value" and (value is None or value <= 0):
                continue
            cap = budget
            limits = db.limits(sid, ad_id, cutoff)
            if limits and limits[0]["max_spend_usd"] is not None:
                cap = min(cap, float(limits[0]["max_spend_usd"]))
                refs.append({"source_id": limits[0]["limit_id"],
                             "detail": "Latest effective dated ad limit: " + str(cap)})
            scope_cap = float(scope["max_spend_usd"]) if scope["max_spend_usd"] is not None else budget
            score = value if value is not None else (outcomes / spend if spend else 0)
            rank = -score if objective in ("max_confirmed_outcomes", "net_value") else score
            candidates.append((rank, ad_id, sid, min(cap, scope_cap)))
            refs.append({"source_id": ad_id, "detail": str(ad.get("brand", "")) + " campaign ad."})

    candidates.sort()
    allocations, remaining, used_scopes = [], budget, {}
    for _, ad_id, sid, cap in candidates:
        amount = min(remaining, cap - used_scopes.get(sid, 0))
        if amount > 0:
            allocations.append({"ad_variant_id": ad_id, "scope": {"scope_id": sid},
                                "allocation_usd": round(amount, 2)})
            remaining = round(remaining - amount, 2)
            used_scopes[sid] = used_scopes.get(sid, 0) + amount
        if remaining <= 0:
            break

    comparisons = []
    groups = {}
    delivery_map = {row["delivery_id"]: row for row in deliveries}
    for row in db.comparisons(list(delivery_map), cutoff):
        groups.setdefault(row["comparison_id"], {}).setdefault(row["arm_id"], []).append(row)
    for test_id, arms in groups.items():
        if len(arms) > 1:
            comparisons.append({"status": "analyzed", "comparison_id": test_id,
                                "arms": list(arms),
                                "varied": list(dict.fromkeys(rows[0]["changed_element"] for rows in arms.values())),
                                "held_fixed": list(dict.fromkeys(rows[0]["held_fixed"] for rows in arms.values()))})
            refs.append({"source_id": test_id, "detail": "Completed A/B test design."})

    segments = db.segments(list(delivery_map), cutoff)
    creatives = []
    eligible_segments = [row for row in segments if row["playbacks_at_start"] and row["cta_clicks"]]
    if eligible_segments:
        best = max(eligible_segments, key=lambda row: row["cta_clicks"] / row["playbacks_at_start"])
        delivery = delivery_map[best["delivery_id"]]
        creatives.append({"ad_variant_id": delivery["ad_id"], "element": "video opening",
                          "reference": str(best["segment_start_ms"]) + "-" + str(best["segment_end_ms"]),
                          "proposed_change": "Test the strongest observed CTA-response segment as the opening.",
                          "reason": "Engagement is a creative signal, not proof of qualifying outcomes.",
                          "source_id": best["segment_report_id"]})
        refs.append({"source_id": best["segment_report_id"], "detail": "Video segment CTA response."})

    unique, seen = [], set()
    for ref in refs:
        if ref["source_id"] not in seen:
            unique.append(ref)
            seen.add(ref["source_id"])
    rationale = ("Allocate only to eligible placements with confirmed outcomes and a passing secondary guardrail."
                 if allocations else "Hold budget: no placement has both confirmed qualifying outcomes and a passing secondary guardrail.")
    return {"case_id": case_id, "allocations_json": js(allocations),
            "unallocated_budget_usd": format(remaining, ".2f"),
            "decision_metrics_json": js(metrics),
            "creative_recommendations_json": js(creatives),
            "comparisons_json": js(comparisons), "evidence_refs_json": js(unique),
            "rationale": rationale}


def run(root):
    root = Path(root)
    requests = list(csv.DictReader((root / "dataset" / "marketing_requests.csv").open(
        encoding="utf-8-sig", newline="")))
    store = EvidenceStore(root)
    try:
        rows = [plan(request, store, root) for request in requests]
    finally:
        store.close()
    with (root / "output.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows
