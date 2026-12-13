"""Acceptance checks for Phase 4 release controls using synthetic evidence only."""
from copy import deepcopy
import csv
from datetime import date
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

import resale
import resale_audit
import resale_releases
import server


TODAY = date(2026, 12, 13)


def fixture_snapshot(directory):
    source = Path(directory) / "synthetic.csv"
    periods = [row for row in resale.quarters("2026-Q3", as_of=TODAY) if row >= "2023-Q1"]
    with source.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=resale.FIELDS)
        writer.writeheader()
        for index, period in enumerate(periods, 1):
            month = (int(period[-1]) - 1) * 3 + 1
            writer.writerow({
                "id": f"observation-{index}", "parcel_id": f"test-plot-{index}", "plot": f"Fixture plot {index}",
                "surveys": "test survey", "registered_date": f"{period[:4]}-{month:02d}-10",
                "price_kind": "sale_deed", "area": "300", "area_unit": "sq_yd", "consideration_inr": "12000000",
                "review_state": "candidate", "vacancy": "vacant", "source_url": "https://example.test/synthetic-evidence",
                "source_locator": f"Fixture row {index}", "note": "Synthetic, for testing.",
            })
    return resale.build_snapshot(source, resale.SEED_END)


def fixture_manifest(snapshot, snapshot_id, target="current_rate"):
    trend = target == "resale_12m"
    folds = [
        {"trained_through": "2023-01-01", "calibrated_through": "2023-10-01",
         "test_start": "2024-01-01", "test_end": "2024-03-31", "scored_count": 20},
    ]
    if trend:
        folds = [
            {"trained_through": "2021-01-01", "calibrated_through": "2021-03-01",
             "test_start": "2022-01-01", "test_end": "2023-03-31", "scored_count": 20},
            {"trained_through": "2023-03-01", "calibrated_through": "2023-04-01",
             "test_start": "2023-07-01", "test_end": "2024-09-30", "scored_count": 20},
        ]
    return {
        "target": target, "area_id": "yapral", "land_class": resale_audit.LAND_CLASS,
        "snapshot_id": snapshot_id, "dataset_sha256": "a" * 64, "sample_kind": "observed",
        "reference": "reference_plot", "model_version": "fixture-v1", "config_version": "fixture-protocol-v1",
        "cutoff": "2026-11-30", "as_of": "2026-12-10", "valid_through": "2026-12-31", "size_band_sq_yd": [250, 350],
        "reuse_review": {
            "url": "https://example.test/reuse", "storage": "approved", "analysis": "approved", "public_display": "approved",
        },
        "comparables": [
            {"observation_id": row["id"], "first_public_on": row["registered_date"], "independent_group": row["parcel_id"]}
            for row in snapshot["observations"]
        ],
        "thresholds": {
            "min_independent_comparables": 5, "min_holdout_count": 20, "min_independent_holdout_groups": 4,
            "max_median_absolute_error_inr": 3000, "max_interval_width_inr": 8000, "max_evidence_age_days": 180,
        },
        "estimate": {"point": 42000, "lower": 39000, "upper": 45000, **({"origin_rate": 40000} if trend else {})},
        "evaluation": {
            "protocol_frozen_on": "2025-01-03", "evaluated_on": "2025-10-10", "folds": folds,
            "baseline": "No change" if trend else "Comparable median",
            "baseline_mdape_pct": 10, "mdape_pct": 8, "median_absolute_error_inr": 1800,
            "median_signed_error_inr": -180, "interval_hits": 32 if trend else 16, "independent_holdout_groups": 10,
            "median_interval_width_inr": 6500, "report_url": "https://example.test/fixture-evaluation",
            "prospective": {
                "captured_at": "2025-10-12T10:00:00+05:30", "outcome_effective_on": "2026-10-15",
                "outcome_known_at": "2026-12-08T10:00:00+05:30", "report_url": "https://example.test/fixture-prospective",
            },
        },
    }


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "test.sqlite3"
        self.snapshot = fixture_snapshot(directory.name)
        self.snapshot_id, _ = resale.publish(self.db, self.snapshot)
        self.manifest = fixture_manifest(self.snapshot, self.snapshot_id)

    def publish(self, manifest=None):
        return resale_releases.publish(self.db, manifest or self.manifest, today=TODAY)

    def audit(self, today=TODAY):
        return resale_releases.estimates(self.db, today=today)[1]

    def test_old_evidence_database_has_no_release_history(self):
        audit = self.audit()
        self.assertEqual(audit["current_rate"]["status"], "review_required")
        self.assertIsNone(audit["resale_12m"]["estimate"])
        self.assertEqual(resale_releases.history(self.db), [])

    def test_current_only_then_both_targets_resolve_independently(self):
        current, changed = self.publish()
        self.assertTrue(changed)
        self.assertEqual(self.publish(), (current, False))
        audit = self.audit()
        self.assertEqual(audit["current_rate"]["estimate"]["point"], "42000")
        self.assertEqual(audit["current_rate"]["release_id"], current)
        self.assertEqual(audit["current_rate"]["evaluation"]["interval_coverage_pct"], "80")
        self.assertIsNone(audit["resale_12m"]["estimate"])
        trend = fixture_manifest(self.snapshot, self.snapshot_id, "resale_12m")
        forecast, _ = self.publish(trend)
        self.assertNotEqual(current, forecast)
        audit = self.audit()
        value = audit["resale_12m"]["estimate"]
        self.assertEqual((value["origin_quarter"], value["target_quarter"], value["change_pct"]),
                         ("2026-Q4", "2027-Q4", "5.00"))
        self.assertEqual(audit["current_rate"]["release_id"], current)

    def test_withdrawal_is_idempotent_and_can_restore_only_deliberately(self):
        digest, _ = self.publish()
        self.assertEqual(resale_releases.withdraw(self.db, "current_rate", "Review newer evidence"), (digest, True))
        self.assertEqual(resale_releases.withdraw(self.db, "current_rate", "Retry"), (digest, False))
        withdrawn = self.audit()["current_rate"]
        self.assertEqual(withdrawn["status"], "withdrawn")
        self.assertIsNone(withdrawn["estimate"])
        with self.assertRaisesRegex(ValueError, "Use restore"):
            self.publish()
        self.assertEqual(resale_releases.restore(self.db, digest, today=TODAY), (digest, True))
        self.assertEqual(self.audit()["current_rate"]["release_id"], digest)
        self.assertEqual([row["action"] for row in resale_releases.history(self.db)],
                         ["published", "withdrawn", "restored"])

    def test_correction_hides_old_release_and_restore_checks_the_snapshot(self):
        original, _ = self.publish()
        corrected = deepcopy(self.snapshot)
        corrected["observations"][0]["note"] = "Corrected test citation"
        new_id, _ = resale.publish(self.db, corrected)
        self.assertNotEqual(new_id, self.snapshot_id)
        audit = self.audit()
        self.assertEqual(audit["snapshot_id"], new_id)
        self.assertEqual(audit["current_rate"]["status"], "evidence_changed")
        self.assertIsNone(audit["current_rate"]["estimate"])
        with self.assertRaisesRegex(ValueError, "active evidence snapshot"):
            resale_releases.restore(self.db, original, today=TODAY)
        self.assertEqual(resale.publish(self.db, self.snapshot), (self.snapshot_id, True))
        self.assertEqual(resale_releases.restore(self.db, original, today=TODAY), (original, False))
        self.assertEqual(self.audit()["current_rate"]["release_id"], original)

    def test_expired_model_falls_back_to_evidence_and_cannot_be_restored(self):
        release_id, _ = self.publish()
        end = date(2026, 12, 31)
        after = date(2027, 1, 1)
        self.assertEqual(self.audit(end)["current_rate"]["status"], "published")
        audit = self.audit(after)
        self.assertEqual(audit["current_rate"]["status"], "stale")
        self.assertIsNone(audit["current_rate"]["estimate"])
        self.assertGreater(audit["summary"]["candidate_histories"], 0)
        with self.assertRaisesRegex(ValueError, "expired"):
            resale_releases.restore(self.db, release_id, today=after)

    def test_failed_review_does_not_replace_the_active_release(self):
        release_id, _ = self.publish()
        edits = [
            ("reuse", lambda m: m["reuse_review"].update(public_display="unknown"), "approved storage"),
            ("expiry", lambda m: m.update(valid_through="2027-02-01"), "freshness limit"),
            ("late evidence", lambda m: m["comparables"][0].update(first_public_on="2026-12-01"), "known by the cutoff"),
            ("same parcel", lambda m: m["comparables"].append(m["comparables"][0]), "distinct eligible"),
            ("test count", lambda m: m["thresholds"].update(min_holdout_count=30), "held-out observations"),
            ("groups", lambda m: m["evaluation"].update(independent_holdout_groups=2), "held-out groups"),
            ("coverage", lambda m: m["evaluation"].update(interval_hits=10), "interval coverage"),
            ("fitted during calibration", lambda m: m["evaluation"]["folds"][0].update(calibrated_through="2024-01-01"),
             "chronological fitting"),
            ("no improvement", lambda m: m["evaluation"].update(mdape_pct=9.1), "10% relative improvement"),
            ("too wide", lambda m: m["estimate"].update(upper=50000), "width limit"),
            ("late capture", lambda m: m["evaluation"]["prospective"].update(outcome_effective_on="2025-10-11"),
             "Prospective evidence"),
        ]
        for label, edit, reason in edits:
            with self.subTest(label=label):
                invalid = deepcopy(self.manifest)
                edit(invalid)
                with self.assertRaisesRegex(ValueError, reason):
                    self.publish(invalid)
        self.assertEqual(self.audit()["current_rate"]["release_id"], release_id)
        self.assertEqual(len(resale_releases.history(self.db)), 1)

    def test_yapral_seed_and_one_year_holdout_cannot_qualify(self):
        seed = resale.build_snapshot(resale.SEED, resale.SEED_END)
        digest, _ = resale.publish(self.db, seed)
        candidate = next(row for row in seed["observations"] if row["review_state"] == "candidate")
        manifest = fixture_manifest(seed, digest)
        manifest["comparables"] = [{"observation_id": candidate["id"], "first_public_on": "2024-09-01",
                                    "independent_group": candidate["parcel_id"]}]
        with self.assertRaisesRegex(ValueError, "eligible vacant-plot"):
            self.publish(manifest)
        resale.publish(self.db, self.snapshot)
        trend = fixture_manifest(self.snapshot, self.snapshot_id, "resale_12m")
        trend["evaluation"]["folds"].pop()
        with self.assertRaisesRegex(ValueError, "two independent"):
            self.publish(trend)

    def test_unclosed_quarter_does_not_complete_the_trend_history(self):
        self.snapshot["observations"] = self.snapshot["observations"][:11]
        later = dict(self.snapshot["observations"][0], id="partial-quarter-sale", parcel_id="partial-quarter-plot",
                     registered_date="2026-10-11", quarter="2026-Q4")
        self.snapshot["observations"].append(later)
        digest, _ = resale.publish(self.db, self.snapshot)
        trend = fixture_manifest(self.snapshot, digest, "resale_12m")
        with self.assertRaisesRegex(ValueError, "12 completed comparable quarters"):
            self.publish(trend)

    def test_http_withdrawal_returns_the_same_snapshot_without_prices(self):
        identifier, _ = self.publish()
        with patch.object(resale, "DB", self.db), patch.object(resale_audit, "market_date", return_value=TODAY):
            with server.ThreadingHTTPServer((server.HOST, 0), server.Site) as site:
                worker = Thread(target=site.serve_forever, daemon=True)
                worker.start()
                connection = HTTPConnection(server.HOST, site.server_port, timeout=5)
                try:
                    for route in ("evidence", "estimates"):
                        connection.request("GET", f"/api/v1/areas/yapral/{route}")
                        response = connection.getresponse()
                        self.assertEqual(response.status, 200)
                        self.assertEqual(response.getheader("Cache-Control"), "no-store")
                        body = json.loads(response.read())
                        self.assertEqual(body.get("audit", body)["current_rate"]["release_id"], identifier)
                    resale_releases.withdraw(self.db, "current_rate", "Test withdrawal")
                    connection.request("GET", "/api/v1/areas/yapral/evidence")
                    body = json.loads(connection.getresponse().read())
                    self.assertEqual(body["snapshot_id"], self.snapshot_id)
                    self.assertIsNone(body["audit"]["current_rate"]["estimate"])
                    self.assertEqual(body["audit"]["current_rate"]["status"], "withdrawn")
                    self.assertEqual(body["current_rate_status"], "withdrawn")
                finally:
                    connection.close()
                    site.shutdown()
                    worker.join(timeout=5)
