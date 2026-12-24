"""Deterministic contract, evidence, and spend-constraint audit for the full run."""
import csv
import json
import math
import sqlite3
import sys
from pathlib import Path

from evaluation_helpers import (
    SUPPORTED_OBJECTIVES,
    has_fundable_full_budget_alternative,
    objective_order_is_valid,
    normalize_allocations,
    index_decision_metrics,
    normalize_evidence_refs,
    validate_evidence_source_ids,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent import parse_shared_cap

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]


def connect(name):
    connection = sqlite3.connect(root / "dataset" / (name + ".sqlite"))
    connection.row_factory = sqlite3.Row
    return connection


def parse_array(row, field, errors):
    try:
        value = json.loads(row[field])
        if not isinstance(value, list):
            errors.append(field + " must be a JSON array")
            return []
        return value
    except (KeyError, TypeError, json.JSONDecodeError):
        errors.append("invalid " + field)
        return []


requests = list(csv.DictReader((root / "dataset" / "marketing_requests.csv").open(
    encoding="utf-8-sig", newline=""
)))
outputs = list(csv.DictReader((root / "output.csv").open(encoding="utf-8-sig", newline="")))
request_map = {row["case_id"]: row for row in requests}
output_map = {row["case_id"]: row for row in outputs}
scope_db, limit_db, ads_db = connect("case_scopes"), connect("ad_limits"), connect("ads")
verdicts = []

