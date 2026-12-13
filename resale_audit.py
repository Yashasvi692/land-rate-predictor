"""Audit a reviewed resale snapshot and optional official quarterly series."""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

import resale


IST = timezone(timedelta(hours=5, minutes=30), "IST")
LAND_CLASS = "vacant_residential_resale"
VAMPUGUDA = {
    "id": "kapra-vampuguda", "name": "Kapra/Vampuguda",
    "areaLabel": "Vampuguda locality · Kapra mandal · Medchal–Malkajgiri",
    "precision": "Locality matched through deed references",
    "locationSource": "https://medchal-malkajgiri.telangana.gov.in/village-panchayats/",
}
AMEENAPUR = {
    "id": "ameenapur", "name": "Ameenapur",
    "areaLabel": "Ameenapur revenue village · Ameenapur mandal · Sangareddy",
    "precision": "Revenue village matched through deed references",
    "locationSource": "https://www.hmda.gov.in/wp-content/uploads/2020/07/Stray-Bits-Layout-02-11-2026.pdf#page=8",
}
REVIEWED_SEEDS = {
    resale.AREA["id"]: (resale.AREA, resale.SEED),
    VAMPUGUDA["id"]: (VAMPUGUDA, resale.ROOT / "data" / "kapra-vampuguda-sales.csv"),
    AMEENAPUR["id"]: (AMEENAPUR, resale.ROOT / "data" / "ameenapur-sales.csv"),
}
# The three historical auction locations shown by the explorer also have known area IDs.
AUCTION_AREAS = {
    "mokila": "Mokila",
    "bachupally": "Bachupally",
    "medipally": "Medipally",
}


def market_date():
    return datetime.now(IST).date()


def annual_windows(periods):
    """Find exact year-ahead comparisons and the subset with disjoint endpoints."""
    observed = set(periods)
    windows = []
    independent = []
    for start in sorted(observed):
        end = f"{int(start[:4]) + 1:04d}{start[4:]}"
        if end in observed:
            window = [start, end]
            windows.append(window)
            if not independent or start > independent[-1][1]:
                independent.append(window)
    return windows, independent


def withheld(as_of, *, status, reason, message, sources=()):
    return {
        "status": status, "reason": reason, "message": message, "as_of": as_of.isoformat(),
        "latest_comparable_date": None, "comparable_count": 0, "sources": list(sources),
        "estimate": None,
    }


def audit_snapshot(snapshot, *, as_of=None):
    as_of = as_of or market_date()
    periods = [row["quarter"] for row in snapshot["coverage"]]
    if not periods or periods[-1] >= resale.quarter(as_of):
        raise ValueError("Audit date must follow the last completed quarter in the deed snapshot")

    observations = snapshot["observations"]
    candidates = resale.latest_candidates(observations, periods)
    window = set(periods)
    reviewed_by_quarter = Counter(
        row["quarter"] for row in observations if row["review_state"] == "candidate" and row["quarter"] in window
    )
    reviewed = Counter(row["review_state"] for row in observations)
    latest_by_quarter = Counter(row["quarter"] for row in candidates)
    coverage = []
    for row in snapshot["coverage"]:
        period = row["quarter"]
        count = reviewed_by_quarter[period]
        if row["extract_status"] == "complete":
            state = "complete" if count else "verified_no_candidates"
        else:
            state = "partial_sample" if count else "unknown"
        coverage.append({
            "quarter": period, "state": state, "candidate_count": latest_by_quarter[period],
            "reviewed_candidate_deeds": count,
        })

    observed = sorted(latest_by_quarter)
    windows, independent = annual_windows(observed)
    vacant = sum(row["vacancy"] == "vacant" for row in candidates)
    unknown_vacancy = sum(row["vacancy"] == "unverified" for row in candidates)
    sources = [
        {"observation_id": row["id"], "url": row["source_url"], "locator": row["source_locator"]}
        for row in candidates
    ]
    current = withheld(
        as_of, status="insufficient_evidence", reason="no_confirmed_vacant_comparables",
        message="Insufficient recent comparable sales", sources=sources,
    )
    trend = withheld(
        as_of, status="insufficient_evidence", reason="insufficient_comparable_quarters",
        message="Insufficient comparable quarters", sources=sources,
    )
    # Phase 1 snapshots are reviewed citations. They don't attest to reuse or a validated segment.
    if vacant:
        current = withheld(
            as_of, status="review_required", reason="deed_reuse_and_eligibility_unverified",
            message="Comparable sales need further review", sources=sources,
        )
    if len(independent) >= 2 and vacant:
        trend = withheld(
            as_of, status="review_required", reason="quarter_eligibility_unverified",
            message="Comparable quarters need further review", sources=sources,
        )
    elif len(independent) >= 2:
        trend = withheld(
            as_of, status="insufficient_evidence", reason="no_confirmed_vacant_comparables",
            message="Insufficient verified vacant-plot sales across quarters", sources=sources,
        )

    snapshot_id = snapshot.get("snapshot_id") or resale.snapshot_payload(snapshot)[0]
    return {
        "area": snapshot["area"], "land_class": LAND_CLASS, "snapshot_id": snapshot_id,
        "as_of": as_of.isoformat(), "current_rate": current, "resale_12m": trend,
        "summary": {
            "records_reviewed": len(observations), "record_counts": dict(sorted(reviewed.items())),
            "candidate_histories": len(candidates), "candidate_observation_ids": [row["id"] for row in candidates],
            "confirmed_vacant_candidates": vacant, "unverified_vacancy": unknown_vacancy,
            "latest_candidate_date": candidates[0]["registered_date"] if candidates else None,
            "observed_quarters": observed, "reviewed_quarters": len(periods),
            "candidate_year_windows": windows, "disjoint_candidate_year_windows": independent,
            "deed_model_reuse": "unverified",
        },
        "coverage": coverage,
    }


