"""Phase 4 acceptance tests for evidence review and the estimates API."""
from copy import deepcopy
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
import server


AUDIT_DATE = date(2026, 12, 13)


class YapralAuditTests(unittest.TestCase):
    def setUp(self):
        self.seed = resale.build_snapshot(resale.SEED, resale.SEED_END)

    def test_checked_in_seed_has_two_independent_reasons(self):
        report = resale_audit.audit_snapshot(self.seed, as_of=AUDIT_DATE)
        summary = report["summary"]
        self.assertEqual(summary["record_counts"], {"candidate": 4, "excluded": 3, "history": 5})
        self.assertEqual(summary["candidate_histories"], 4)
        self.assertEqual(summary["confirmed_vacant_candidates"], 0)
        self.assertEqual(summary["unverified_vacancy"], 4)
        self.assertEqual(summary["observed_quarters"], ["2020-Q1", "2021-Q4", "2022-Q2"])
        self.assertEqual(summary["reviewed_quarters"], 35)
        self.assertEqual(summary["latest_candidate_date"], "2022-05-12")
        self.assertEqual(summary["candidate_year_windows"], [])
        self.assertEqual(summary["deed_model_reuse"], "unverified")
        self.assertEqual(report["current_rate"]["reason"], "no_confirmed_vacant_comparables")
        self.assertEqual(report["resale_12m"]["reason"], "insufficient_comparable_quarters")
        for target in ("current_rate", "resale_12m"):
            self.assertIsNone(report[target]["estimate"])
            self.assertEqual(report[target]["comparable_count"], 0)
            self.assertIsNone(report[target]["latest_comparable_date"])
            self.assertEqual(len(report[target]["sources"]), 4)

    def test_repeat_deeds_and_out_of_window_candidates_leave_the_sample_consistent(self):
        candidate = next(row for row in self.seed["observations"] if row["parcel_id"] == "plot-150"
                         and row["review_state"] == "candidate")
        before = dict(candidate, id="older-candidate", registered_date="2019-01-01", quarter="2019-Q1")
        after = dict(candidate, id="late-candidate", registered_date="2026-10-05", quarter="2026-Q4", vacancy="vacant")
        self.seed["observations"].extend([before, after])
        for row in self.seed["coverage"]:
            if row["quarter"] in {"2019-Q1", "2024-Q1"}:
                row["extract_status"] = "complete"

        report = resale_audit.audit_snapshot(self.seed, as_of=AUDIT_DATE)
        self.assertEqual(report["summary"]["latest_candidate_date"], "2022-05-12")
        self.assertEqual(report["summary"]["candidate_histories"], 4)
        self.assertEqual(report["summary"]["confirmed_vacant_candidates"], 0)
        self.assertNotIn("late-candidate", report["summary"]["candidate_observation_ids"])
        self.assertNotIn("older-candidate", report["summary"]["candidate_observation_ids"])
        coverage = {row["quarter"]: row for row in report["coverage"]}
        self.assertEqual(coverage["2019-Q1"]["state"], "complete")
        self.assertEqual(coverage["2019-Q1"]["candidate_count"], 0)
        self.assertEqual(coverage["2019-Q1"]["reviewed_candidate_deeds"], 1)
        self.assertEqual(coverage["2024-Q1"]["state"], "verified_no_candidates")
        self.assertEqual(coverage["2024-Q2"]["state"], "unknown")
        self.assertEqual(coverage["2020-Q1"]["state"], "partial_sample")

    def test_reviewed_vacancy_changes_only_current_reason_with_seed_quarters(self):
        next(row for row in self.seed["observations"]
             if row["review_state"] == "candidate")["vacancy"] = "vacant"
        report = resale_audit.audit_snapshot(self.seed, as_of=AUDIT_DATE)
        self.assertEqual(report["current_rate"]["status"], "review_required")
        self.assertEqual(report["resale_12m"]["reason"], "insufficient_comparable_quarters")
        self.assertIsNone(report["current_rate"]["estimate"])

    def test_one_year_windows_with_shared_endpoints_are_not_independent(self):
        periods = ["2019-Q2", "2019-Q3", "2020-Q2", "2020-Q3", "2021-Q2", "2022-Q2"]
        windows, independent = resale_audit.annual_windows(periods)
        self.assertEqual(len(windows), 4)
        self.assertEqual(independent, [["2019-Q2", "2020-Q2"], ["2021-Q2", "2022-Q2"]])

    def test_cli_audits_seed_and_active_snapshot(self):
        with TemporaryDirectory() as temp:
            database = Path(temp) / "resale.sqlite3"
            first, _ = resale.publish(database, self.seed)
            command = [sys.executable, "-B", str(resale.ROOT / "resale_audit.py"), "--as-of", AUDIT_DATE.isoformat()]
            original = json.loads(subprocess.check_output(command))
            self.assertEqual(original["snapshot_id"], first)
            target = next(row for row in self.seed["observations"] if row["id"] == "sro-1512-3495-2022")
            target["review_state"] = "excluded"
            updated, _ = resale.publish(database, self.seed)
            result = json.loads(subprocess.check_output([*command, "--database", str(database)]))
            self.assertNotEqual(updated, first)
            self.assertEqual(result["snapshot_id"], updated)
            self.assertEqual(result["summary"]["candidate_histories"], 3)
            self.assertEqual(result["summary"]["latest_candidate_date"], "2021-12-20")


