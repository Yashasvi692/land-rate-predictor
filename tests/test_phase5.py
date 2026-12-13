"""Phase 5 acceptance checks for Ameenapur evidence and cross-area coverage."""
import csv
from datetime import date
from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

import resale
import resale_audit
import resale_coverage
import resale_releases
import resale_transfer
import server
from test_phase4_releases import fixture_manifest, fixture_snapshot


AS_OF = date(2026, 12, 13)


class AmeenapurAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = resale_audit.seed_snapshot("ameenapur")
        cls.audit = resale_audit.audit_snapshot(cls.snapshot, as_of=AS_OF)
        cls.deeds = {row["id"]: row for row in cls.snapshot["observations"]}

    def test_latest_plot_sample_and_unknown_quarters(self):
        summary = self.audit["summary"]
        self.assertEqual(self.audit["area"]["id"], "ameenapur")
        self.assertEqual(summary["record_counts"], {"candidate": 4, "excluded": 5, "history": 2})
        self.assertEqual(summary["latest_candidate_date"], "2025-08-21")
        self.assertEqual(summary["observed_quarters"], ["2021-Q1", "2025-Q2", "2025-Q3"])
        self.assertEqual(summary["confirmed_vacant_candidates"], 0)
        self.assertEqual(summary["unverified_vacancy"], 4)
        self.assertEqual(summary["candidate_year_windows"], [])
        coverage = {row["quarter"]: row for row in self.audit["coverage"]}
        self.assertEqual(len(coverage), 35)
        self.assertEqual(coverage["2025-Q2"]["candidate_count"], 2)
        self.assertEqual(coverage["2026-Q3"]["state"], "unknown")
        self.assertTrue(all(row["state"] in {"partial_sample", "unknown"} for row in coverage.values()))
        for target in ("current_rate", "resale_12m"):
            self.assertEqual(self.audit[target]["status"], "insufficient_evidence")
            self.assertIsNone(self.audit[target]["estimate"])

    def test_original_deed_extent_and_separate_stamp_values(self):
        latest = self.deeds["sro-1715-20352-2025"]
        self.assertEqual(latest["area"], "267")
        self.assertEqual(latest["consideration_inr"], "2723500")
        self.assertEqual(latest["stamp_value_inr"], "2723400")
        self.assertEqual(latest["rate_inr_per_sq_yd"], "10200.37")
        split = self.deeds["sro-1715-13057-2025"]
        parent = self.deeds["sro-1711-3036-1986"]
        self.assertEqual(split["parent_parcel_id"], parent["parcel_id"])
        self.assertEqual(split["rate_inr_per_sq_yd"], "10201.60")
        self.assertEqual(self.deeds["sro-1711-9045-2021"]["rate_inr_per_sq_yd"], "5000.00")

    def test_bundle_and_improved_property_do_not_become_land_comparables(self):
        allowed = set(self.audit["summary"]["candidate_observation_ids"])
        for deed in ("sro-1715-13056-2025", "sro-1715-3384-2025", "sro-1715-9801-2025", "sro-1711-10577-2018"):
            with self.subTest(deed=deed):
                self.assertEqual(self.deeds[deed]["review_state"], "excluded")
                self.assertNotIn(deed, allowed)
        apartment = self.deeds["sro-1711-10577-2018"]
        self.assertEqual(apartment["consideration_inr"], "2350000")
        self.assertIsNone(apartment["rate_inr_per_sq_yd"])

    def test_an_earlier_entry_for_the_same_holding_does_not_add_a_year_pair(self):
        latest = self.deeds["sro-1715-13057-2025"]
        earlier = dict(latest, id="synthetic-earlier-deed", registered_date="2024-05-31", quarter="2024-Q2")
        amended = {**self.snapshot, "observations": [*self.snapshot["observations"], earlier]}
        summary = resale_audit.audit_snapshot(amended, as_of=AS_OF)["summary"]
        self.assertEqual(summary["candidate_histories"], 4)
        self.assertNotIn("2024-Q2", summary["observed_quarters"])
        self.assertEqual(summary["candidate_year_windows"], [])


