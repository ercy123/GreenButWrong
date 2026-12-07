"""Controlled synthetic faults; identifiers never enter the live planner context."""

import csv
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from .storage import Storage


CASES = (
    {"id": "business_date", "title": "Wrong business date", "failure_label": "Green task / wrong date boundary",
     "description": "A successful load uses UTC instead of the contract's Seoul business-day boundary."},
    {"id": "replay_duplicates", "title": "Duplicate retry writes", "failure_label": "Green task / duplicate business keys",
     "description": "A retry appends already loaded orders and silently inflates the daily total."},
    {"id": "late_arrival", "title": "Late-arriving orders", "failure_label": "Green task / stale output watermark",
     "description": "New source orders arrive after a successful task, leaving its output stale."},
)

RUNBOOKS = (
    {"id": "rb_business_boundary", "text": "Business-date mismatch: compare timestamp boundaries with the contract. UTC midnight is not Asia/Seoul midnight. Set business_timezone to the contract value and refresh only the requested partition."},
    {"id": "rb_retry_idempotence", "text": "Duplicate order IDs after a retry indicate append loading. Set load_strategy to replace_partition to rebuild only the affected business date, then rerun twice and verify exact IDs, cents, and unchanged unrelated dates."},
    {"id": "rb_late_source", "text": "A task can finish successfully before late source rows arrive. If the current source contains valid target-date IDs missing from output while configuration matches the contract, propose an empty configuration patch and refresh the target partition using current source. Preserve the source and other dates."},
    {"id": "rb_amount_mapping", "text": "After a source schema migration, legacy amount may have different semantics. Compare the contract amount_column to CSV headers; map to net_amount when the contract requires net revenue, preserving integer cents."},
    {"id": "rb_rounding", "text": "Monetary rounding errors require evidence of fractional minor units. This contract accepts exactly two decimal places and integer cents; do not change the business timezone for a rounding issue."},
    {"id": "rb_empty_export", "text": "An empty source export differs from missing late orders. If source row count is zero, investigate upstream delivery and escalate; a local configuration patch cannot invent data."},
    {"id": "rb_unrelated_partition", "text": "Unrelated business dates must remain unchanged. Never truncate the whole orders table, rewrite the CSV, remove evidence, or execute free-form SQL. Limit recovery to the approved target-date refresh."},
)


def write_json(path: Path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def create_fixture(folder: Path, case_id: str, run_id: str):
    contract = {
        "version": 1,
        "target_business_date": "2026-12-02",
        "business_timezone": "Asia/Seoul",
        "utc_offset_minutes": 540,
        "timestamp_column": "occurred_at",
        "id_column": "order_id",
        "amount_column": "net_amount",
        "load_strategy": "replace_partition",
        "unique_key": ["order_id", "business_date"],
        "currency": "USD",
        "minor_units": 2,
        "source_semantics": "net_amount is authoritative; legacy amount includes a fee",
        "allowed_patch_values": {"amount_column": ["net_amount"], "business_timezone": ["Asia/Seoul"],
                                 "load_strategy": ["replace_partition"]},
    }
    config = {"amount_column": "net_amount", "business_timezone": "Asia/Seoul",
              "load_strategy": "replace_partition"}
    if case_id == "business_date":
        config["business_timezone"] = "UTC"
    elif case_id == "replay_duplicates":
        config["load_strategy"] = "append"
    write_json(folder / "contract.json", contract)
    write_json(folder / "config.json", config)
    write_json(folder / "runbooks.json", list(RUNBOOKS))
    records = []
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    boundaries = [0, 1, 53999, 54000, 54001, 86398, 86399]
    for day in range(3):
        for index in range(600):
            seconds = boundaries[index] if index < len(boundaries) else (index * 137) % 86400
            occurred = start + timedelta(days=day, seconds=seconds)
            cents = 1000 + ((day * 600 + index) * 7919) % 35000
            records.append([f"ORD-{day + 1}-{index:04d}", occurred.isoformat(),
                            f"{(cents + 499) // 100}.{(cents + 499) % 100:02d}",
                            f"{cents // 100}.{cents % 100:02d}"])
    with (folder / "source.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["order_id", "occurred_at", "amount", "net_amount"])
        writer.writerows(records)
    storage = Storage.initialize(folder, run_id)
    # Sentinel partitions represent pre-existing user output outside the repair scope.
    storage.write([("KEEP-PREV-1", "2026-12-01", 12345), ("KEEP-PREV-2", "2026-12-01", 789),
                   ("KEEP-NEXT-1", "2026-12-03", 34567)], "2026-12-02", "append")
    if case_id == "replay_duplicates":
        partial = []
        for order_id, occurred, _, amount in records:
            local = datetime.fromisoformat(occurred) + timedelta(hours=9)
            if local.date().isoformat() == "2026-12-02":
                whole, minor = amount.split(".")
                partial.append((order_id, "2026-12-02", int(whole) * 100 + int(minor)))
            if len(partial) == 31:
                break
        storage.write(partial, "2026-12-02", "append")
    return contract


def append_late_arrivals(folder: Path):
    with (folder / "source.csv").open("a", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        for index in range(24):
            occurred = datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc) + timedelta(minutes=index * 53)
            cents = 1925 + index * 113
            writer.writerow([f"LATE-{index:04d}", occurred.isoformat(),
                             f"{(cents + 499) // 100}.{(cents + 499) % 100:02d}",
                             f"{cents // 100}.{cents % 100:02d}"])
