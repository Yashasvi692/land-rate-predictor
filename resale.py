"""Import reviewed plot records and serve the active local evidence snapshots."""
import argparse
import csv
from contextlib import closing
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent
DB = ROOT / "resale.sqlite3"
SEED = ROOT / "data" / "yapral-sales.csv"
START = "2018-Q1"
SEED_END = "2026-Q3"
AREA = {
    "id": "yapral", "name": "Yapral", "areaLabel": "Alwal mandal · Medchal–Malkajgiri",
    "lat": 17.50305, "lng": 78.5408, "precision": "Approximate locality point",
    "locationSource": "https://mapcarta.com/15237788",
}
AREAS = {
    "yapral": AREA,
    "kapra-vampuguda": {
        "id": "kapra-vampuguda", "name": "Kapra/Vampuguda",
        "areaLabel": "Vampuguda locality · Kapra mandal · Medchal–Malkajgiri",
        "precision": "Locality matched through deed references",
        "locationSource": "https://medchal-malkajgiri.telangana.gov.in/village-panchayats/",
    },
    "ameenapur": {
        "id": "ameenapur", "name": "Ameenapur",
        "areaLabel": "Ameenapur revenue village · Ameenapur mandal · Sangareddy",
        "precision": "Revenue village matched through deed references",
        "locationSource": "https://www.hmda.gov.in/wp-content/uploads/2020/07/Stray-Bits-Layout-02-11-2026.pdf#page=8",
    },
}
FIELDS = (
    "id", "parcel_id", "parent_parcel_id", "plot", "surveys", "registered_date",
    "price_kind", "area", "area_unit", "consideration_inr", "stamp_value_inr",
    "review_state", "vacancy", "source_url", "source_locator", "note",
)
KINDS = {"sale_deed", "sale_agreement", "family_gift", "development_agreement"}
SQ_YD_FACTORS = {"sq_yd": Decimal(1), "sq_ft": Decimal(1) / Decimal(9), "acre": Decimal(4840)}


def quarter(day):
    return f"{day.year:04d}-Q{(day.month - 1) // 3 + 1}"


def quarters(through, *, as_of=None):
    if not re.fullmatch(r"[0-9]{4}-Q[1-4]", through) or through < START:
        raise ValueError(f"Quarter must be YYYY-Q1 through YYYY-Q4, starting at {START}")
    if through >= quarter(as_of or date.today()):
        raise ValueError("Use a completed reporting quarter")
    return [
        f"{year:04d}-Q{number}"
        for year in range(int(START[:4]), int(through[:4]) + 1)
        for number in range(1, 5)
        if START <= f"{year:04d}-Q{number}" <= through
    ]


def number(value, field, allow_zero=False):
    if not value:
        return None
    if not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,4})?", value):
        raise ValueError(f"{field} must be a decimal number")
    amount = Decimal(value)
    if amount.is_zero() and not allow_zero:
        raise ValueError(f"{field} must be positive")
    return amount


def parse_row(row):
    for field in FIELDS:
        if row[field] is None:
            raise ValueError("Missing CSV cell")
        row[field] = row[field].strip()
    required = ("id", "parcel_id", "plot", "surveys", "registered_date", "price_kind",
                "review_state", "vacancy", "source_url", "source_locator", "note")
    missing = [field for field in required if not row[field]]
    if missing:
        raise ValueError("Required values are blank: " + ", ".join(missing))
    day = date.fromisoformat(row["registered_date"])
    if day.isoformat() != row["registered_date"]:
        raise ValueError("Use YYYY-MM-DD for the registered date")
    if (row["price_kind"] not in KINDS or row["review_state"] not in {"candidate", "history", "excluded"}
            or row["vacancy"] not in {"unverified", "vacant", "improved"}):
        raise ValueError("Unrecognized price kind, review state or vacancy")
    url = urlsplit(row["source_url"])
    if url.scheme != "https" or not url.hostname or url.username or url.password:
        raise ValueError("Source URL must be an HTTPS document link")
    area = number(row["area"], "area")
    consideration = number(row["consideration_inr"], "consideration", allow_zero=True)
    number(row["stamp_value_inr"], "stamp value", allow_zero=True)
    if (area is None and row["area_unit"]) or (area is not None and row["area_unit"] not in SQ_YD_FACTORS):
        raise ValueError("Area must include a supported unit: sq_yd, sq_ft or acre")
    if row["parent_parcel_id"] == row["parcel_id"]:
        raise ValueError("A parcel cannot be its own parent")
    if row["review_state"] == "candidate" and (
        row["price_kind"] != "sale_deed" or not area or not consideration or row["vacancy"] == "improved"
    ):
        raise ValueError("A candidate needs a non-improved sale deed, positive extent and consideration")
    rate = None
    if row["price_kind"] == "sale_deed" and row["vacancy"] != "improved" and area and consideration:
        rate = str((consideration / (area * SQ_YD_FACTORS[row["area_unit"]])).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        ))
    return {**row, "quarter": quarter(day), "rate_inr_per_sq_yd": rate}


def latest_candidates(observations, periods):
    window = set(periods)
    latest_by_parcel = {}
    for row in observations:
        if row["review_state"] == "candidate" and row["quarter"] in window:
            parcel = row["parcel_id"]
            previous = latest_by_parcel.get(parcel)
            if previous is None or (row["registered_date"], row["id"]) > (previous["registered_date"], previous["id"]):
                latest_by_parcel[parcel] = row
    return sorted(latest_by_parcel.values(), key=lambda row: (row["registered_date"], row["id"]), reverse=True)


