"""Fixed ETL executable: cwd is its isolated run; accepts no commands or SQL."""

import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sys

# Isolated (-I) Python deliberately omits the cwd and script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage import Storage  # noqa: E402


def main():
    if len(sys.argv) != 1:
        raise ValueError("The worker accepts no arguments")
    folder = Path.cwd()
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    contract = json.loads((folder / "contract.json").read_text(encoding="utf-8"))
    if set(config) != {"amount_column", "business_timezone", "load_strategy"}:
        raise ValueError("Unsupported configuration keys")
    if config["amount_column"] not in ("amount", "net_amount"):
        raise ValueError("Unsupported amount mapping")
    if config["business_timezone"] not in ("UTC", "Asia/Seoul"):
        raise ValueError("Unsupported business timezone")
    offset = timezone(timedelta(hours=9)) if config["business_timezone"] == "Asia/Seoul" else timezone.utc
    target = contract["target_business_date"]
    rows = []
    count = 0
    with (folder / "source.csv").open(encoding="utf-8", newline="") as stream:
        for record in csv.DictReader(stream):
            count += 1
            timestamp = datetime.fromisoformat(record["occurred_at"])
            if timestamp.tzinfo is None:
                raise ValueError("Source timestamps must include a UTC offset")
            business_date = timestamp.astimezone(offset).date().isoformat()
            if business_date != target:
                continue
            minor = Decimal(record[config["amount_column"]]) * 100
            if not minor.is_finite() or minor != minor.to_integral_value():
                raise ValueError("Invalid money amount")
            rows.append((record["order_id"], business_date, int(minor)))
    storage = Storage(folder)
    storage.write(rows, target, config["load_strategy"])
    print(json.dumps({"status": "success", "source_rows": count, "written_rows": len(rows),
                      "target_business_date": target, "storage": storage.backend}))


if __name__ == "__main__":
    try:
        main()
    except (Exception, InvalidOperation):
        # Provider/DB exception text can contain credentials; never echo it.
        print(json.dumps({"status": "error", "message": "ETL worker rejected input or could not complete its fixed load"}), file=sys.stderr)
        raise SystemExit(2)
