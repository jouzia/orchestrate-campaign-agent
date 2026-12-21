import csv
import json
import math
import re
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


def contributions(question):
    """Extract dated per-unit contribution terms from the request."""
    match = re.search(r"(?:terms published and effective on|terms effective on) (20\d{2}-\d{2}-\d{2}) are (.*?)(?:\. These amounts|\. Count|$)", question, re.I)
    if not match:
        return {}, None, False
    values = {ad_id: float(amount.replace(",", "")) for amount, ad_id in re.findall(
        r"\$([\d,]+(?:\.[\d]+)?)\s+per qualifying unit for (ad_\d+)", match.group(2), re.I
    )}
    return values, match.group(1), "already reflect returns and offer credits" in question.lower()


def full_budget_projection(budget, outcomes, spend, contribution_per_order, incentive_per_order):
    """Project whole outcomes and net contribution for an indivisible booking."""
    if float(spend) <= 0:
        raise ValueError("Historical spend must be positive.")
    projected = math.floor(float(budget) * int(outcomes) / float(spend))
    net = round(projected * (float(contribution_per_order) - float(incentive_per_order)) - float(budget), 2)
    return projected, net


def allocation_amount(remaining, ad_cap, scope_remaining, shared_remaining=None):
    caps = [float(remaining), float(ad_cap), float(scope_remaining)]
    if shared_remaining is not None:
        caps.append(float(shared_remaining))
    return max(0.0, min(caps))


def rank_candidates(candidates, objective):
    """Rank placements by a supported objective, with stable ad/scope tie-breaks."""
    supported = {"max_confirmed_outcomes", "net_value", "cost_per_outcome"}
    if objective not in supported:
        raise ValueError("Unsupported campaign objective: " + str(objective))
    maximize = objective in ("max_confirmed_outcomes", "net_value")
    return sorted(
        candidates,
        key=lambda candidate: (
            -float(candidate[0]) if maximize else float(candidate[0]),
            str(candidate[1]),
            str(candidate[2]),
        ),
    )


def parse_shared_cap(question, cutoff):
    """Return shared ad IDs and the latest shared cap effective by cutoff."""
    match = re.search(
        r"shared cap covers ((?:ad_\\d+)(?:\\s+and\\s+ad_\\d+)*) together",
        question, re.I,
    )
    if not match:
        return [], None
    shared_ids = re.findall(r"ad_\\d+", match.group(1), re.I)
    dated_caps = [
        (day, float(amount.replace(",", "")))
        for day, amount in re.findall(
            r"(?:published and effective on )?(20\\d{2}-\\d{2}-\\d{2})\\s+(?:was|is)\\s+\\$([0-9,]+(?:\\.[0-9]+)?)",
            question, re.I,
        )
        if day <= cutoff
    ]
    return shared_ids, sorted(dated_caps)[-1][1] if dated_caps else None