def outside_pilot(area_id, *, as_of=None):
    as_of = as_of or market_date()
    target = withheld(
        as_of, status="not_covered", reason="no_reviewed_resale_snapshot",
        message="No reviewed resale evidence for this locality",
    )
    return {
        "area": {"id": area_id, "name": AUCTION_AREAS[area_id]}, "land_class": LAND_CLASS,
        "as_of": as_of.isoformat(), "snapshot_id": None, "summary": None, "coverage": [],
        "current_rate": target, "resale_12m": target,
    }


def audit_aggregate(path, *, as_of, area_id=resale.AREA["id"]):
    """Validate one official area/size-band series without publishing its values."""
    series = json.loads(path.read_text(encoding="utf-8-sig"), parse_float=Decimal)
    if (
        series["area_id"] != area_id or series["land_class"] != LAND_CLASS
        or series["unit"] != "inr_per_sq_yd" or series["statistic"] != "median_unit_consideration"
        or not series["boundary_version"].strip()
    ):
        raise ValueError(f"Expected a versioned vacant-residential series for {area_id} of median consideration per sq yd")
    low, high = map(positive_decimal, series["size_band_sq_yd"])
    if low >= high:
        raise ValueError("Size band must give an increasing range in sq yd")

    source = series["source"]
    url = urlsplit(source["url"])
    rights = source["reuse"]
    known_on = date.fromisoformat(source["known_on"])
    if (
        url.scheme != "https" or not url.hostname or url.username or url.password
        or not source["version"].strip() or known_on.isoformat() != source["known_on"] or known_on > as_of
        or set(rights) != {"storage", "analysis", "public_display"}
        or set(rights.values()) - {"approved", "unknown", "denied"}
    ):
        raise ValueError("Provide a dated HTTPS source, version and reviewed reuse permissions")

    through_year = as_of.year
    through_number = (as_of.month - 1) // 3
    if through_number == 0:
        through_year -= 1
        through_number = 4
    last_completed = f"{through_year:04d}-Q{through_number}"
    # Only the period and coverage state leave the intake audit.
    states = {period: "missing" for period in resale.quarters(last_completed, as_of=as_of)}
    seen = set()
    for row in series["quarters"]:
        period, state = row["quarter"], row["status"]
        if period not in states or period in seen or period >= resale.quarter(known_on):
            raise ValueError(f"Duplicate, unclosed or unavailable aggregate quarter: {period}")
        count = row.get("count")
        median, p25, p75 = (row.get(key) for key in ("median", "p25", "p75"))
        if state == "observed":
            if type(count) is not int or count <= 0:
                raise ValueError(f"{period}: observed cells need a positive count")
            center = positive_decimal(median)
            if (p25 is not None and positive_decimal(p25) > center) or (p75 is not None and positive_decimal(p75) < center):
                raise ValueError(f"{period}: percentiles must bracket the median")
        elif state == "verified_zero":
            if type(count) is not int or count != 0 or any(value is not None for value in (median, p25, p75)):
                raise ValueError(f"{period}: a verified zero needs count 0 and blank rates")
        elif state in {"partial", "suppressed", "missing"}:
            if any(value is not None for value in (count, median, p25, p75)):
                raise ValueError(f"{period}: {state} cells must leave values blank")
        else:
            raise ValueError(f"{period}: unknown aggregate status {state}")
        states[period] = state
        seen.add(period)
    analyzable = rights["storage"] == rights["analysis"] == "approved"
    comparable = [period for period, state in states.items() if state == "observed" and analyzable]
    _, independent = annual_windows(comparable)
    return {
        "scope": "village_size_band", "area_id": series["area_id"], "land_class": series["land_class"],
        "boundary_version": series["boundary_version"], "size_band_sq_yd": [str(low), str(high)],
        "source": {"url": source["url"], "version": source["version"], "known_on": known_on.isoformat(), "reuse": rights},
        "status": "ready_for_coverage_review" if analyzable else "citation_only",
        "observed_quarters": sum(state == "observed" for state in states.values()),
        "comparable_quarters": comparable, "disjoint_annual_windows": independent,
        "coverage": [{"quarter": period, "state": state} for period, state in states.items()],
    }