try:
    if set(request_map) != set(output_map):
        verdicts.append(("coverage", ["request/output case coverage differs"]))
    if len(outputs) != len(output_map):
        verdicts.append(("duplicates", ["duplicate output case IDs"]))

    for case_id, request in request_map.items():
        errors = []
        row = output_map.get(case_id)
        if row is None:
            verdicts.append((case_id, ["missing output row"]))
            continue

        raw_allocations = parse_array(row, "allocations_json", errors)
        allocations, allocation_errors = normalize_allocations(raw_allocations)
        errors.extend(allocation_errors)
        metrics = parse_array(row, "decision_metrics_json", errors)
        metric_map, metric_errors = index_decision_metrics(metrics)
        errors.extend(metric_errors)
        parse_array(row, "creative_recommendations_json", errors)
        parse_array(row, "comparisons_json", errors)
        raw_evidence_refs = parse_array(row, "evidence_refs_json", errors)
        evidence_refs, evidence_errors = normalize_evidence_refs(raw_evidence_refs, allocations)
        errors.extend(evidence_errors)
        # Resolve evidence only within this case's campaign and cutoff.
        # Global ID membership would allow a record from another case to validate a ref.
        valid_source_ids = {case_id}
        scope_ids = {
            str(source[0]) for source in scope_db.execute(
                "SELECT DISTINCT scope_id FROM case_scopes WHERE case_id=?",
                (case_id,),
            ).fetchall() if source[0] is not None
        }
        campaign_ad_ids_for_case = {
            str(source[0]) for source in ads_db.execute(
                "SELECT DISTINCT ad_id FROM ads WHERE campaign_id=? AND ad_source='campaign'",
                (request["campaign_id"],),
            ).fetchall() if source[0] is not None
        }
        valid_source_ids.update(scope_ids)
        valid_source_ids.update(campaign_ad_ids_for_case)

        delivery_db = connect("delivery_report")
        try:
            delivery_ids = {
                str(source[0]) for source in delivery_db.execute(
                    "SELECT DISTINCT delivery_id FROM delivery_report "
                    "WHERE delivery_date<=? AND scope_id IN "
                    "(SELECT scope_id FROM case_scopes WHERE case_id=?) "
                    "AND ad_id IN (SELECT ad_id FROM ads WHERE campaign_id=? "
                    "AND ad_source='campaign')",
                    (request["as_of"], case_id, request["campaign_id"]),
                ).fetchall() if source[0] is not None
            }
        finally:
            delivery_db.close()

        valid_source_ids.update(delivery_ids)
        related_queries = (
            ("outcome_reports", "report_id",
             "SELECT DISTINCT report_id FROM outcome_reports "
             "WHERE delivery_id IN (SELECT delivery_id FROM delivery_report "
             "WHERE delivery_date<=? AND scope_id IN "
             "(SELECT scope_id FROM case_scopes WHERE case_id=?) "
             "AND ad_id IN (SELECT ad_id FROM ads WHERE campaign_id=? "
             "AND ad_source='campaign')) AND reported_on<=?",
             (request["as_of"], case_id, request["campaign_id"], request["as_of"])),
            ("secondary_reports", "report_id",
             "SELECT DISTINCT report_id FROM secondary_reports "
             "WHERE delivery_id IN (SELECT delivery_id FROM delivery_report "
             "WHERE delivery_date<=? AND scope_id IN "
             "(SELECT scope_id FROM case_scopes WHERE case_id=?) "
             "AND ad_id IN (SELECT ad_id FROM ads WHERE campaign_id=? "
             "AND ad_source='campaign')) AND reported_on<=?",
             (request["as_of"], case_id, request["campaign_id"], request["as_of"])),
            ("ad_limits", "limit_id",
             "SELECT DISTINCT limit_id FROM ad_limits WHERE scope_id IN "
             "(SELECT scope_id FROM case_scopes WHERE case_id=?) "
             "AND ad_id IN (SELECT ad_id FROM ads WHERE campaign_id=? "
             "AND ad_source='campaign') AND effective_on<=? AND reported_on<=?",
             (case_id, request["campaign_id"], request["as_of"], request["as_of"])),
            ("ab_tests", "comparison_id",
             "SELECT DISTINCT comparison_id FROM ab_tests WHERE delivery_id IN "
             "(SELECT delivery_id FROM delivery_report WHERE delivery_date<=? "
             "AND scope_id IN (SELECT scope_id FROM case_scopes WHERE case_id=?) "
             "AND ad_id IN (SELECT ad_id FROM ads WHERE campaign_id=? "
             "AND ad_source='campaign')) AND reported_on<=?",
             (request["as_of"], case_id, request["campaign_id"], request["as_of"])),
            ("video_segment_metrics", "segment_report_id",
             "SELECT DISTINCT segment_report_id FROM video_segment_metrics "
             "WHERE delivery_id IN (SELECT delivery_id FROM delivery_report "
             "WHERE delivery_date<=? AND scope_id IN "
             "(SELECT scope_id FROM case_scopes WHERE case_id=?) "
             "AND ad_id IN (SELECT ad_id FROM ads WHERE campaign_id=? "
             "AND ad_source='campaign')) AND reported_on<=?",
             (request["as_of"], case_id, request["campaign_id"], request["as_of"])),
        )
        for table, column, query, args in related_queries:
            source_db = connect(table)
            try:
                valid_source_ids.update(
                    str(source[0]) for source in source_db.execute(query, args).fetchall()
                    if source[0] is not None
                )
            finally:
                source_db.close()
        errors.extend(validate_evidence_source_ids(evidence_refs, valid_source_ids))

        try:
            unallocated = float(row["unallocated_budget_usd"])
            budget = float(request["budget_usd"])
            amounts = [item["allocation_usd"] for item in allocations]
            if not math.isfinite(unallocated) or not math.isfinite(budget):
                errors.append("budget and unallocated amounts must be finite numbers")
            allocated_total = sum(amounts)
            if (math.isfinite(unallocated) and math.isfinite(budget)
                    and abs(allocated_total + unallocated - budget) > 0.011):
                errors.append("budget does not reconcile")
            if math.isfinite(unallocated) and unallocated < -0.001:
                errors.append("negative unallocated budget")
        except (KeyError, TypeError, ValueError):
            errors.append("allocation amounts are invalid")
            unallocated = 0.0

        full_budget = "full-budget alternatives" in request.get("question", "").lower()
        shared_ids, shared_cap = parse_shared_cap(
            request.get("question", ""), request["as_of"]
        )
        if full_budget:
            if len(allocations) > 1:
                errors.append("full-budget alternatives must fund at most one booking")
            if allocations:
                chosen = allocations[0]
                if abs(float(chosen.get("allocation_usd", 0)) - budget) > 0.011:
                    errors.append("full-budget alternative is not a single full-budget booking")
                chosen_metric = metric_map.get((
                    chosen.get("ad_variant_id"), chosen.get("scope", {}).get("scope_id")
                ))
                primary = (chosen_metric or {}).get("primary", {})
                if not isinstance(primary.get("value"), (int, float)) or primary["value"] <= 0:
                    errors.append("full-budget booking lacks positive calculated net contribution")
                elif "projected_qualifying_outcomes" not in primary:
                    errors.append("full-budget booking is missing its calculation audit")
            else:
                scope_rows = scope_db.execute(
                    "SELECT * FROM case_scopes WHERE case_id=?", (case_id,)
                ).fetchall()
                scope_by_id = {item["scope_id"]: dict(item) for item in scope_rows}
                ad_caps = {}
                for item in metrics:
                    if not isinstance(item, dict):
                        continue
                    key = (
                        item.get("scope", {}).get("scope_id"),
                        item.get("ad_variant_id"),
                    )
                    if key in ad_caps:
                        continue
                    latest_limit = limit_db.execute(
                        "SELECT max_spend_usd FROM ad_limits "
                        "WHERE scope_id=? AND ad_id=? AND effective_on<=? AND reported_on<=? "
                        "ORDER BY effective_on DESC, reported_on DESC LIMIT 1",
                        (key[0], key[1], request["as_of"], request["as_of"]),
                    ).fetchone()
                    ad_caps[key] = latest_limit["max_spend_usd"] if latest_limit else None
                campaign_ad_ids = {
                    item["ad_id"] for item in ads_db.execute(
                        "SELECT ad_id FROM ads WHERE campaign_id=? AND ad_source='campaign'",
                        (request["campaign_id"],),
                    ).fetchall()
                }
                if has_fundable_full_budget_alternative(
                    metrics, budget, scope_by_id, ad_caps,
                    shared_ids, shared_cap, campaign_ad_ids,
                ):
                    errors.append("left budget unallocated despite a fundable full-budget alternative")

        scope_spend = {}
        ad_spend = {}
        for allocation in allocations:
            ad_id = allocation.get("ad_variant_id")
            scope_id = allocation.get("scope", {}).get("scope_id")
            amount = float(allocation.get("allocation_usd", 0))
            scope_spend[scope_id] = scope_spend.get(scope_id, 0.0) + amount
            ad_spend[(scope_id, ad_id)] = ad_spend.get((scope_id, ad_id), 0.0) + amount

            scope = scope_db.execute(
                "SELECT * FROM case_scopes WHERE scope_id=? AND case_id=?",
                (scope_id, case_id),
            ).fetchone()
            if not scope:
                errors.append(str(scope_id) + " is not a scope for this case")
                continue
            if not scope["eligible"]:
                errors.append(str(scope_id) + " is ineligible")
            if scope["max_spend_usd"] is not None and scope_spend[scope_id] > scope["max_spend_usd"] + 0.011:
                errors.append(str(scope_id) + " scope cap exceeded")

            ad = ads_db.execute(
                "SELECT campaign_id, ad_source FROM ads WHERE ad_id=?", (ad_id,)
            ).fetchone()
            if not ad or ad["campaign_id"] != request["campaign_id"] or ad["ad_source"] != "campaign":
                errors.append(str(ad_id) + " is not a campaign ad for this request")

            metric = metric_map.get((ad_id, scope_id))
            if not metric:
                errors.append(str(ad_id) + "/" + str(scope_id) + " lacks decision metrics")
            elif (metric.get("primary", {}).get("status") != "confirmed"
                  or not metric.get("qualifying_outcomes")
                  or metric.get("secondary", {}).get("meets_limit") is not True):
                errors.append(str(ad_id) + "/" + str(scope_id) + " lacks confirmed qualifying and guardrail evidence")

            latest_limit = limit_db.execute(
                "SELECT max_spend_usd FROM ad_limits "
                "WHERE scope_id=? AND ad_id=? AND effective_on<=? AND reported_on<=? "
                "ORDER BY effective_on DESC, reported_on DESC LIMIT 1",
                (scope_id, ad_id, request["as_of"], request["as_of"]),
            ).fetchone()
            if (latest_limit and latest_limit["max_spend_usd"] is not None
                    and ad_spend[(scope_id, ad_id)] > latest_limit["max_spend_usd"] + 0.011):
                errors.append(str(ad_id) + "/" + str(scope_id) + " ad-specific cap exceeded")

        objective = request["objective"]
        if objective not in SUPPORTED_OBJECTIVES:
            errors.append("unsupported campaign objective: " + str(objective))
        ranked_values = []
        for allocation in allocations:
            key = (allocation.get("ad_variant_id"), allocation.get("scope", {}).get("scope_id"))
            metric = metric_map.get(key)
            if metric and metric.get("primary", {}).get("value") is not None:
                ranked_values.append(float(metric["primary"]["value"]))
        if objective in SUPPORTED_OBJECTIVES and len(ranked_values) > 1:
            if not objective_order_is_valid(ranked_values, objective):
                errors.append("funded placements are not ordered by the requested objective")

        if shared_cap is not None:
            used = sum(
                float(item["allocation_usd"])
                for item in allocations if item.get("ad_variant_id") in shared_ids
            )
            if used > shared_cap + 0.011:
                errors.append("shared ad cap exceeded")

        verdicts.append((case_id, errors))