def build_snapshot(path, through, complete_quarters=(), *, area=AREA, require_area=False):
    window = quarters(through)
    complete = set(complete_quarters)
    if complete - set(window):
        raise ValueError("Every complete extract quarter must be inside the report window")
    records = {}
    parent_by_parcel = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        fields = tuple(reader.fieldnames or ())
        if fields not in (FIELDS, (*FIELDS, "area_id")):
            raise ValueError("CSV columns must match yapral-sales.csv with an optional final area_id column")
        tagged = "area_id" in fields
        if require_area and not tagged:
            raise ValueError("Include the reviewed area_id for every row in this area")
        for raw in reader:
            try:
                if None in raw:
                    raise ValueError("Extra CSV cell")
                if tagged and (raw.pop("area_id") or "").strip() != area["id"]:
                    raise ValueError(f"Reviewed area_id must match {area['id']}")
                record = parse_row(raw)
                if record["id"] in records:
                    raise ValueError(f"Duplicate evidence ID: {record['id']}")
                parcel = record["parcel_id"]
                parent = record["parent_parcel_id"]
                if parent_by_parcel.setdefault(parcel, parent) != parent:
                    raise ValueError(f"Conflicting parent for {parcel}")
                records[record["id"]] = record
            except (ValueError, InvalidOperation) as error:
                raise ValueError(f"CSV line {reader.line_num}: {error}") from error
    if not records:
        raise ValueError("Provide at least one reviewed record")
    for parcel, parent in parent_by_parcel.items():
        seen = {parcel}
        while parent:
            if parent not in parent_by_parcel or parent in seen:
                raise ValueError(f"Missing or circular parent link for {parcel}")
            seen.add(parent)
            parent = parent_by_parcel[parent]
    ordered = sorted(records.values(), key=lambda row: (row["registered_date"], row["id"]), reverse=True)
    candidates = latest_candidates(ordered, window)
    coverage = [
        {"quarter": period, "candidate_count": sum(row["quarter"] == period for row in candidates),
         "extract_status": "complete" if period in complete else "unverified"}
        for period in window
    ]
    return {
        "area": area, "observations": ordered, "coverage": coverage,
        "candidate_count": len(candidates),
        "observed_quarters": sum(item["candidate_count"] > 0 for item in coverage),
        "current_rate_status": "insufficient_evidence", "forecast_status": "insufficient_evidence",
    }


def snapshot_payload(snapshot):
    payload = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(payload.encode("utf-8")).hexdigest(), payload


def area_database(database, area_id):
    return database if area_id == AREA["id"] else database.with_name(f"{database.stem}-{area_id}{database.suffix}")


def publish(database, snapshot, *, seed_only=False):
    digest, payload = snapshot_payload(snapshot)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS snapshots (
                id TEXT PRIMARY KEY CHECK (length(id) = 64), payload TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS active_snapshot (
                slot INTEGER PRIMARY KEY CHECK (slot = 1),
                id TEXT NOT NULL REFERENCES snapshots(id)
            )
        """)
        previous = connection.execute("""
            SELECT snapshots.id, snapshots.payload
            FROM active_snapshot JOIN snapshots ON snapshots.id = active_snapshot.id
            WHERE active_snapshot.slot = 1
        """).fetchone()
        if previous and (seed_only or previous[0] == digest):
            return previous[0], False
        if previous and json.loads(previous[1])["area"]["id"] != snapshot["area"]["id"]:
            raise ValueError("The active store belongs to a different resale area")
        connection.execute("INSERT OR IGNORE INTO snapshots VALUES (?, ?)", (digest, payload))
        connection.execute("""
            INSERT INTO active_snapshot VALUES (1, ?)
            ON CONFLICT(slot) DO UPDATE SET id = excluded.id
        """, (digest,))
    return digest, True


def active_snapshot(connection):
    row = connection.execute("""
        SELECT snapshots.id, payload
        FROM active_snapshot JOIN snapshots ON snapshots.id = active_snapshot.id
    """).fetchone()
    if row is None:
        raise ValueError("No published Yapral snapshot")
    return {**json.loads(row[1]), "snapshot_id": row[0]}


def read_snapshot(database=DB):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        return active_snapshot(connection)


def seed():
    if not DB.exists():
        publish(DB, build_snapshot(SEED, SEED_END), seed_only=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path)
    parser.add_argument("--area", choices=AREAS, default=AREA["id"])
    subcommands = parser.add_subparsers(dest="command", required=True)
    load = subcommands.add_parser("import", help="Publish a complete reviewed CSV snapshot")
    load.add_argument("csv", type=Path)
    load.add_argument("--through", default=SEED_END, help="Last completed YYYY-Qn")
    load.add_argument("--complete-quarter", action="append", default=[],
                      help="Quarter with a verified complete extract in this batch. Repeat as needed.")
    subcommands.add_parser("report", help="Print the active snapshot and quarterly counts as JSON")
    args = parser.parse_args()
    database = args.database or area_database(DB, args.area)
    try:
        if args.command == "report":
            print(json.dumps(read_snapshot(database), indent=2, ensure_ascii=True))
        else:
            data = build_snapshot(args.csv, args.through, args.complete_quarter, area=AREAS[args.area],
                                  require_area=args.area != AREA["id"])
            digest, changed = publish(database, data)
            print(f"{'Published' if changed else 'Already published'} {digest}")
            print(f"{data['candidate_count']} candidate histories in "
                  f"{data['observed_quarters']} of {len(data['coverage'])} quarters")
    except (OSError, ValueError, csv.Error, sqlite3.Error) as error:
        parser.exit(1, f"Resale evidence: {error}\n")


if __name__ == "__main__":
    main()