class CoverageComparisonTests(unittest.TestCase):
    def test_cli_compares_three_seeds_over_the_same_window(self):
        args = [sys.executable, "-B", str(resale.ROOT / "resale_audit.py"), "--compare", "--as-of", AS_OF.isoformat()]
        report = json.loads(subprocess.check_output(args))
        self.assertEqual(report, resale_audit.compare_seeds(as_of=AS_OF))
        self.assertEqual((report["first_quarter"], report["last_quarter"], report["quarter_count"]),
                         ("2018-Q1", "2026-Q3", 35))
        areas = {row["area_id"]: row for row in report["areas"]}
        expected = {
            "yapral": (4, 3, 32, "2022-05-12"),
            "kapra-vampuguda": (2, 1, 34, "2021-10-22"),
            "ameenapur": (4, 3, 32, "2025-08-21"),
        }
        self.assertEqual(set(areas), set(expected))
        for area, values in expected.items():
            with self.subTest(area=area):
                row = areas[area]
                self.assertEqual((row["candidate_histories"], row["observed_quarter_count"],
                                  row["unknown_quarters"], row["latest_candidate_date"]), values)
                self.assertEqual(row["complete_extract_quarters"], 0)
                self.assertEqual(row["resale_12m"]["comparable_count"], 0)
        self.assertEqual(len({row["snapshot_id"] for row in areas.values()}), 3)

    def test_ameenapur_cli_rejects_a_yapral_aggregate_series(self):
        args = [sys.executable, "-B", str(resale.ROOT / "resale_audit.py"), "--area", "ameenapur", "--as-of", AS_OF.isoformat()]
        actual = json.loads(subprocess.check_output(args))
        self.assertEqual(actual["area"]["id"], "ameenapur")
        with TemporaryDirectory() as temp:
            path = Path(temp) / "wrong-area.json"
            path.write_text(json.dumps({"area_id": "yapral"}), encoding="utf-8")
            result = subprocess.run([*args, "--aggregates", str(path)], capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("series for ameenapur", result.stderr)

    def test_public_matrix_is_reproducible_and_lists_each_target(self):
        args = [sys.executable, "-B", str(resale.ROOT / "resale_coverage.py"), "--as-of", AS_OF.isoformat()]
        report = json.loads(subprocess.check_output(args))
        self.assertEqual(report, resale_coverage.coverage_matrix(as_of=AS_OF))
        samples = {row["area"]["id"]: row for row in report["areas"]}
        for area, expected in (("yapral", 32), ("kapra-vampuguda", 34), ("ameenapur", 32)):
            with self.subTest(area=area):
                row = samples[area]
                self.assertEqual(len(row["unknown_quarters"]), expected)
                self.assertEqual(row["land_class"], resale_audit.LAND_CLASS)
                self.assertEqual(row["area"]["geography_version"], report["geography_version"])
                self.assertIsNone(row["area"]["boundary_version"])
                self.assertEqual(row["area"]["ward_intersection"], "unmeasured")
                self.assertEqual([target["target"] for target in row["targets"]], list(resale_releases.TARGETS))
                for target in row["targets"]:
                    self.assertEqual(target["comparable_count"], 0)
                    self.assertIsNone(target["evaluation_start"])
                    self.assertTrue(target["sources"])

    def test_current_only_release_is_reflected_in_just_one_matrix_cell(self):
        with TemporaryDirectory() as temp:
            base = Path(temp) / "resale.sqlite3"
            resale.publish(base, resale_audit.seed_snapshot("yapral"))
            west = resale.area_database(base, "ameenapur")
            snapshot = {**fixture_snapshot(temp), "area": resale.AREAS["ameenapur"]}
            digest, _ = resale.publish(west, snapshot)
            manifest = {**fixture_manifest(snapshot, digest), "area_id": "ameenapur"}
            resale_releases.publish(west, manifest, today=AS_OF)
            matrix = resale_coverage.coverage_matrix(database=base, as_of=AS_OF)
            view, audit = resale_coverage.area_evidence("ameenapur", database=base, as_of=AS_OF)
        yapral, kapra, ameenapur = matrix["areas"]
        self.assertEqual(view["snapshot_id"], digest)
        self.assertEqual(audit["current_rate"]["estimate"]["point"], "42000")
        self.assertIsNone(audit["resale_12m"]["estimate"])
        self.assertEqual(ameenapur["snapshot_id"], digest)
        self.assertEqual([target["status"] for target in ameenapur["targets"]], ["published", "review_required"])
        self.assertEqual(ameenapur["targets"][0]["evaluation_start"], "2024-01-01")
        self.assertTrue(ameenapur["targets"][0]["evaluation_source"])
        self.assertTrue(all(target["status"] != "published" for area in (kapra, yapral) for target in area["targets"]))

    def test_new_area_import_requires_the_area_id_and_cannot_replace_another_store(self):
        with TemporaryDirectory() as temp:
            directory = Path(temp)
            db = directory / "reviewed.sqlite3"
            _, seed = resale_audit.REVIEWED_SEEDS["ameenapur"]
            cmd = [sys.executable, "-B", str(resale.ROOT / "resale.py"), "--database", str(db),
                   "--area", "ameenapur", "import"]
            untagged = subprocess.run([*cmd, str(seed)], check=False, capture_output=True, text=True)
            self.assertIn("Include the reviewed area_id", untagged.stderr)
            self.assertEqual(untagged.returncode, 1)
            self.assertFalse(db.exists())
            tagged = directory / "tagged.csv"
            with seed.open(encoding="utf-8-sig", newline="") as original, tagged.open("w", encoding="utf-8", newline="") as output:
                writer = csv.DictWriter(output, fieldnames=(*resale.FIELDS, "area_id"))
                writer.writeheader()
                writer.writerows({**row, "area_id": "ameenapur"} for row in csv.DictReader(original))
            subprocess.run([*cmd, str(tagged)], check=True, capture_output=True, text=True)
            imported = resale.read_snapshot(db)
            self.assertEqual(imported["area"]["id"], "ameenapur")
            with self.assertRaisesRegex(ValueError, "different resale area"):
                resale.publish(db, resale_audit.seed_snapshot("yapral"))
            self.assertEqual(resale.read_snapshot(db)["snapshot_id"], imported["snapshot_id"])
            with self.assertRaisesRegex(ValueError, "Reviewed area_id must match"):
                resale.build_snapshot(tagged, resale.SEED_END, area=resale.AREAS["kapra-vampuguda"], require_area=True)

    def test_unavailable_active_store_keeps_the_other_two_areas_visible(self):
        with TemporaryDirectory() as temp:
            missing_db = Path(temp) / "missing.sqlite3"
            report = resale_coverage.coverage_matrix(database=missing_db, as_of=AS_OF)
            self.assertFalse(missing_db.exists())
        yapral, *other_areas = report["areas"]
        self.assertIsNone(yapral["candidate_histories"])
        self.assertTrue(all(target["status"] == "unavailable" for target in yapral["targets"]))
        self.assertTrue(all(row["snapshot_id"] for row in other_areas))


def rectangle(west, east, *, south=17.47, north=17.51):
    return [[west, south], [east, south], [east, north], [west, north], [west, south]]


class GeographicSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        db = Path(temp.name) / "reviewed.sqlite3"
        resale.publish(db, resale_audit.seed_snapshot("yapral"))
        database = patch.object(resale, "DB", db)
        database.start()
        cls.addClassCleanup(database.stop)
        day = patch.object(resale_audit, "market_date", return_value=AS_OF)
        day.start()
        cls.addClassCleanup(day.stop)
        cls.httpd = server.ThreadingHTTPServer((server.HOST, 0), server.Site)
        thread = Thread(target=cls.httpd.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(cls.httpd.server_close)
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(cls.httpd.shutdown)

    def get(self, path):
        connection = HTTPConnection(server.HOST, self.httpd.server_port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("GET", "/api/v1/areas" + path)
        response = connection.getresponse()
        return response.status, json.loads(response.read())

    def test_points_do_not_claim_coverage_at_their_coordinates(self):
        for area_id in resale_coverage.LOCATIONS:
            area = resale_coverage.geography(area_id)
            with self.subTest(area=area_id):
                status, body = self.get(f"/locate?lat={area['lat']}&lng={area['lng']}")
                self.assertEqual(status, 200)
                self.assertEqual(body, {"status": "unmapped", "areas": []})
                status, evidence = self.get(f"/{area_id}/evidence")
                self.assertEqual(status, 200)
                self.assertEqual(evidence["area"]["precision"], "Approximate locality point")
                self.assertEqual(evidence["area"]["id"], area_id)
                self.assertEqual(evidence["snapshot_id"], evidence["audit"]["snapshot_id"])
                self.assertTrue(evidence["observations"])

    def test_synthetic_boundary_sides_and_shared_edge_return_correct_scope(self):
        def reviewed(area_id, west, east):
            return {**resale_coverage.LOCATIONS[area_id], "boundary_version": "synthetic-v1",
                    "precision": "Test layout boundary", "geometry": {"type": "Polygon", "coordinates": [rectangle(west, east)]}}

        west = reviewed("yapral", 78.52, 78.55)
        east = reviewed("kapra-vampuguda", 78.55, 78.59)
        with patch.dict(resale_coverage.LOCATIONS, {"yapral": west, "kapra-vampuguda": east}):
            for longitude, area_id, current_state in ((78.54, "yapral", "insufficient_evidence"),
                                                      (78.56, "kapra-vampuguda", "review_required")):
                with self.subTest(longitude=longitude):
                    code, lookup = self.get(f"/locate?lat=17.49&lng={longitude}")
                    self.assertEqual(code, 200)
                    self.assertEqual(lookup["status"], "matched")
                    self.assertEqual(lookup["areas"][0]["id"], area_id)
                    self.assertEqual(lookup["areas"][0]["precision"], "Test layout boundary")
                    code, report = self.get(f"/{area_id}/estimates")
                    self.assertEqual(code, 200)
                    self.assertEqual(report["area"]["boundary_version"], "synthetic-v1")
                    self.assertEqual(report["current_rate"]["status"], current_state)
            _, edge = self.get("/locate?lat=17.49&lng=78.55")
            self.assertEqual(edge["status"], "ambiguous")
            self.assertEqual(len(edge["areas"]), 2)

    def test_overlap_does_not_select_a_winner_and_a_polygon_hole_stays_out(self):
        west = {"geometry": {"type": "Polygon", "coordinates": [
            rectangle(78.50, 78.56), rectangle(78.51, 78.52, south=17.48, north=17.50),
        ]}, "boundary_version": "synthetic-1"}
        east = {"geometry": {"type": "MultiPolygon", "coordinates": [[rectangle(78.54, 78.59)]]},
                "boundary_version": "synthetic-2"}
        with patch.dict(resale_coverage.LOCATIONS, {"yapral": west, "kapra-vampuguda": east}):
            _, overlap = self.get("/locate?lat=17.49&lng=78.545")
            _, hole = self.get("/locate?lat=17.49&lng=78.515")
        self.assertEqual(overlap["status"], "ambiguous")
        self.assertEqual({area["id"] for area in overlap["areas"]}, {"yapral", "kapra-vampuguda"})
        self.assertEqual(hole["status"], "unmapped")

    def test_endpoint_rejects_ambiguous_ids_and_malformed_coordinates(self):
        for path in ("/locate?lat=nan&lng=78", "/locate?lat=17&lat=18&lng=78", "/locate?lat=17",
                     "/locate?lat=17&lng=181"):
            with self.subTest(path=path):
                self.assertEqual(self.get(path)[0], 400)
        for area_id in ("vampuguda", "kapra", "vampuguda-kadthal"):
            self.assertEqual(self.get(f"/{area_id}/evidence")[0], 404)
        status, report = self.get("")
        self.assertEqual(status, 200)
        self.assertEqual(len(report["areas"]), 3)


class GeographicTransferTests(unittest.TestCase):
    plan = {
        "training_areas": ["yapral", "kapra-vampuguda"], "holdout_area": "ameenapur",
        "land_class": resale_audit.LAND_CLASS, "size_band_sq_yd": [200, 300],
        "trained_through": "2024-06-30", "calibrated_through": "2024-12-31", "frozen_on": "2024-12-15",
        "test_start": "2025-01-01", "test_end": "2025-06-30",
        "minimum_groups": {"fit": 1, "calibration": 1, "local_baseline": 1, "test": 1},
    }

    @staticmethod
    def deed(key, area_id, day, *, rate="10500", **changes):
        return {
            "id": key, "parcel_id": key, "area_id": area_id, "land_class": resale_audit.LAND_CLASS,
            "registered_date": day, "first_public_on": day, "independent_group": key,
            "review_state": "candidate", "price_kind": "sale_deed", "vacancy": "vacant",
            "rate_inr_per_sq_yd": rate, "area": "250", "area_unit": "sq_yd",
            "parent_parcel_id": "", "plot": key, "surveys": "Synthetic survey", "consideration_inr": str(250 * int(rate)),
            "stamp_value_inr": "", "source_url": "https://example.test/synthetic-deed", "source_locator": key,
            "note": "Synthetic deed for transfer testing",
            "reuse": {"storage": "approved", "analysis": "approved"}, **changes,
        }

    def test_sample_preflight_withholds_both_targets_without_mock_scores(self):
        args = [sys.executable, "-B", str(resale.ROOT / "resale_transfer.py"), "--as-of", AS_OF.isoformat()]
        report = json.loads(subprocess.check_output(args))
        self.assertEqual(report, resale_transfer.seed_preflight("ameenapur", as_of=AS_OF))
        self.assertEqual(report["holdout_area"]["area_id"], "ameenapur")
        self.assertEqual({row["area_id"] for row in report["training_areas"]}, {"yapral", "kapra-vampuguda"})
        for target in ("current_rate", "resale_12m"):
            self.assertEqual(report[target]["status"], "blocked")
            self.assertIsNone(report[target]["scores"])

    def test_related_parcels_acquisitions_and_a_cross_boundary_deed_are_excluded(self):
        rows = [
            self.deed("old", "yapral", "2024-04-10", parcel_id="root"),
            self.deed("link", "yapral", "2023-05-10", parent_parcel_id="root", parcel_id="middle", vacancy="unverified"),
            self.deed("new", "ameenapur", "2025-03-10", parent_parcel_id="middle"),
            self.deed("purchased-together-a", "kapra-vampuguda", "2024-05-10", independent_group="same-acquisition"),
            self.deed("purchased-together-b", "kapra-vampuguda", "2024-10-09", independent_group="same-acquisition"),
            self.deed("shared-deed", "yapral", "2024-05-10", parcel_id="deed-parcel-a"),
            self.deed("shared-deed", "ameenapur", "2024-05-10", parcel_id="deed-parcel-b"),
        ]
        result = resale_transfer.prepare_splits(self.plan, rows, as_of=AS_OF)
        self.assertFalse(any(result["partitions"].values()))
        self.assertEqual(result["exclusions"], {"ambiguous_deed_area": 2, "outside_frozen_cohort": 1,
                                                 "shared_holding_across_splits": 4})
        self.assertIsNone(resale_transfer.compare_current_baselines(result)["scores"])

    def test_current_baselines_use_the_same_later_sales_and_exclude_late_or_unapproved_rows(self):
        rows = [
            self.deed("fit", "yapral", "2024-04-10", rate="9000"),
            self.deed("calibration", "kapra-vampuguda", "2024-10-10", rate="7000"),
            self.deed("local", "ameenapur", "2024-04-15", rate="10400"),
            self.deed("test", "ameenapur", "2025-02-15", rate="11000"),
            self.deed("late", "yapral", "2024-05-10", first_public_on="2025-01-06"),
            self.deed("wrong-size", "ameenapur", "2025-03-15", area="301"),
            self.deed("unapproved", "ameenapur", "2025-05-20", reuse={"storage": "approved", "analysis": "unknown"}),
        ]
        split = resale_transfer.prepare_splits(self.plan, rows, as_of=AS_OF)
        self.assertEqual({key: [row["id"] for row in values] for key, values in split["partitions"].items()},
                         {"fit": ["fit"], "calibration": ["calibration"], "local_baseline": ["local"], "test": ["test"]})
        self.assertEqual(split["exclusions"], {"outside_frozen_cohort": 3})
        score = resale_transfer.compare_current_baselines(split)
        self.assertEqual(score["scored_count"], 1)
        self.assertEqual(score["scores"]["transferred_median"]["median_absolute_error"], 2000)
        self.assertEqual(score["scores"]["prior_local_median"]["median_absolute_error"], 600)
        with TemporaryDirectory() as temp:
            file = Path(temp) / "experiment.json"
            experiment = {"plan": self.plan, "observations": rows}
            file.write_text(json.dumps(experiment), encoding="utf-8")
            args = [sys.executable, "-B", str(resale.ROOT / "resale_transfer.py"), "--experiment", str(file),
                    "--as-of", AS_OF.isoformat()]
            report = json.loads(subprocess.check_output(args))
        self.assertEqual(report["current_rate"], score)
        self.assertEqual(report["experiment_sha256"], resale.snapshot_payload(experiment)[0])

    def test_freeze_and_geographic_holdout_are_required(self):
        with self.assertRaisesRegex(ValueError, "Freeze"):
            resale_transfer.prepare_splits({**self.plan, "frozen_on": "2025-02-02"}, [], as_of=AS_OF)
        with self.assertRaisesRegex(ValueError, "separate holdout"):
            resale_transfer.prepare_splits({**self.plan, "holdout_area": "yapral"}, [], as_of=AS_OF)
