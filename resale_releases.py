"""Review, publish and withdraw precomputed resale estimates in the evidence store."""
import argparse
from contextlib import closing, contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit

import resale
import resale_audit


TARGETS = ("current_rate", "resale_12m")
VALIDATION_ERRORS = (ValueError, KeyError, TypeError, AttributeError, ArithmeticError)


def date_value(value):
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("Use ISO dates in YYYY-MM-DD format")
    return day


def timestamp(value):
    moment = datetime.fromisoformat(value)
    if moment.utcoffset() is None or "T" not in value:
        raise ValueError("Use an ISO timestamp with a UTC offset")
    return moment.astimezone(timezone.utc)


def decimal_value(value, *, minimum=None):
    try:
        amount = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("Expected a finite decimal value") from error
    if not amount.is_finite() or (minimum is not None and amount < minimum):
        raise ValueError("Invalid decimal value")
    return amount


def positive_integer(value):
    if type(value) is not int or value <= 0:
        raise ValueError("Expected a positive integer")
    return value


def valid_source(value):
    if not isinstance(value, str):
        return False
    url = urlsplit(value)
    return url.scheme == "https" and bool(url.hostname) and not (url.username or url.password)


def text_value(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing version or review text")
    return value.strip()


def review_evaluation(data, limits, target, issued):
    if not valid_source(data["report_url"]):
        raise ValueError("Link the evaluation report")
    protocol = date_value(data["protocol_frozen_on"])
    evaluated = date_value(data["evaluated_on"])
    if not protocol < evaluated <= issued:
        raise ValueError("Freeze the evaluation protocol before reviewing the results")
    folds = data["folds"]
    if not isinstance(folds, list) or not folds:
        raise ValueError("Record chronological held-out folds")
    sample_count = 0
    held_out = []
    for fold in folds:
        train, calibration = map(date_value, (fold["trained_through"], fold["calibrated_through"]))
        start, end = map(date_value, (fold["test_start"], fold["test_end"]))
        if not train < calibration < start <= end <= evaluated or (held_out and start <= held_out[-1][1]):
            raise ValueError("Require chronological fitting, calibration and disjoint test periods")
        if target == "resale_12m":
            expected_quarter = f"{start.year + 1:04d}{resale.quarter(start)[4:]}"
            if resale.quarter(end) != expected_quarter:
                raise ValueError("Trend evaluation must span four quarters ahead")
        sample_count += positive_integer(fold["scored_count"])
        held_out.append((start, end))
    if target == "resale_12m" and len(held_out) < 2:
        raise ValueError("Trend release requires two independent year-ahead periods")
    if sample_count < positive_integer(limits["min_holdout_count"]):
        raise ValueError("Too few held-out observations")
    group_count = positive_integer(data["independent_holdout_groups"])
    if not positive_integer(limits["min_independent_holdout_groups"]) <= group_count <= sample_count:
        raise ValueError("Too few independent held-out groups")
    baseline = decimal_value(data["baseline_mdape_pct"], minimum=0)
    error = decimal_value(data["mdape_pct"], minimum=0)
    rupee_error = decimal_value(data["median_absolute_error_inr"], minimum=0)
    signed_error = decimal_value(data["median_signed_error_inr"])
    if not baseline or error > baseline * Decimal("0.90"):
        raise ValueError("Require at least 10% relative improvement over the strongest baseline")
    if rupee_error > resale_audit.positive_decimal(limits["max_median_absolute_error_inr"]):
        raise ValueError("Held-out rupee error exceeds the frozen limit")
    width = resale_audit.positive_decimal(data["median_interval_width_inr"])
    if width > resale_audit.positive_decimal(limits["max_interval_width_inr"]):
        raise ValueError("Held-out interval width exceeds the frozen limit")
    hit_count = data["interval_hits"]
    if type(hit_count) is not int or not 0 <= hit_count <= sample_count:
        raise ValueError("Interval hits must be within the scored sample")
    observed_coverage = Decimal(hit_count * 100) / sample_count
    if not 75 <= observed_coverage <= 85:
        raise ValueError("Observed interval coverage must be 75–85%")

    followup = data["prospective"]
    captured, known = map(timestamp, (followup["captured_at"], followup["outcome_known_at"]))
    origin = captured.astimezone(resale_audit.IST).date()
    observed = date_value(followup["outcome_effective_on"])
    if (not evaluated <= origin < observed <= known.astimezone(resale_audit.IST).date() <= issued
            or not valid_source(followup["report_url"])):
        raise ValueError("Prospective evidence must follow historical evaluation and precede publication")
    if target == "resale_12m" and resale.quarter(observed) != f"{origin.year + 1:04d}{resale.quarter(origin)[4:]}":
        raise ValueError("Prospective trend outcome must be four quarters after capture")
    return {
        "report_url": data["report_url"], "prospective_report_url": followup["report_url"],
        "test_start": held_out[0][0].isoformat(), "test_end": held_out[-1][1].isoformat(),
        "scored_count": sample_count, "independent_holdout_groups": group_count,
        "interval_hits": hit_count, "interval_coverage_pct": str(observed_coverage),
        "mdape_pct": str(error), "baseline_mdape_pct": str(baseline), "baseline": text_value(data["baseline"]),
        "median_absolute_error_inr": str(rupee_error), "median_signed_error_inr": str(signed_error),
        "median_interval_width_inr": str(width),
    }


def review_release(manifest, snapshot, today):
    target = manifest["target"]
    if (target not in TARGETS or manifest["area_id"] != snapshot["area"]["id"]
            or manifest["land_class"] != resale_audit.LAND_CLASS or manifest["snapshot_id"] != snapshot["snapshot_id"]):
        raise ValueError("Release must match the active evidence snapshot, area, land class and target")
    if manifest["sample_kind"] != "observed" or manifest["reference"] != "reference_plot":
        raise ValueError("Only reviewed observational reference-plot releases qualify")
    if not re.fullmatch(r"[a-f0-9]{64}", manifest["dataset_sha256"]):
        raise ValueError("Record the evaluation dataset SHA-256")
    for key in ("model_version", "config_version"):
        text_value(manifest[key])
    source = manifest["reuse_review"]
    if not valid_source(source["url"]) or any(source.get(purpose) != "approved" for purpose in
                                               ("storage", "analysis", "public_display")):
        raise ValueError("Document approved storage, analysis and public display")
    cutoff, issued, expires = map(date_value, (manifest["cutoff"], manifest["as_of"], manifest["valid_through"]))
    if not cutoff <= issued <= today <= expires:
        raise ValueError("Release is expired, future-dated or has an invalid cutoff")
    band_min, band_max = map(resale_audit.positive_decimal, manifest["size_band_sq_yd"])
    if band_min >= band_max:
        raise ValueError("Provide an increasing plot-size band")
    limits = manifest["thresholds"]
    comparable_dates = []
    sources = []
    parcels = set()
    groups = set()
    records = {row["id"]: row for row in snapshot["observations"]}
    for reference in manifest["comparables"]:
        row = records[reference["observation_id"]]
        day = date_value(row["registered_date"])
        known = date_value(reference["first_public_on"])
        extent = Decimal(row["area"]) * resale.SQ_YD_FACTORS[row["area_unit"]]
        if (row["review_state"] != "candidate" or row["vacancy"] != "vacant"
                or row["price_kind"] != "sale_deed" or not day <= known <= cutoff
                or not band_min <= extent <= band_max or not row["rate_inr_per_sq_yd"]
                or row["parcel_id"] in parcels):
            raise ValueError("Comparable must be a distinct eligible vacant-plot sale known by the cutoff")
        parcels.add(row["parcel_id"])
        groups.add(text_value(reference["independent_group"]))
        comparable_dates.append(day)
        sources.append({"observation_id": row["id"], "url": row["source_url"], "locator": row["source_locator"]})
    if len(groups) < positive_integer(limits["min_independent_comparables"]):
        raise ValueError("Too few independent reviewed comparables")
    latest = max(comparable_dates)
    if (expires - latest).days > positive_integer(limits["max_evidence_age_days"]):
        raise ValueError("Release extends beyond the evidence freshness limit")
    if target == "resale_12m":
        completed = {row["quarter"] for row in snapshot["coverage"] if row["quarter"] < resale.quarter(cutoff)}
        comparable_quarters = {resale.quarter(day) for day in comparable_dates}
        if len(completed & comparable_quarters) < 12:
            raise ValueError("Trend release requires at least 12 completed comparable quarters")

    point, lower, upper = (resale_audit.positive_decimal(manifest["estimate"][key]) for key in ("point", "lower", "upper"))
    if not lower <= point <= upper or upper - lower > resale_audit.positive_decimal(limits["max_interval_width_inr"]):
        raise ValueError("Published interval must contain the estimate and meet the width limit")
    estimate = {"unit": "inr_per_sq_yd", "point": str(point), "lower": str(lower), "upper": str(upper), "interval_pct": 80}
    if target == "resale_12m":
        origin = resale_audit.positive_decimal(manifest["estimate"]["origin_rate"])
        origin_quarter = resale.quarter(issued)
        estimate.update(
            origin_quarter=origin_quarter, target_quarter=f"{issued.year + 1:04d}{origin_quarter[4:]}",
            origin_rate=str(origin), change_pct=str(((point / origin - 1) * 100).quantize(Decimal("0.01"))),
        )
    return {
        "status": "published", "reason": "reviewed_release", "message": "Validated resale estimate",
        "as_of": issued.isoformat(), "valid_through": expires.isoformat(), "reference": "reference_plot",
        "size_band_sq_yd": [str(band_min), str(band_max)], "latest_comparable_date": latest.isoformat(),
        "comparable_count": len(parcels), "independent_comparable_groups": len(groups),
        "sources": sources, "estimate": estimate,
        "evaluation": review_evaluation(manifest["evaluation"], limits, target, issued),
    }


@contextmanager
def write_store(database):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS resale_model_releases (
                id TEXT PRIMARY KEY, area_id TEXT NOT NULL, target TEXT NOT NULL,
                snapshot_id TEXT NOT NULL REFERENCES snapshots(id), manifest TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS resale_model_events (
                seq INTEGER PRIMARY KEY, release_id TEXT NOT NULL REFERENCES resale_model_releases(id),
                action TEXT NOT NULL CHECK(action IN ('published', 'withdrawn', 'restored')),
                recorded_at TEXT NOT NULL, reason TEXT
            )
        """)
        yield connection


def latest_events(connection, area_id):
    if not connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'resale_model_events'").fetchone():
        return {}
    rows = connection.execute("""
        SELECT release.target, event.action, release.id, release.manifest, release.snapshot_id
        FROM resale_model_events AS event JOIN resale_model_releases AS release ON release.id = event.release_id
        WHERE release.area_id = ? ORDER BY event.seq
    """, (area_id,))
    return {target: (action, identifier, manifest, snapshot_id)
            for target, action, identifier, manifest, snapshot_id in rows}


def record_event(connection, release_id, action, reason=None):
    connection.execute("""
        INSERT INTO resale_model_events (release_id, action, recorded_at, reason) VALUES (?, ?, ?, ?)
    """, (release_id, action, datetime.now(timezone.utc).isoformat(), reason))


def publish(database, manifest, *, today=None):
    today = today or resale_audit.market_date()
    release_id, payload = resale.snapshot_payload(manifest)
    with write_store(database) as connection:
        snapshot = resale.active_snapshot(connection)
        review_release(manifest, snapshot, today)
        area, target = manifest["area_id"], manifest["target"]
        current = latest_events(connection, area).get(target)
        if current and current[0] != "withdrawn" and current[1] == release_id:
            return release_id, False
        if connection.execute("SELECT 1 FROM resale_model_releases WHERE id = ?", (release_id,)).fetchone():
            raise ValueError("This release already exists. Use restore to reactivate it")
        connection.execute("""
            INSERT INTO resale_model_releases (id, area_id, target, snapshot_id, manifest) VALUES (?, ?, ?, ?, ?)
        """, (release_id, area, target, snapshot["snapshot_id"], payload))
        record_event(connection, release_id, "published")
    return release_id, True


def withdraw(database, target, reason):
    if target not in TARGETS:
        raise ValueError("Unknown resale target")
    reason = text_value(reason)
    with write_store(database) as connection:
        snapshot = resale.active_snapshot(connection)
        current = latest_events(connection, snapshot["area"]["id"]).get(target)
        if current is None:
            raise ValueError("No release exists for this target")
        if current[0] == "withdrawn":
            return current[1], False
        record_event(connection, current[1], "withdrawn", reason)
    return current[1], True


def restore(database, release_id, *, today=None):
    today = today or resale_audit.market_date()
    with write_store(database) as connection:
        row = connection.execute("SELECT manifest FROM resale_model_releases WHERE id = ?", (release_id,)).fetchone()
        if row is None:
            raise ValueError("Unknown resale release")
        manifest = json.loads(row[0])
        if resale.snapshot_payload(manifest)[0] != release_id:
            raise ValueError("Release integrity check failed")
        snapshot = resale.active_snapshot(connection)
        review_release(manifest, snapshot, today)
        current = latest_events(connection, manifest["area_id"]).get(manifest["target"])
        if current and current[0] != "withdrawn" and current[1] == release_id:
            return release_id, False
        record_event(connection, release_id, "restored")
    return release_id, True


def estimates(database, *, today=None):
    today = today or resale_audit.market_date()
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as connection, connection:
        connection.execute("BEGIN")
        snapshot = resale.active_snapshot(connection)
        events = latest_events(connection, snapshot["area"]["id"])
    audit = resale_audit.audit_snapshot(snapshot, as_of=today)
    for target, (action, release_id, payload, evidence_id) in events.items():
        if action == "withdrawn":
            reason, message = "withdrawn", "Estimate withdrawn"
        elif evidence_id != snapshot["snapshot_id"]:
            reason, message = "evidence_changed", "Estimate needs review after an evidence update"
        else:
            try:
                manifest = json.loads(payload)
                if resale.snapshot_payload(manifest)[0] != release_id or manifest["target"] != target:
                    raise ValueError("Release integrity check failed")
                if today > date_value(manifest["valid_through"]):
                    reason, message = "stale", "Estimate expired. See dated sales below"
                else:
                    audit[target] = {**review_release(manifest, snapshot, today), "release_id": release_id}
                    continue
            except VALIDATION_ERRORS:
                reason, message = "review_required", "Estimate needs review"
        audit[target] = resale_audit.withheld(
            today, status=reason, reason=reason, message=message, sources=audit[target]["sources"],
        )
    return snapshot, audit


def history(database):
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        if not connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'resale_model_events'").fetchone():
            return []
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute("""
            SELECT release.id AS release_id, release.area_id, release.target, release.snapshot_id,
                   event.action, event.recorded_at, event.reason
            FROM resale_model_events AS event
            JOIN resale_model_releases AS release ON release.id = event.release_id
            ORDER BY event.seq
        """)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path)
    parser.add_argument("--area", choices=resale.AREAS, default=resale.AREA["id"])
    commands = parser.add_subparsers(dest="command", required=True)
    publish_cmd = commands.add_parser("publish", help="Validate and publish a reviewed manifest")
    publish_cmd.add_argument("path", type=Path)
    withdraw_cmd = commands.add_parser("withdraw", help="Withdraw the active release for a target")
    withdraw_cmd.add_argument("target", choices=TARGETS)
    withdraw_cmd.add_argument("--reason", required=True)
    restore_cmd = commands.add_parser("restore", help="Restore an eligible release by its ID")
    restore_cmd.add_argument("release_id")
    commands.add_parser("status", help="Print the public estimate decisions")
    commands.add_parser("history", help="List the model release and withdrawal events")
    args = parser.parse_args()
    database = args.database or resale.area_database(resale.DB, args.area)
    try:
        if args.command == "status":
            print(json.dumps(estimates(database)[1], indent=2))
            return
        if args.command == "history":
            print(json.dumps(history(database), indent=2))
            return
        if args.command == "publish":
            result = publish(database, json.loads(args.path.read_text(encoding="utf-8-sig")))
        elif args.command == "withdraw":
            result = withdraw(database, args.target, args.reason)
        else:
            result = restore(database, args.release_id)
        print(json.dumps(dict(zip(("release_id", "changed"), result))))
    except (OSError, sqlite3.Error, *VALIDATION_ERRORS) as error:
        parser.exit(1, f"Resale release: {error}\n")


if __name__ == "__main__":
    main()
