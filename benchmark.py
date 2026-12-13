"""Reproduce the Phase 3 auction experiments and inspect Yapral evidence.

All auction prices are in INR crore per acre. This command runs retrospective
research against reviewed records and does not publish forecasts.
"""
import argparse
from collections import Counter
from datetime import date
from hashlib import sha256
import json
import math
from pathlib import Path
import sqlite3
from statistics import median
from urllib.parse import urlsplit

import resale

DATA = Path(__file__).resolve().parent / "data" / "auction-benchmark.json"
AWARDS = {"unknown", "registered", "first_payment_reported", "cancelled", "no_bid"}
UNSCORED = {"cancelled", "no_bid"}


def positive(value):
    return type(value) in (float, int) and math.isfinite(value) and value > 0


def is_https(value):
    if not isinstance(value, str):
        return False
    parsed = urlsplit(value)
    return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username


def load_dataset(path=DATA):
    contents = path.read_bytes()
    data = json.loads(contents)
    if data["unit"] != "INR crore per acre":
        raise ValueError("The benchmark requires INR crore per acre")
    if not isinstance(data["releases"], list) or not data["releases"]:
        raise ValueError("At least one release is required")
    as_of = date.fromisoformat(data["as_of"])
    seen_ids = set()
    for release in data["releases"]:
        name = release["id"]
        if name in seen_ids or release["area"] not in {"Kokapet", "Raidurg"}:
            raise ValueError(f"{name}: duplicate release or unexpected area")
        seen_ids.add(name)
        first = date.fromisoformat(release["first_session"])
        reported = date.fromisoformat(release["reported_by"])
        if not first <= reported <= as_of:
            raise ValueError(f"{name}: release dates are out of order")
        if not positive(release["reserve"]) or not release["sources"] or not all(map(is_https, release["sources"])):
            raise ValueError(f"{name}: missing reserve or valid links")
        seen_parcels = set()
        for plot in release["plots"]:
            parcel = plot["parcel"]
            bid = plot["reported_high"]
            award = plot["award"]
            if not parcel or parcel in seen_parcels:
                raise ValueError(f"{name}: duplicate or missing parcel")
            seen_parcels.add(parcel)
            if award not in AWARDS or (award != "unknown" and not is_https(plot.get("outcome_source"))):
                raise ValueError(f"{name}: missing or invalid award evidence")
            if award == "no_bid" and bid is not None:
                raise ValueError(f"{name}: no-bid attempt cannot have a reported high")
            if bid is not None and (not positive(bid) or bid < release["reserve"]):
                raise ValueError(f"{name}: invalid reported high bid")
            if award in {"registered", "first_payment_reported"} and bid is None:
                raise ValueError(f"{name}: expected reported high for this award observation")
        if not seen_parcels:
            raise ValueError(f"{name}: no attempt rows")
    return data, sha256(contents).hexdigest()


def score_plots(release):
    return [
        plot for plot in release["plots"]
        if plot["reported_high"] is not None and plot["award"] not in UNSCORED
    ]


def prior_release(releases, target, area):
    """Take the latest usable release whose results precede the first held-out session."""
    held_out = {plot["parcel"] for plot in target["plots"]}
    ordered = sorted(releases, key=lambda release: release["reported_by"], reverse=True)
    for release in ordered:
        if (release["area"] != area or release["id"] == target["id"] or
                release["reported_by"] >= target["first_session"]):
            continue
        candidates = [plot for plot in score_plots(release) if plot["parcel"] not in held_out]
        if candidates:
            return release, candidates
    return None, []


def score_pairs(pairs):
    errors = [(prediction - actual, actual) for prediction, actual in pairs]
    return {
        "mdape_pct": median(abs(error) / actual * 100 for error, actual in errors),
        "median_absolute_error": median(abs(error) for error, _ in errors),
        "median_signed_error": median(error for error, _ in errors),
    }


def metric(prediction, actuals):
    return {"prediction": prediction, **score_pairs([(prediction, actual) for actual in actuals])}


