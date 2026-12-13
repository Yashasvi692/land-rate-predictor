"""Freeze research high-bid estimates before auction sessions and score reported outcomes."""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
from statistics import median

import auctions
import benchmark
import resale


DB = resale.ROOT / "auction_shadow.sqlite3"
MODEL = "prior-local-reserve-ratio-v1"
UNIT = "inr_crore_per_acre"
COHORT_ISSUERS = {"Kokapet": {"HMDA"}, "Raidurg": {"TGIIC", "HMDA"}}
STATES = {"unknown", "no_bid", "high_bid_reported", "rejected", "accepted", "cancelled", "defaulted", "paid", "registered"}
CONFIRMED_AWARDS = {"accepted", "paid", "registered", "defaulted"}


def identity(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._/-]{0,119}", value):
        raise ValueError(f"Invalid {label}")
    return value


def timestamp(value):
    moment = datetime.fromisoformat(value)
    if moment.utcoffset() is None or "T" not in value:
        raise ValueError("Use a timestamp with a UTC offset")
    return moment.astimezone(timezone.utc)


def notice_lots(notice):
    identity(notice["release_id"], "release ID")
    if (not benchmark.is_https(notice["notice_url"]) or not isinstance(notice["notice_version"], str)
            or not notice["notice_version"].strip()):
        raise ValueError("Link the reviewed version of the issuer notice")
    published = timestamp(notice["notice_published_at"])
    lots = notice["lots"]
    if not isinstance(lots, list) or not lots or type(notice["lot_count"]) is not int or notice["lot_count"] != len(lots):
        raise ValueError("Include the complete issuer release and the advertised lot count")
    starts = {}
    parcels = set()
    for lot in lots:
        attempt = identity(lot["attempt_id"], "attempt ID")
        parcel = identity(lot["parcel_id"], "parcel ID")
        if attempt in starts or parcel in parcels:
            raise ValueError("Duplicate attempt or parcel in the release")
        starts[attempt] = timestamp(lot["starts_at"])
        parcels.add(parcel)
        previous = lot.get("prior_attempt_id")
        if previous is not None and identity(previous, "prior attempt ID") == attempt:
            raise ValueError("A reoffer must have a new attempt ID")
    if published > min(starts.values()):
        raise ValueError("The notice must predate the first session")
    return starts, published


def candidate_lots(notice, earliest, captured, data):
    observed_by = captured.astimezone(auctions.IST).date().isoformat()
    # Historical result dates have day precision. Omit same-day reports.
    history = [release for release in data["releases"] if release["reported_by"] < observed_by]
    target = {
        "id": notice["release_id"], "first_session": earliest.astimezone(auctions.IST).date().isoformat(),
        "plots": [{"parcel": lot["parcel_id"]} for lot in notice["lots"]],
    }
    records = []
    for lot in notice["lots"]:
        area = lot["area"]
        reserve = lot.get("reserve")
        record = {"attempt_id": lot["attempt_id"], "parcel_id": lot["parcel_id"], "prediction": None}
        if notice["issuer"] not in COHORT_ISSUERS.get(area, set()):
            record["reason"] = "outside_reviewed_cohort"
        elif (lot.get("comparable") is not True or not str(lot.get("comparison_note") or "").strip()
              or lot.get("unit") != UNIT or not benchmark.positive(reserve)
              or not benchmark.positive(lot.get("area_acres"))):
            record["reason"] = "terms_or_scale_unverified"
        else:
            prior, plots = benchmark.prior_release(history, target, area)
            if prior is None:
                record["reason"] = "no_preexisting_local_benchmark"
            else:
                local = median(plot["reported_high"] for plot in plots)
                record.update(
                    prediction=reserve * (local / prior["reserve"]), reason=None,
                    reserve=reserve, prior_local_median=local, training_release=prior["id"],
                    training_parcels=[plot["parcel"] for plot in plots],
                )
        records.append(record)
    return records


