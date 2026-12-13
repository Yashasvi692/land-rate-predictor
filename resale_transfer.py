"""Preflight geographic transfer and prepare leakage-safe splits for reviewed sales."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
from statistics import median

import benchmark
import resale
import resale_audit
from resale_releases import date_value, positive_integer


def seed_preflight(holdout, *, as_of):
    comparison = resale_audit.compare_seeds(as_of=as_of)
    training = [row for row in comparison["areas"] if row["area_id"] != holdout]
    testing = next(row for row in comparison["areas"] if row["area_id"] == holdout)
    return {
        "as_of": as_of.isoformat(), "land_class": comparison["land_class"],
        "training_areas": training, "holdout_area": testing,
        "current_rate": {"status": "blocked", "reason": "no_approved_deed_comparables", "scores": None},
        "resale_12m": {
            "status": "blocked", "scores": None,
            "reason": "no_disjoint_year_ahead_observations" if not testing["disjoint_candidate_year_windows"]
            else "no_approved_quarterly_series",
        },
    }


def linked_holdings(rows):
    """Connect parcel, parent, deed and acquisition identifiers across areas."""
    parents = {}

    def root(key):
        parents.setdefault(key, key)
        while parents[key] != key:
            parents[key] = parents[parents[key]]
            key = parents[key]
        return key

    for row in rows:
        group = root(("parcel", row["parcel_id"]))
        for kind, value in (("parcel", row.get("parent_parcel_id")), ("deed", row["id"]),
                            ("acquisition", row.get("independent_group"))):
            if value:
                parents[root((kind, value))] = group
    groups = defaultdict(list)
    for row in rows:
        groups[root(("parcel", row["parcel_id"]))].append(row)
    return groups.values()


def prepare_splits(plan, rows, *, as_of):
    """Apply a frozen protocol to parsed deeds with recorded row-level eligibility and reuse."""
    training, holdout = set(plan["training_areas"]), plan["holdout_area"]
    if not training or holdout in training or plan["land_class"] != resale_audit.LAND_CLASS:
        raise ValueError("Use a separate holdout area and the same vacant residential resale class")
    frozen, trained, calibrated, first, last = map(date_value, (
        plan["frozen_on"], plan["trained_through"], plan["calibrated_through"], plan["test_start"], plan["test_end"],
    ))
    if not (trained < calibrated < first <= last <= as_of and frozen < first):
        raise ValueError("Freeze the protocol before the test and use chronological training, calibration and test dates")
    low, high = map(resale_audit.positive_decimal, plan["size_band_sq_yd"])
    if low >= high:
        raise ValueError("Use one increasing plot-size band for all splits")
    mins = {key: positive_integer(plan["minimum_groups"][key])
            for key in ("fit", "calibration", "local_baseline", "test")}
    partitions = {key: [] for key in mins}
    exclusions = Counter()
    eligible_for_areas = [row for row in rows if row["area_id"] == holdout or row["area_id"] in training]

    def role(row):
        if (row["review_state"] != "candidate" or row["price_kind"] != "sale_deed" or row["vacancy"] != "vacant"
                or row.get("land_class") != plan["land_class"] or not row.get("rate_inr_per_sq_yd")
                or not row.get("independent_group")
                or any(row.get("reuse", {}).get(key) != "approved" for key in ("storage", "analysis"))
                or not row.get("first_public_on")):
            return None
        day, known = map(date_value, (row["registered_date"], row["first_public_on"]))
        size = Decimal(row["area"]) * resale.SQ_YD_FACTORS[row["area_unit"]]
        if not (low <= size <= high and day <= known <= as_of and Decimal(row["rate_inr_per_sq_yd"]) > 0):
            return None
        if row["area_id"] == holdout:
            if first <= day <= last:
                return "test"
            if day <= calibrated and known <= calibrated:
                return "local_baseline"
        else:
            if day <= trained and known <= trained:
                return "fit"
            if trained < day <= calibrated and known <= calibrated:
                return "calibration"
        return None

    for group in linked_holdings(eligible_for_areas):
        # Any registry deed attributed to two scopes needs geographic reconciliation first.
        areas_by_deed = defaultdict(set)
        for row in group:
            areas_by_deed[row["id"]].add(row["area_id"])
        if any(len(areas) > 1 for areas in areas_by_deed.values()):
            exclusions["ambiguous_deed_area"] += len(group)
            continue
        assigned = [(role(row), row) for row in group]
        eligible = [(partition, row) for partition, row in assigned if partition is not None]
        exclusions["outside_frozen_cohort"] += len(group) - len(eligible)
        used = {partition for partition, _ in eligible}
        if len(used) > 1:
            exclusions["shared_holding_across_splits"] += len(eligible)
        elif eligible:
            partition, latest = max(eligible, key=lambda item: (item[1]["registered_date"], item[1]["id"]))
            partitions[partition].append(latest)
            exclusions["linked_records_within_split"] += len(eligible) - 1
    return {
        "partitions": {key: sorted(group, key=lambda row: (row["registered_date"], row["id"]))
                       for key, group in partitions.items()},
        "exclusions": {key: count for key, count in sorted(exclusions.items()) if count},
        "current_rate": {"status": "ready_to_evaluate" if all(len(partitions[key]) >= minimum for key, minimum in mins.items())
                         else "blocked"},
    }


def compare_current_baselines(split):
    """Score the transferred and local medians on identical later sales in one size band."""
    if split["current_rate"]["status"] != "ready_to_evaluate":
        return {"status": "blocked", "scores": None}
    partitions = split["partitions"]
    rates = {part: [float(row["rate_inr_per_sq_yd"]) for row in partitions[part]]
             for part in ("fit", "local_baseline", "test")}
    return {
        "status": "baseline_comparison", "scored_count": len(rates["test"]),
        "scores": {
            "transferred_median": benchmark.metric(median(rates["fit"]), rates["test"]),
            "prior_local_median": benchmark.metric(median(rates["local_baseline"]), rates["test"]),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--holdout", choices=resale_audit.REVIEWED_SEEDS, default="ameenapur")
    source.add_argument("--experiment", type=Path, help="Prepare splits from a JSON object containing the frozen plan and reviewed deeds")
    parser.add_argument("--as-of", type=date.fromisoformat, default=resale_audit.market_date())
    args = parser.parse_args()
    if args.experiment is None:
        report = seed_preflight(args.holdout, as_of=args.as_of)
    else:
        try:
            experiment = json.loads(args.experiment.read_text(encoding="utf-8-sig"))
            reviewed = [{**row, **resale.parse_row(dict(row))} for row in experiment["observations"]]
            split = prepare_splits(experiment["plan"], reviewed, as_of=args.as_of)
            current = compare_current_baselines(split)
            digest = resale.snapshot_payload(experiment)[0]
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError) as error:
            parser.exit(1, f"Resale transfer: {error}\n")
        report = {
            **split, "as_of": args.as_of.isoformat(), "experiment_sha256": digest, "current_rate": current,
            "partitions": {key: [row["id"] for row in group] for key, group in split["partitions"].items()},
        }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