def evaluate(releases):
    folds = []
    for target in sorted(releases, key=lambda release: release["first_session"]):
        plots = score_plots(target)
        if not plots:
            continue
        actuals = [plot["reported_high"] for plot in plots]
        reserve = target["reserve"]
        prior, local = prior_release(releases, target, target["area"])
        transfer, outside = (None, [])
        if target["area"] == "Raidurg":
            transfer, outside = prior_release(releases, target, "Kokapet")
        if not local and not outside:
            continue
        scores = {"reserve": metric(reserve, actuals)}
        if local:
            previous = median(plot["reported_high"] for plot in local)
            scores["prior_local_median"] = metric(previous, actuals)
            scores["local_reserve_ratio"] = metric(reserve * previous / prior["reserve"], actuals)
        if outside:
            previous = median(plot["reported_high"] for plot in outside)
            scores["kokapet_reserve_ratio"] = metric(reserve * previous / transfer["reserve"], actuals)
        folds.append({
            "release": target["id"], "area": target["area"], "label": target["label"],
            "first_session": target["first_session"], "held_out_parcels": [plot["parcel"] for plot in plots],
            "n": len(plots), "held_out_median": median(actuals),
            "prior_release": prior["id"] if prior else None, "prior_n": len(local),
            "transfer_release": transfer["id"] if transfer else None, "transfer_n": len(outside),
            "scores": scores,
        })
    return folds


def resale_evidence(snapshot):
    candidates = [row for row in snapshot["observations"] if row["review_state"] == "candidate"]
    observed = [item["quarter"] for item in snapshot["coverage"] if item["candidate_count"]]
    observed_set = set(observed)
    pairs = [period for period in observed if f"{int(period[:4]) + 1:04d}{period[4:]}" in observed_set]
    return {
        "area": snapshot["area"]["name"],
        "candidate_histories": snapshot["candidate_count"],
        "quarter_count": len(snapshot["coverage"]),
        "observed_quarters": observed,
        "matching_quarters_one_year_apart": pairs,
        "latest_candidate": max((row["registered_date"] for row in candidates), default=None),
        "confirmed_vacant_candidates": sum(row["vacancy"] == "vacant" for row in candidates),
        "status": "blocked_pending_resale_evidence_and_reuse_review",
    }


def build_report(data, digest, snapshot, resale_source):
    releases = data["releases"]
    cohort_audit = {}
    for area in sorted({release["area"] for release in releases}):
        cohort = [release for release in releases if release["area"] == area]
        plots = [plot for release in cohort for plot in release["plots"]]
        cohort_audit[area] = {
            "releases": len(cohort), "attempts": len(plots), "distinct_parcels": len({row["parcel"] for row in plots}),
            "scoring_eligible_prices": sum(len(score_plots(release)) for release in cohort),
            "award_evidence": dict(Counter(row["award"] for row in plots)),
        }
    return {
        "as_of": data["as_of"], "unit": data["unit"], "dataset_sha256": digest,
        "evaluation": "retrospective by release; reported high bids only",
        "cohort_audit": cohort_audit, "folds": evaluate(releases),
        "release_verdicts": {
            "reported_high_bid": "research_only",
            "accepted_award_price": "blocked_pending_complete_award_records",
            "award_probability": "blocked_pending_complete_outcomes",
            "current_resale_rate": "blocked_pending_resale_evidence_and_reuse_review",
            "resale_12_month": "blocked_pending_resale_evidence_and_reuse_review",
        },
        "resale_source": resale_source, "resale": resale_evidence(snapshot),
    }


def markdown(report):
    columns = ("reserve", "prior_local_median", "local_reserve_ratio", "kokapet_reserve_ratio")
    lines = [
        f"Evidence cutoff {report['as_of']}. Monetary units are INR crore per acre.",
        "",
        "| Held-out release | Lots | Median bid | Reserve MdAPE | Prior local median MdAPE | Local reserve ratio MdAPE | Kokapet ratio transfer MdAPE |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for fold in report["folds"]:
        errors = [f"{fold['scores'][name]['mdape_pct']:.1f}%" if name in fold["scores"] else "—" for name in columns]
        values = [fold["area"] + " " + fold["label"], str(fold["n"]), f"{fold['held_out_median']:.3f}", *errors]
        lines.append("| " + " | ".join(values) + " |")
    verdict = report["resale"]
    lines.extend([
        "",
        f"{verdict['area']} has {verdict['candidate_histories']} candidate histories across "
        f"{len(verdict['observed_quarters'])} of {verdict['quarter_count']} reviewed quarters. "
        f"The latest candidate is {verdict['latest_candidate'] or 'unavailable'}.",
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    parser.add_argument("--database", type=Path, help="Audit an active Yapral snapshot instead of the checked-in seed")
    args = parser.parse_args()
    try:
        data, digest = load_dataset()
        if args.database:
            snapshot = resale.read_snapshot(args.database)
            source = snapshot["snapshot_id"]
        else:
            snapshot = resale.build_snapshot(resale.SEED, resale.SEED_END)
            source = "checked-in Yapral seed"
        report = build_report(data, digest, snapshot, source)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as error:
        parser.exit(1, f"Benchmark: {error}\n")
    print(json.dumps(report, ensure_ascii=True, indent=2) if args.format == "json" else markdown(report))


if __name__ == "__main__":
    main()