@contextmanager
def write_store(database):
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS shadow_captures (
                release_id TEXT PRIMARY KEY, notice_hash TEXT NOT NULL, payload TEXT NOT NULL
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS shadow_outcomes (
                seq INTEGER PRIMARY KEY, release_id TEXT NOT NULL REFERENCES shadow_captures(release_id),
                attempt_id TEXT NOT NULL, digest TEXT NOT NULL,
                source_time TEXT NOT NULL, recorded_at TEXT NOT NULL, payload TEXT NOT NULL,
                UNIQUE(release_id, attempt_id, digest)
            )
        """)
        yield connection


def capture(database, notice, *, now=None):
    starts, published = notice_lots(notice)
    first = min(starts.values())
    digest, _ = resale.snapshot_payload(notice)
    identifier = notice["release_id"]
    with write_store(database) as connection:
        previous = connection.execute("SELECT notice_hash, payload FROM shadow_captures WHERE release_id = ?",
                                      (identifier,)).fetchone()
        if previous:
            if previous[0] != digest:
                raise ValueError("A capture already exists. Its original notice and predictions are retained")
            return json.loads(previous[1]), False
        captured = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        if not published <= captured < first:
            raise ValueError("Capture must follow public notice and precede the first session")
        data, dataset_hash = benchmark.load_dataset()
        if any(release["id"] == identifier for release in data["releases"]):
            raise ValueError("A historical release cannot be captured prospectively")
        predictions = candidate_lots(notice, first, captured, data)
        if all(row["prediction"] is None for row in predictions):
            raise ValueError("No lots qualify for the audited prospective cohort")
        payload = {
            "target": "reported_high_bid", "research_only": True, "model_version": MODEL,
            "benchmark_sha256": dataset_hash, "notice_sha256": digest, "captured_at": captured.isoformat(),
            "first_session": first.astimezone(auctions.IST).isoformat(), "unit": UNIT,
            "notice": notice, "predictions": predictions,
        }
        connection.execute(
            "INSERT INTO shadow_captures (release_id, notice_hash, payload) VALUES (?, ?, ?)",
            (identifier, digest, json.dumps(payload, ensure_ascii=False, allow_nan=False)),
        )
    return payload, True


def read_capture(connection, release_id):
    row = connection.execute("SELECT payload FROM shadow_captures WHERE release_id = ?", (release_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown auction capture")
    return json.loads(row[0])


def review_outcome(result, lot, recorded):
    known = timestamp(result["source_published_at"])
    state = result["state"]
    if state not in STATES or not benchmark.is_https(result["source_url"]):
        raise ValueError("Record an explicit outcome state and HTTPS source link")
    if known > recorded or (known < timestamp(lot["starts_at"]) and state != "cancelled"):
        raise ValueError("Outcome dates must match publication and the lot session")
    high, accepted = result["reported_high"], result["accepted_price"]
    if high is not None and (not benchmark.positive(high) or state == "no_bid"):
        raise ValueError("Invalid reported high bid for this outcome")
    if state == "high_bid_reported" and high is None:
        raise ValueError("A reported-high outcome requires a recorded bid")
    if high is not None and known < timestamp(lot["starts_at"]):
        raise ValueError("A bid cannot precede its auction session")
    if accepted is not None and (state not in CONFIRMED_AWARDS or not benchmark.positive(accepted)):
        raise ValueError("An accepted price requires documented award evidence")
    if any(value is not None for value in (high, accepted)):
        if not lot.get("unit") or result.get("unit") != lot["unit"]:
            raise ValueError("Outcome amounts must use the documented reserve price basis")
        reserve = lot.get("reserve")
        if benchmark.positive(reserve) and any(value is not None and value < reserve for value in (high, accepted)):
            raise ValueError("Outcome amounts must meet the advertised reserve")
    return known


def append_outcome(database, release_id, result, *, now=None):
    with write_store(database) as connection:
        capture_record = read_capture(connection, release_id)
        lots = {lot["attempt_id"]: lot for lot in capture_record["notice"]["lots"]}
        attempt = result["attempt_id"]
        if attempt not in lots:
            raise ValueError("Outcome does not match a captured attempt")
        recorded = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        if recorded < timestamp(capture_record["captured_at"]):
            raise ValueError("Outcome review precedes the capture")
        known = review_outcome(result, lots[attempt], recorded)
        if known < timestamp(capture_record["notice"]["notice_published_at"]):
            raise ValueError("Outcome predates the issuer notice")
        digest, payload = resale.snapshot_payload(result)
        existing = connection.execute("""
            SELECT seq FROM shadow_outcomes WHERE release_id = ? AND attempt_id = ? AND digest = ?
        """, (release_id, attempt, digest)).fetchone()
        if existing:
            return existing[0], False
        last = connection.execute("""
            SELECT seq, source_time, recorded_at FROM shadow_outcomes
            WHERE release_id = ? AND attempt_id = ? ORDER BY seq DESC LIMIT 1
        """, (release_id, attempt)).fetchone()
        if (result.get("supersedes") != (last[0] if last else None)
                or (last and (known < timestamp(last[1]) or recorded < timestamp(last[2])))):
            raise ValueError("Revisions must link to the latest outcome and preserve chronological order")
        cursor = connection.execute("""
            INSERT INTO shadow_outcomes (release_id, attempt_id, digest, source_time, recorded_at, payload)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (release_id, attempt, digest, known.isoformat(), recorded.isoformat(), payload))
        return cursor.lastrowid, True