def plan(request, db, root):
    case_id, cutoff = request["case_id"], request["as_of"]
    event, metric = request["success_event"], request["secondary_metric"]
    operator, limit = request["secondary_operator"], float(request["secondary_limit_pct"])
    budget, objective = float(request["budget_usd"]), request["objective"]
    question = request.get("question", "")
    terms, terms_date, terms_include_credits = contributions(question)
    incentive = float(request.get("incentive_cost_usd") or 0)
    full_budget = "full-budget alternatives" in question.lower()
    metrics, candidates, refs, deliveries = [], [], [], []
    inventory_notes = []
    scopes = db.scopes(case_id)
    ads = {row["ad_id"]: row for row in db.ads(request["campaign_id"])}
    refs.append({"source_id": case_id, "detail": "Decision cutoff " + cutoff +
                 "; objective " + objective + "; event " + event + "."})
    shared_ids, shared_cap = [], None
    shared_match = re.search(r"shared cap covers ((?:ad_\d+)(?:\s+and\s+ad_\d+)*) together", question, re.I)
    if shared_match:
        shared_ids = re.findall(r"ad_\d+", shared_match.group(1), re.I)
        dated_caps = [(day, float(amount.replace(",", ""))) for day, amount in re.findall(
            r"(?:published and effective on )?(20\d{2}-\d{2}-\d{2})\s+(?:was|is)\s+\$([0-9,]+(?:\.[0-9]+)?)",
            question, re.I
        ) if day <= cutoff]
        if dated_caps:
            shared_cap = sorted(dated_caps)[-1][1]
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
            confirmed_outcome_reports = 0
            missing, pending, secondary_missing, secondary_pending = False, False, False, False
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
                    confirmed_outcome_reports += 1
                    outcome_refs.append(result["report_id"])
                result = db.secondary(delivery["delivery_id"], metric, cutoff)
                if not result:
                    secondary_missing = True
                elif result["numerator"] is None or not result["denominator"]:
                    if result.get("settles_on") and result["settles_on"] > cutoff:
                        secondary_pending = True
                    else:
                        secondary_missing = True
                else:
                    numerator += int(result["numerator"])
                    denominator += int(result["denominator"])
                    secondary_refs.append(result["report_id"])
            status = outcome_status(missing, pending, confirmed_outcome_reports)
            sec_status = ("pending" if secondary_pending else
                          "unavailable" if secondary_missing or not denominator else "confirmed")
            sec_value = round(100 * numerator / denominator, 2) if sec_status == "confirmed" else None
            meets = secondary_passes(sec_value, operator, limit)
            value = None
            booking_audit = None
            if status == "confirmed":
                if objective == "cost_per_outcome" and outcomes:
                    value = round(spend / outcomes, 2)
                elif objective == "max_confirmed_outcomes":
                    value = outcomes
                elif objective == "net_value":
                    if full_budget:
                        signed = next((row for row in db.limits(sid, ad_id, cutoff)
                                       if row.get("reason") and "Signed account finance terms" in row["reason"]), None)
                        match = re.search(r"Contribution is \$([0-9,]+(?:\.[0-9]+)?) per qualifying order",
                                          signed["reason"], re.I) if signed else None
                        if match and spend > 0:
                            per_order = float(match.group(1).replace(",", ""))
                            projected, value = full_budget_projection(budget, outcomes, spend, per_order, incentive)
                            booking_audit = {
                                "reservation_price_usd": round(budget, 2),
                                "historical_outcomes": outcomes,
                                "historical_spend_usd": round(spend, 2),
                                "projected_qualifying_outcomes": projected,
                                "signed_contribution_per_order_usd": per_order,
                                "incentive_per_order_usd": incentive,
                                "projected_net_contribution_usd": value,
                                "formula": "floor(reservation_price * historical_outcomes / historical_spend) * (signed_contribution_per_order - incentive_per_order) - reservation_price",
                            }
                        else:
                            booking_audit = None
                    elif ad_id in terms and terms_date and terms_date <= cutoff:
                        per_order = terms[ad_id] - (0 if terms_include_credits else incentive)
                        value = round(outcomes * per_order, 2)
                        booking_audit = None
                    elif request.get("outcome_value_usd"):
                        gross = outcomes * (float(request["outcome_value_usd"]) - incentive)
                        value = round(gross / spend, 4) if "per dollar" in question.lower() and spend > 0 else round(gross, 2)
                        booking_audit = None
                    else:
                        booking_audit = None
                else:
                    booking_audit = None
            primary = {"name": objective, "value": value, "status": status}
            if booking_audit:
                primary.update(booking_audit)
            metric_row = {"ad_variant_id": ad_id, "scope": {"scope_id": sid},
                          "spend_usd": round(spend, 2),
                          "qualifying_outcomes": outcomes if status != "unavailable" else None,
                          "primary": primary,
                          "secondary": {"name": metric, "value": sec_value, "status": sec_status,
                                        "operator": operator, "limit": limit, "meets_limit": meets}}
            if sec_status == "confirmed":
                metric_row["secondary"].update({"numerator": numerator, "denominator": denominator})
            metrics.append(metric_row)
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
            if limits:
                limit_row = limits[0]
                if limit_row["max_spend_usd"] is not None:
                    cap = min(cap, float(limit_row["max_spend_usd"]))
                if limit_row.get("reason"):
                    inventory_notes.append(limit_row["reason"])
                refs.append({"source_id": limit_row["limit_id"],
                             "detail": str(limit_row.get("reason") or "Dated ad spend limit") +
                             " Max spend=" + str(limit_row["max_spend_usd"]) +
                             "; capacity=" + str(limit_row["remaining_capacity"])})
            scope_cap = float(scope["max_spend_usd"]) if scope["max_spend_usd"] is not None else budget
            score = value if value is not None else (outcomes / spend if spend else 0)
            candidates.append((score, ad_id, sid, cap, scope_cap))
            refs.append({"source_id": ad_id, "detail": str(ad.get("brand", "")) + " campaign ad."})

    candidates = rank_candidates(candidates, objective)
    allocations, remaining, used_scopes = [], budget, {}
    shared_remaining = shared_cap
    if full_budget:
        # A reservation alternative is indivisible: fund at most one full-budget booking.
        for _, ad_id, sid, ad_cap, scope_cap in candidates:
            shared_left = shared_remaining if ad_id in shared_ids else None
            if min(ad_cap, scope_cap) + 1e-9 >= budget and (shared_left is None or shared_left + 1e-9 >= budget):
                allocations.append({"ad_variant_id": ad_id, "scope": {"scope_id": sid},
                                    "allocation_usd": round(budget, 2)})
                remaining = 0.0
                break
    else:
        for _, ad_id, sid, ad_cap, scope_cap in candidates:
            scope_left = scope_cap - used_scopes.get(sid, 0)
            shared_left = shared_remaining if ad_id in shared_ids else None
            amount = allocation_amount(remaining, ad_cap, scope_left, shared_left)
            if amount > 0:
                allocations.append({"ad_variant_id": ad_id, "scope": {"scope_id": sid},
                                    "allocation_usd": round(amount, 2)})
                remaining = round(remaining - amount, 2)
                used_scopes[sid] = used_scopes.get(sid, 0) + amount
                if shared_left is not None:
                    shared_remaining = round(shared_remaining - amount, 2)
            if remaining <= 0:
                break

    comparisons = []
    groups = {}
    delivery_map = {row["delivery_id"]: row for row in deliveries}
    for row in db.comparisons(list(delivery_map), cutoff):
        groups.setdefault(row["comparison_id"], {}).setdefault(row["arm_id"], []).append(row)
    for test_id, arms in groups.items():
        if len(arms) > 1:
            findings, varied, held_fixed = [], [], []
            arm_outcome_statuses = {}
            arm_secondary_statuses = {}
            for arm_id, arm_rows in arms.items():
                arm_spend = arm_outcomes = arm_num = arm_den = 0
                arm_confirmed_reports = 0
                arm_secondary_confirmed_reports = 0
                arm_missing = arm_pending = False
                arm_secondary_missing = arm_secondary_pending = False
                for test_row in arm_rows:
                    delivery = delivery_map.get(test_row["delivery_id"])
                    if not delivery:
                        continue
                    arm_spend += float(delivery["spend_usd"])
                    outcome = db.outcome(delivery["delivery_id"], event, cutoff)
                    if not outcome:
                        arm_missing = True
                    elif outcome["count"] is None:
                        if outcome.get("settles_on") and outcome["settles_on"] > cutoff:
                            arm_pending = True
                        else:
                            arm_missing = True
                    else:
                        arm_outcomes += int(outcome["count"])
                        arm_confirmed_reports += 1
                    secondary = db.secondary(delivery["delivery_id"], metric, cutoff)
                    if not secondary:
                        arm_secondary_missing = True
                    elif secondary["numerator"] is None or not secondary["denominator"]:
                        if secondary.get("settles_on") and secondary["settles_on"] > cutoff:
                            arm_secondary_pending = True
                        else:
                            arm_secondary_missing = True
                    else:
                        arm_num += int(secondary["numerator"])
                        arm_den += int(secondary["denominator"])
                        arm_secondary_confirmed_reports += 1
                arm_status = outcome_status(arm_missing, arm_pending, arm_confirmed_reports)
                arm_outcome_statuses[arm_id] = arm_status
                secondary_status = outcome_status(
                    arm_secondary_missing, arm_secondary_pending,
                    arm_secondary_confirmed_reports,
                )
                arm_secondary_statuses[arm_id] = secondary_status
                cost = (
                    format(arm_spend / arm_outcomes, ".2f")
                    if arm_status == "confirmed" and arm_outcomes
                    else "n/a" if arm_status == "confirmed"
                    else "n/a (" + arm_status + " outcomes)"
                )
                outcome_text = (str(arm_outcomes) if arm_status == "confirmed" else
                                arm_status + " (confirmed=" + str(arm_outcomes) + ")")
                secondary_text = (
                    format(100 * arm_num / arm_den, ".2f") + "%"
                    if secondary_status == "confirmed"
                    else secondary_status + " (available_denominator=" + str(arm_den) + ")"
                )
                findings.append(str(arm_id) + ": spend=" + format(arm_spend, ".2f") +
                                ", outcomes=" + outcome_text + ", cost/outcome=" + cost +
                                ", " + metric + "=" + secondary_text + ".")
                varied.append(arm_rows[0]["changed_element"])
                held_fixed.append(arm_rows[0]["held_fixed"])
            comparisons.append({"status": "analyzed", "comparison_id": test_id,
                                "arms": list(arms), "outcome_statuses": arm_outcome_statuses,
                                "secondary_statuses": arm_secondary_statuses,
                                "varied": list(dict.fromkeys(varied)),
                                "held_fixed": list(dict.fromkeys(held_fixed)),
                                "finding": " ".join(findings)})
            refs.append({"source_id": test_id, "detail": "Completed A/B test design and held-fixed conditions."})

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

    # Propose a controlled one-variable test when the request states a creative hypothesis.
    if (re.search(r"\b(test|creative|opening|version|edit|compare|comparison|poster|overlay|trial|slot|review)\b",
                  question, re.I) or inventory_notes) and not any(
                      item.get("status") == "proposed" for item in comparisons
                  ):
        lower = question.lower()
        hypotheses = [
            (("text-only", "text only"), "workspace prompt format", "text-only workspace prompt"),
            (("size cue",), "placement of the size cue", "size cue shown earlier"),
            (("larger product crop", "product crop"), "product image crop", "larger product crop"),
            (("cost-ownership", "cost ownership"), "concrete cost-ownership example", "first line with a concrete cost-ownership example"),
            (("booking cue",), "booking cue in the creative", "clear booking cue in the opening line"),
            (("poster instructions",), "timing of poster instructions", "poster instructions shown earlier"),
            (("first line",), "first-line copy", "first line tailored to the target audience"),
            (("passing test result",), "order of proof and demo preview", "passing test result shown before the demo preview"),
            (("compatibility",), "compatibility message placement", "compatibility check shown first"),
        ]
        selected = next((item for item in hypotheses if any(term in lower for term in item[0])), None)
        element, revised_arm = (selected[1], selected[2]) if selected else (
            (creatives[0]["element"] if creatives else "single creative element"),
            "single-element revised creative",
        )
        base_ad = creatives[0]["ad_variant_id"] if creatives else (
            allocations[0]["ad_variant_id"] if allocations else None
        )
        proposal = {
            "status": "proposed", "comparison_id": None,
            "arms": ["current creative", revised_arm], "varied": [element],
            "held_fixed": ["eligible audience", "market", "placement", "offer",
                           "CTA where possible", "spend per arm", "measurement window"],
            "decision_rule": "Adopt the revised arm only if " + objective.replace("_", " ") +
                             " improves after the qualifying event settles and " + metric +
                             " remains " + operator + " " + format(limit, "g") +
                             "%; otherwise retain the control.",
        }
        media = re.search(r"at least\s+\$([0-9]+(?:\.[0-9]+)?)\s+of media per arm", question, re.I)
        if media:
            per_arm = float(media.group(1))
            fee_match = re.search(r"plus a one-time \$([0-9]+(?:\.[0-9]+)?)\s+(?:setup|production) fee", question, re.I)
            test_cost = 2 * per_arm + (float(fee_match.group(1)) if fee_match else 0.0)
            proposal.update({"estimated_cost_usd": round(test_cost, 2),
                             "available_for_test_usd": round(remaining, 2),
                             "fits_budget": remaining + 1e-9 >= test_cost})
        comparisons.append(proposal)
        if not creatives:
            creatives.append({"ad_variant_id": base_ad, "element": element,
                              "proposed_change": "Test " + revised_arm +
                              " against the current creative; change only this element.",
                              "reason": "Validate the client hypothesis on qualifying outcomes and the protected secondary metric."})

    unique, seen = [], set()
    for ref in refs:
        if ref["source_id"] not in seen:
            unique.append(ref)
            seen.add(ref["source_id"])
    rationale = (
        "Fund placements in requested-objective order only when confirmed outcome evidence, "
        "the secondary guardrail, scope eligibility, available budget, and all applicable "
        "spend caps permit the allocation."
        if allocations else
        "Hold budget: no placement met the requested objective, confirmed-evidence, "
        "eligibility, secondary-guardrail, available-budget, and applicable spend-cap "
        "requirements for the requested booking size."
    )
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