def positive_decimal(value):
    try:
        amount = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError("Expected a positive number for the rate or plot-size bound") from error
    if not amount.is_finite() or amount <= 0:
        raise ValueError("Expected a positive number for the rate or plot-size bound")
    return amount


def seed_snapshot(area_id):
    area, path = REVIEWED_SEEDS[area_id]
    return resale.build_snapshot(path, resale.SEED_END, area=area)


def compare_seeds(*, as_of=None):
    """Compare the checked-in samples over the same completed-quarter window."""
    as_of = as_of or market_date()
    fields = (
        "records_reviewed", "candidate_histories", "confirmed_vacant_candidates",
        "unverified_vacancy", "latest_candidate_date", "observed_quarters",
        "candidate_year_windows", "disjoint_candidate_year_windows", "deed_model_reuse",
    )
    areas = []
    for area_id in REVIEWED_SEEDS:
        audit = audit_snapshot(seed_snapshot(area_id), as_of=as_of)
        summary = audit["summary"]
        states = Counter(row["state"] for row in audit["coverage"])
        areas.append({
            "area_id": area_id, "name": audit["area"]["name"], "snapshot_id": audit["snapshot_id"],
            **{field: summary[field] for field in fields},
            "observed_quarter_count": len(summary["observed_quarters"]),
            "unknown_quarters": states["unknown"],
            "complete_extract_quarters": states["complete"] + states["verified_no_candidates"],
            "current_rate": {key: audit["current_rate"][key] for key in ("status", "reason", "comparable_count")},
            "resale_12m": {key: audit["resale_12m"][key] for key in ("status", "reason", "comparable_count")},
        })
    return {
        "as_of": as_of.isoformat(), "land_class": LAND_CLASS, "first_quarter": resale.START,
        "last_quarter": resale.SEED_END, "quarter_count": len(resale.quarters(resale.SEED_END, as_of=as_of)),
        "areas": areas,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    dataset = parser.add_mutually_exclusive_group()
    dataset.add_argument("--database", type=Path, help="Audit this active SQLite snapshot instead of a checked-in seed")
    dataset.add_argument("--area", choices=REVIEWED_SEEDS, help="Select a checked-in audit area (default: yapral)")
    dataset.add_argument("--compare", action="store_true", help="Compare all checked-in samples over the common window")
    parser.add_argument("--as-of", type=date.fromisoformat, default=market_date(), help="Audit date in YYYY-MM-DD")
    parser.add_argument("--aggregates", type=Path, help="Review a single prepared official quarterly series")
    args = parser.parse_args()
    if args.compare and args.aggregates:
        parser.error("--aggregates requires a single audited area")
    try:
        if args.compare:
            report = compare_seeds(as_of=args.as_of)
        else:
            snapshot = (resale.read_snapshot(args.database) if args.database
                        else seed_snapshot(args.area or resale.AREA["id"]))
            report = audit_snapshot(snapshot, as_of=args.as_of)
            if args.aggregates:
                report["aggregate_review"] = audit_aggregate(
                    args.aggregates, as_of=args.as_of, area_id=snapshot["area"]["id"],
                )
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, AttributeError) as error:
        parser.exit(1, f"Resale audit: {error}\n")
    print(json.dumps(report, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