def report(database, release_id, *, as_of=None):
    as_of = (as_of or datetime.now(timezone.utc)).astimezone(timezone.utc)
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as connection, connection:
        connection.execute("BEGIN")
        frozen = read_capture(connection, release_id)
        if as_of < timestamp(frozen["captured_at"]):
            raise ValueError("Report date precedes the original capture")
        rows = connection.execute("""
            SELECT seq, attempt_id, recorded_at, payload FROM shadow_outcomes
            WHERE release_id = ? ORDER BY seq
        """, (release_id,)).fetchall()

    histories = {row["attempt_id"]: [] for row in frozen["predictions"]}
    for revision, attempt, seen, payload in rows:
        if timestamp(seen) <= as_of:
            histories[attempt].append({**json.loads(payload), "revision": revision, "recorded_at": seen})
    results = []
    scores = {name: [] for name in ("prediction", "reserve", "prior_local_median")}
    for prediction in frozen["predictions"]:
        history = histories[prediction["attempt_id"]]
        result = history[-1] if history else {}
        state, high = result.get("state", "unknown"), result.get("reported_high")
        scored = (prediction["prediction"] is not None and high is not None
                  and state not in {"no_bid", "cancelled", "rejected"} and result.get("unit") == UNIT)
        results.append({
            **prediction, "state": state, "reported_high": high, "accepted_price": result.get("accepted_price"),
            "scored": scored, "outcomes": history,
        })
        if scored:
            for name, pairs in scores.items():
                pairs.append((prediction[name], high))
    return {
        **frozen, "as_of": as_of.isoformat(), "results": results,
        "n_scored": len(scores["prediction"]),
        "scores": {name: benchmark.score_pairs(pairs) for name, pairs in scores.items() if pairs},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DB)
    commands = parser.add_subparsers(dest="command", required=True)
    take = commands.add_parser("capture", help="Freeze predictions for a reviewed auction notice")
    take.add_argument("notice", type=Path)
    append = commands.add_parser("outcome", help="Append a sourced result or revision")
    append.add_argument("release_id")
    append.add_argument("result", type=Path)
    show = commands.add_parser("report", help="Replay the frozen release and score reviewed outcomes")
    show.add_argument("release_id")
    show.add_argument("--as-of", type=timestamp)
    args = parser.parse_args()
    try:
        if args.command == "capture":
            payload, changed = capture(args.database, json.loads(args.notice.read_text(encoding="utf-8-sig")))
            result = {"changed": changed, "capture": payload}
        elif args.command == "outcome":
            revision, changed = append_outcome(args.database, args.release_id,
                                               json.loads(args.result.read_text(encoding="utf-8-sig")))
            result = {"revision": revision, "changed": changed}
        else:
            result = report(args.database, args.release_id, as_of=args.as_of)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, sqlite3.Error, TypeError, ValueError, KeyError) as error:
        parser.exit(1, f"Auction research: {error}\n")


if __name__ == "__main__":
    main()