class KapraAuditTests(unittest.TestCase):
    def test_kapra_sample_has_one_quarter_and_no_eligible_estimate(self):
        report = json.loads(subprocess.check_output([
            sys.executable, "-B", str(resale.ROOT / "resale_audit.py"),
            "--area", "kapra-vampuguda", "--as-of", AUDIT_DATE.isoformat(),
        ]))
        self.assertEqual(report["area"]["id"], "kapra-vampuguda")
        summary = report["summary"]
        self.assertEqual(summary["record_counts"], {"candidate": 2, "history": 2, "excluded": 2})
        self.assertEqual(summary["candidate_histories"], 2)
        self.assertEqual(summary["confirmed_vacant_candidates"], 2)
        self.assertEqual(summary["observed_quarters"], ["2021-Q4"])
        self.assertEqual(summary["reviewed_quarters"], 35)
        self.assertEqual(summary["latest_candidate_date"], "2021-10-22")
        self.assertEqual(summary["candidate_year_windows"], [])
        for target in ("current_rate", "resale_12m"):
            self.assertIsNone(report[target]["estimate"])
            self.assertEqual(report[target]["comparable_count"], 0)

    def test_kapra_snapshot_preserves_the_stamp_value_and_exclusion(self):
        area, path = resale_audit.REVIEWED_SEEDS["kapra-vampuguda"]
        snapshot = resale.build_snapshot(path, resale.SEED_END, area=area)
        sales = {row["id"]: row for row in snapshot["observations"]}
        for deed, stamp, consideration, rate in [
            ("sro-1526-6656-2021", "1060500", "1061000", "5252.48"),
            ("sro-1526-6654-2021", "1065750", "1066000", "5251.23"),
        ]:
            with self.subTest(deed=deed):
                self.assertEqual(sales[deed]["stamp_value_inr"], stamp)
                self.assertEqual(sales[deed]["consideration_inr"], consideration)
                self.assertEqual(sales[deed]["rate_inr_per_sq_yd"], rate)
        self.assertEqual(sales["sro-1526-5179-2021"]["review_state"], "excluded")
        self.assertIsNone(sales["sro-1512-7105-2006"]["rate_inr_per_sq_yd"])


class QuarterlyIntakeTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.path = Path(workspace.name) / "synthetic-aggregate.json"
        self.series = {
            "area_id": "yapral", "land_class": "vacant_residential_resale", "boundary_version": "fixture-boundary",
            "unit": "inr_per_sq_yd", "statistic": "median_unit_consideration", "size_band_sq_yd": [250, 350],
            "source": {
                "url": "https://example.org/test-series", "known_on": "2026-11-01", "version": "fixture-v1",
                "reuse": {"storage": "approved", "analysis": "approved", "public_display": "unknown"},
            },
            "quarters": [
                {"quarter": "2024-Q1", "status": "observed", "count": 7, "median": 36000, "p25": 31000, "p75": 40000},
                {"quarter": "2024-Q2", "status": "verified_zero", "count": 0},
                {"quarter": "2024-Q4", "status": "partial"},
                {"quarter": "2025-Q1", "status": "observed", "count": 9, "median": 38000},
                {"quarter": "2025-Q2", "status": "suppressed"},
                {"quarter": "2026-Q1", "status": "observed", "count": 12, "median": 40500},
            ],
        }

    def review(self, series):
        self.path.write_text(json.dumps(series), encoding="utf-8")
        return resale_audit.audit_aggregate(self.path, as_of=AUDIT_DATE)

    def test_aggregate_only_review_distinguishes_quarter_states(self):
        report = self.review(self.series)
        self.assertEqual(report["scope"], "village_size_band")
        self.assertEqual(report["comparable_quarters"], ["2024-Q1", "2025-Q1", "2026-Q1"])
        self.assertEqual(report["disjoint_annual_windows"], [["2024-Q1", "2025-Q1"]])
        states = {row["quarter"]: row["state"] for row in report["coverage"]}
        self.assertEqual(states["2024-Q1"], "observed")
        self.assertEqual(states["2024-Q2"], "verified_zero")
        self.assertEqual(states["2024-Q3"], "missing")
        self.assertEqual(states["2024-Q4"], "partial")
        self.assertEqual(states["2025-Q2"], "suppressed")
        self.assertNotIn("median", report["coverage"][0])

    def test_unresolved_or_denied_reuse_is_citation_only(self):
        for field, status in [("analysis", "unknown"), ("storage", "denied"), ("analysis", "denied")]:
            with self.subTest(field=field, status=status):
                series = deepcopy(self.series)
                series["source"]["reuse"][field] = status
                report = self.review(series)
                self.assertEqual(report["status"], "citation_only")
                self.assertEqual(report["comparable_quarters"], [])
                self.assertEqual(report["disjoint_annual_windows"], [])
                self.assertEqual(report["source"]["reuse"][field], status)
                self.assertEqual(report["observed_quarters"], 3)

    def test_wrong_unit_or_statistic_cannot_pass_intake(self):
        for key, bad in [("unit", "inr_total"), ("statistic", "median_price_divided_by_median_area")]:
            with self.subTest(key=key):
                series = dict(self.series, **{key: bad})
                with self.assertRaisesRegex(ValueError, "per sq yd"):
                    self.review(series)

    def test_aggregate_area_matches_the_audited_area(self):
        self.path.write_text(json.dumps(self.series), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "kapra-vampuguda"):
            resale_audit.audit_aggregate(self.path, as_of=AUDIT_DATE, area_id="kapra-vampuguda")
        self.path.write_text(json.dumps(dict(self.series, area_id="kapra-vampuguda")), encoding="utf-8")
        report = resale_audit.audit_aggregate(self.path, as_of=AUDIT_DATE, area_id="kapra-vampuguda")
        self.assertEqual(report["area_id"], "kapra-vampuguda")

    def test_bad_dates_and_inconsistent_cells_fail_intake(self):
        invalid_rows = [
            {"quarter": "2024-Q1", "status": "verified_zero", "count": 0},
            {"quarter": "2026-Q4", "status": "observed", "count": 7, "median": 10000},
            {"quarter": "2026-Q3", "status": "suppressed", "count": 2},
            {"quarter": "2026-Q3", "status": "observed", "count": 1, "median": 10000, "p75": 9000},
            {"quarter": "2026-Q3", "status": "observed", "count": True, "median": 10000},
        ]
        for row in invalid_rows:
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.review(dict(self.series, quarters=[*self.series["quarters"], row]))

        too_late = dict(self.series["source"], known_on="2026-12-14")
        with self.assertRaisesRegex(ValueError, "source, version"):
            self.review(dict(self.series, source=too_late))


class EstimatesEndpointTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.database = Path(workspace.name) / "resale.sqlite3"
        self.seed = resale.build_snapshot(resale.SEED, resale.SEED_END)
        self.first, _ = resale.publish(self.database, self.seed)
        database_override = patch.object(resale, "DB", self.database)
        clock_override = patch.object(resale_audit, "market_date", return_value=AUDIT_DATE)
        database_override.start()
        clock_override.start()
        self.addCleanup(database_override.stop)
        self.addCleanup(clock_override.stop)
        self.site = server.ThreadingHTTPServer((server.HOST, 0), server.Site)
        worker = Thread(target=self.site.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(self.site.server_close)
        self.addCleanup(self.site.shutdown)
        self.connection = HTTPConnection(server.HOST, self.site.server_port, timeout=5)
        self.addCleanup(self.connection.close)

    def get(self, suffix, method="GET"):
        self.connection.request(method, "/api/v1/areas/" + suffix)
        response = self.connection.getresponse()
        body = response.read()
        return response.status, response.getheader("Cache-Control"), json.loads(body) if body else None

    def test_estimates_and_legacy_evidence_share_one_decision(self):
        status, cache, estimates = self.get("yapral/estimates")
        self.assertEqual((status, cache), (200, "no-store"))
        self.assertEqual(estimates["snapshot_id"], self.first)
        self.assertEqual(estimates["as_of"], AUDIT_DATE.isoformat())
        _, _, evidence = self.get("yapral/evidence")
        self.assertEqual(evidence["audit"], estimates)
        self.assertEqual(len(evidence["observations"]), 12)
        self.assertEqual(evidence["current_rate_status"], "insufficient_evidence")
        self.assertEqual(self.get("yapral/estimates", method="HEAD"), (200, "no-store", None))

    def test_known_areas_and_unknown_ids_are_distinct(self):
        for identifier in ("mokila", "bachupally", "medipally"):
            with self.subTest(area=identifier):
                status, _, payload = self.get(identifier + "/estimates")
                self.assertEqual(status, 200)
                self.assertIsNone(payload["snapshot_id"])
                self.assertEqual(payload["current_rate"]["status"], "not_covered")
                self.assertIsNone(payload["resale_12m"]["estimate"])
        self.assertEqual(self.get("unknown/estimates")[0], 404)

    def test_correction_is_visible_on_the_next_request(self):
        previous = self.get("yapral/evidence")[2]
        self.seed["observations"] = [
            row for row in self.seed["observations"] if row["review_state"] != "candidate"
        ]
        digest, _ = resale.publish(self.database, self.seed)
        current = self.get("yapral/evidence")[2]
        self.assertNotEqual(previous["snapshot_id"], digest)
        self.assertEqual(current["snapshot_id"], digest)
        self.assertEqual(current["audit"]["summary"]["candidate_histories"], 0)
        self.assertIsNone(current["audit"]["summary"]["latest_candidate_date"])

    def test_evidence_load_failure_is_not_a_normal_empty_result(self):
        with patch.object(resale, "DB", self.database.with_name("missing.sqlite3")):
            status, _, body = self.get("yapral/estimates")
        self.assertEqual(status, 503)
        self.assertIn("temporarily unavailable", body["error"])
