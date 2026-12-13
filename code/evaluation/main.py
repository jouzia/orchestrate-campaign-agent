import csv
import json
from pathlib import Path
import sys

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
requests = list(csv.DictReader((root / "dataset" / "marketing_requests.csv").open(encoding="utf-8-sig")))
outputs = list(csv.DictReader((root / "output.csv").open(encoding="utf-8-sig")))
request_ids = {row["case_id"] for row in requests}
output_ids = {row["case_id"] for row in outputs}
errors = []
if request_ids != output_ids:
    errors.append("request/output case coverage differs")
if len(outputs) != len(output_ids):
    errors.append("duplicate output case IDs")
for row in outputs:
    for field in ("allocations_json", "decision_metrics_json",
                  "creative_recommendations_json", "comparisons_json", "evidence_refs_json"):
        try:
            value = json.loads(row[field])
            if not isinstance(value, list):
                errors.append(row["case_id"] + ": " + field + " must be a JSON array")
        except (KeyError, json.JSONDecodeError):
            errors.append(row["case_id"] + ": invalid " + field)
    request = next((item for item in requests if item["case_id"] == row["case_id"]), None)
    if request:
        allocations = json.loads(row["allocations_json"])
        total = sum(float(item["allocation_usd"]) for item in allocations)
        unallocated = float(row["unallocated_budget_usd"])
        if abs(total + unallocated - float(request["budget_usd"])) > 0.011:
            errors.append(row["case_id"] + ": budget does not reconcile")
print("requests=" + str(len(requests)) + "; outputs=" + str(len(outputs)) +
      "; errors=" + str(len(errors)))
for error in errors:
    print("FAIL: " + error)
if errors:
    raise SystemExit(1)
print("PASS: basic output contract and budget reconciliation")