finally:
    scope_db.close()
    limit_db.close()
    ads_db.close()

coverage = len(requests) == len(outputs) and set(request_map) == set(output_map)
passed = sum(not errors for _, errors in verdicts)
sample_requests = list(csv.DictReader((root / "dataset" / "sample_marketing_requests.csv").open(
    encoding="utf-8-sig", newline=""
)))
sample_outputs = {
    row["case_id"]: row
    for row in csv.DictReader((root / "dataset" / "sample_output.csv").open(
        encoding="utf-8-sig", newline=""
    ))
}
sys.path.insert(0, str(root / "code"))
from tools import EvidenceStore
from agent import plan

store = EvidenceStore(root)
sample_matches = 0
try:
    for sample in sample_requests:
        generated = plan(sample, store, root)
        expected = sample_outputs[sample["case_id"]]
        normalize = lambda raw: sorted(
            (item["ad_variant_id"], item["scope"]["scope_id"], round(float(item["allocation_usd"]), 2))
            for item in json.loads(raw)
        )
        if (normalize(generated["allocations_json"]) == normalize(expected["allocations_json"])
                and abs(float(generated["unallocated_budget_usd"])
                        - float(expected["unallocated_budget_usd"])) < 0.011):
            sample_matches += 1
finally:
    store.close()

report = root / "code" / "evaluation" / "evaluation.md"
with report.open("w", encoding="utf-8") as handle:
    handle.write("# Full-run evaluation\n\n")
    handle.write(f"- Scored requests: {len(requests)}; output rows: {len(outputs)}; exact case coverage: **{coverage}**.\n")
    handle.write(f"- Cases passing JSON, budget, scope eligibility, campaign-ad, evidence, dated ad-cap, shared-cap, and full-budget fundability checks: **{passed}/{len(verdicts)}**.\n")
    handle.write(f"- Supplied worked-sample allocation regression: **{sample_matches}/{len(sample_requests)}** exact matches.\n")
    handle.write("- Automated checks are deterministic consistency checks; they do not adjudicate every natural-language rationale or creative interpretation.\n\n")
    handle.write("## Case verdicts\n\n")
    for case_id, errors in verdicts:
        handle.write(f"- `{case_id}`: {'PASS' if not errors else 'FAIL — ' + '; '.join(errors)}.\n")

print(f"coverage={coverage}; passed={passed}/{len(verdicts)}; sample_agreement={sample_matches}/{len(sample_requests)}")
if not coverage or passed != len(requests) or sample_matches != len(sample_requests):
    raise SystemExit(1)
