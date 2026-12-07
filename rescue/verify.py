"""Independent oracle: UTC interval selection and string-to-minor-unit parsing.

The worker uses timezone conversion and Decimal. This module imports no worker
code and computes expected records exclusively from the source and contract.
"""

from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re

from .storage import Storage


def file_hash(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows_hash(rows):
    return hashlib.sha256(json.dumps(sorted(rows), separators=(",", ":")).encode()).hexdigest()


def expected_rows(folder: Path):
    contract = json.loads((folder / "contract.json").read_text(encoding="utf-8"))
    midnight = datetime.fromisoformat(contract["target_business_date"]).replace(tzinfo=timezone.utc)
    lower = midnight - timedelta(minutes=contract["utc_offset_minutes"])
    upper = lower + timedelta(days=1)
    rows = []
    source_count = 0
    with (folder / "source.csv").open(encoding="utf-8", newline="") as stream:
        for record in csv.DictReader(stream):
            source_count += 1
            timestamp = datetime.fromisoformat(record[contract["timestamp_column"]]).astimezone(timezone.utc)
            if not lower <= timestamp < upper:
                continue
            money = record[contract["amount_column"]]
            if not re.fullmatch(r"-?\d+\.\d{2}", money):
                raise ValueError("Contract requires exactly two decimal places")
            sign = -1 if money.startswith("-") else 1
            major, minor = money.lstrip("-").split(".")
            cents = sign * (int(major) * 100 + int(minor))
            rows.append((record[contract["id_column"]], contract["target_business_date"], cents))
    if len({row[0] for row in rows}) != len(rows):
        raise ValueError("Source violates unique order IDs")
    return sorted(rows), source_count


def snapshot_unrelated(folder: Path):
    contract = json.loads((folder / "contract.json").read_text(encoding="utf-8"))
    return rows_hash([row for row in Storage(folder).rows() if row[1] != contract["target_business_date"]])


def verify_output(folder: Path, source_sha256: str, unrelated_sha256: str):
    contract = json.loads((folder / "contract.json").read_text(encoding="utf-8"))
    expected, source_count = expected_rows(folder)
    all_rows = Storage(folder).rows()
    actual = sorted(row for row in all_rows if row[1] == contract["target_business_date"])
    expected_ids = [row[0] for row in expected]
    actual_ids = [row[0] for row in actual]
    missing = sorted(set(expected_ids) - set(actual_ids))
    unexpected = sorted(set(actual_ids) - set(expected_ids))
    duplicate_count = sum(count - 1 for count in Counter((r[0], r[1]) for r in actual).values())
    valid_cents = all(type(row[2]) is int for row in actual)
    expected_total = sum(row[2] for row in expected)
    actual_total = sum(row[2] for row in actual) if valid_cents else None
    actual_by_id = {row[0]: row[2] for row in actual}
    wrong_amount_ids = [row[0] for row in expected if row[0] in actual_by_id and actual_by_id[row[0]] != row[2]]
    # Validate target IDs did not escape into an incorrect partition.
    expected_id_set = set(expected_ids)
    escaped = [row[0] for row in all_rows if row[0] in expected_id_set and row[1] != contract["target_business_date"]]
    checks = []

    def check(identifier, label, passed, wanted, observed):
        checks.append({"id": identifier, "label": label, "passed": bool(passed), "expected": wanted, "actual": observed})

    check("row_ids", "Exact expected order IDs", Counter(expected_ids) == Counter(actual_ids),
          len(expected_ids), {"rows": len(actual_ids), "missing": len(missing), "unexpected": len(unexpected)})
    check("integer_cents", "Integer cents for every order", valid_cents and not wrong_amount_ids,
          "exact integer cents", {"invalid_type": not valid_cents, "wrong_amounts": len(wrong_amount_ids)})
    check("business_dates", "Contract business-date boundary", not missing and not unexpected and not escaped,
          contract["target_business_date"], {"missing": len(missing), "outside_window": len(unexpected), "escaped": len(escaped)})
    check("unique_keys", "Unique order and business date", duplicate_count == 0, 0, duplicate_count)
    check("daily_total", "Exact daily revenue", expected_total == actual_total, expected_total, actual_total)
    check("exact_rows", "Exact independent source-to-output match", expected == actual, rows_hash(expected), rows_hash(actual))
    check("source_unchanged", "Source preserved", file_hash(folder / "source.csv") == source_sha256,
          source_sha256, file_hash(folder / "source.csv"))
    observed_unrelated = snapshot_unrelated(folder)
    check("unrelated_unchanged", "Unrelated partitions preserved", observed_unrelated == unrelated_sha256,
          unrelated_sha256, observed_unrelated)
    return {"passed": all(item["passed"] for item in checks), "checks": checks,
            "expected_rows": len(expected), "actual_rows": len(actual), "source_rows": source_count,
            "expected_total_cents": expected_total, "actual_total_cents": actual_total,
            "missing_ids": missing[:30], "unexpected_ids": unexpected[:30], "wrong_amount_ids": wrong_amount_ids[:30],
            "output_sha256": rows_hash(all_rows)}
