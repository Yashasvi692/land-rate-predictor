"""Geographic scope and per-target coverage for the resale evidence map."""
import argparse
from collections import Counter
from datetime import date
import json
from math import isfinite
import sqlite3

import resale
import resale_audit
import resale_releases


GEOGRAPHY_VERSION = "2026-12-13-pilot-points-v1"
CORE_REFERENCE = "https://sgf.telangana.gov.in/Assets/ADMIN_NEW_COMMISINERATES_MAP_FINAL.pdf#page=1"
LOCATIONS = {
    "yapral": {"ward_reference": "189 · Yapral"},
    "kapra-vampuguda": {
        "lat": 17.4980, "lng": 78.5684,
        "locationSource": "https://www.fallingrain.com/world/IN/02/Wampugudem.html",
        "aliases": ["Vampu Guda", "Wampugudem", "Khapra"],
        "ambiguous_aliases": ["Vampuguda", "Vampu Guda"],
        "ambiguity_note": "Select Kapra, Medchal–Malkajgiri for these records. Vampuguda in Kadthal is a different locality.",
        "ward_reference": "13 · Vampuguda",
    },
    "ameenapur": {
        "areaLabel": "Ameenapur revenue village · Ameenpur mandal · Sangareddy",
        "lat": 17.52383, "lng": 78.3242,
        "locationSource": "https://mapcarta.com/N5605051509",
        "aliases": ["Ameenpur", "Aminpur"],
        "ward_reference": "271 · Ameenpur",
    },
}


def geography(area_id):
    area, _ = resale_audit.REVIEWED_SEEDS[area_id]
    return {
        **area, "scope_source": area["locationSource"], "precision": "Approximate locality point",
        "geography_version": GEOGRAPHY_VERSION, "boundary_version": None,
        "ward_intersection": "unmeasured", "land_use_mask": "unavailable",
        "region": "hyderabad_core", "region_source": CORE_REFERENCE,
        **LOCATIONS[area_id],
    }


def area_evidence(area_id, *, database=None, as_of=None):
    """Read a per-area active store when present, with reviewed seeds for new areas."""
    local = resale.area_database(database, area_id) if database is not None else None
    if local is not None and (area_id == resale.AREA["id"] or local.exists()):
        snapshot, audit = resale_releases.estimates(local, today=as_of)
    else:
        snapshot = resale_audit.seed_snapshot(area_id)
        audit = resale_audit.audit_snapshot(snapshot, as_of=as_of)
    if snapshot["area"]["id"] != area_id:
        raise ValueError("Snapshot belongs to a different resale area")
    return snapshot, {**audit, "area": geography(area_id)}


def coverage_matrix(*, database=None, as_of=None):
    as_of = as_of or resale_audit.market_date()
    areas = []
    for area_id in LOCATIONS:
        try:
            _, audit = area_evidence(area_id, database=database, as_of=as_of)
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
            if database is None:
                raise
            unavailable = resale_audit.withheld(
                as_of, status="unavailable", reason="evidence_unavailable", message="Evidence temporarily unavailable",
            )
            audit = {"area": geography(area_id), "snapshot_id": None, "coverage": [], "summary": None,
                     **{target: unavailable for target in resale_releases.TARGETS}}
        summary = audit["summary"]
        periods = audit["coverage"]
        states = Counter(row["state"] for row in periods)
        area = {
            "area": audit["area"], "land_class": resale_audit.LAND_CLASS, "snapshot_id": audit["snapshot_id"],
            "first_quarter": periods[0]["quarter"] if periods else None,
            "last_quarter": periods[-1]["quarter"] if periods else None,
            "observed_quarters": summary["observed_quarters"] if summary else None,
            "unknown_quarters": [row["quarter"] for row in periods if row["state"] == "unknown"] if summary else None,
            "complete_extract_quarters": states["complete"] + states["verified_no_candidates"] if summary else None,
            "candidate_histories": summary["candidate_histories"] if summary else None,
            "latest_candidate_date": summary["latest_candidate_date"] if summary else None,
            "targets": [],
        }
        for target in resale_releases.TARGETS:
            decision = audit[target]
            evaluation = decision.get("evaluation", {})
            area["targets"].append({
                "target": target,
                **{key: decision[key] for key in ("status", "reason", "message", "comparable_count", "sources")},
                "evaluation_start": evaluation.get("test_start"), "evaluation_end": evaluation.get("test_end"),
                "evaluation_source": evaluation.get("report_url"),
            })
        areas.append(area)
    return {"as_of": as_of.isoformat(), "geography_version": GEOGRAPHY_VERSION, "areas": areas}


def ring_location(point, ring):
    """Return inside, outside or edge for a reviewed WGS84 ring."""
    x, y = point
    inside = False
    for (ax, ay), (bx, by) in zip(ring, ring[1:]):
        if ax == bx and ay == by:
            continue
        cross = (x - ax) * (by - ay) - (y - ay) * (bx - ax)
        if (min(ax, bx) <= x <= max(ax, bx) and min(ay, by) <= y <= max(ay, by)
                and abs(cross) < 1e-12):
            return "edge"
        if (ay > y) != (by > y) and x < ax + (bx - ax) * (y - ay) / (by - ay):
            inside = not inside
    return "inside" if inside else "outside"


def boundary_covers(point, geometry):
    polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    for shell, *holes in polygons:
        if ring_location(point, shell) != "outside" and all(ring_location(point, hole) != "inside" for hole in holes):
            return True
    return False


def locate(lat, lng):
    if not (isfinite(lat) and isfinite(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
        raise ValueError("Provide valid latitude and longitude")
    matches = []
    for area_id, config in LOCATIONS.items():
        boundary = config.get("geometry")
        if config.get("boundary_version") and boundary and boundary_covers((lng, lat), boundary):
            area = geography(area_id)
            matches.append({key: area[key] for key in ("id", "name", "precision", "boundary_version")})
    status = {0: "unmapped", 1: "matched"}.get(len(matches), "ambiguous")
    return {"status": status, "areas": matches}


def main():
    parser = argparse.ArgumentParser(description="Reproduce the resale coverage matrix from the reviewed seeds")
    parser.add_argument("--as-of", type=date.fromisoformat, default=resale_audit.market_date())
    args = parser.parse_args()
    print(json.dumps(coverage_matrix(as_of=args.as_of), indent=2))


if __name__ == "__main__":
    main()
