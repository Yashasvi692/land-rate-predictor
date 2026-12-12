"""Phase 2 checks for notices, the calendar, and cash bid math."""
from datetime import datetime
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

import auctions
import server


NOW = datetime(2026, 12, 12, 12, tzinfo=auctions.IST)
INPUTS = {
    "budget": 17_300_000, "registration_cash": 600_000, "first_cash": 12_000_000,
    "acquisition_cost": 100_000, "carrying_cost": 0, "exit_price": 25_000_000,
    "selling_cost": 0, "holding_months": 12, "required_return": 0,
}


class AuctionCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records, cls.sources = auctions.load_catalog()

    def test_december_release_matches_advertised_lot_counts(self):
        expected = {"mokila-v": 61, "shabad-iii": 35, "turkayamjal-iii": 11,
                    "khanamet-dec": 2, "kistareddypet-dec": 1}
        for campaign, count in expected.items():
            with self.subTest(campaign=campaign):
                entries = [lot for lot in self.records.values() if lot["campaign"] == campaign]
                self.assertEqual(len(entries), count)
                self.assertTrue(all(lot["advertised_count"] == count for lot in entries))
        self.assertEqual(sum(lot["area"] for lot in self.records.values() if lot["campaign"] == "mokila-v"), 21367)

    def test_ist_deadline_expires_after_the_date_on_notice(self):
        lot = self.records["mokila-v-284"]
        self.assertEqual(auctions.view_of(lot, datetime(2026, 12, 14, 23, 59, 59, tzinfo=auctions.IST))["stage"],
                         "upcoming")
        self.assertEqual(auctions.view_of(lot, datetime(2026, 12, 15, tzinfo=auctions.IST))["stage"],
                         "registration_closed")
        expired = auctions.view_of(lot, datetime(2026, 12, 15, 14, 0, 1, tzinfo=auctions.IST))
        self.assertEqual((expired["stage"], expired["status"]), ("past", "outcome_unknown"))
        self.assertFalse(auctions.view_of(lot, NOW)["source_stale"])
        self.assertTrue(auctions.view_of(lot, datetime(2026, 12, 14, tzinfo=auctions.IST))["source_stale"])

    def test_calendar_filters_can_be_intersected(self):
        filters = {"q": "Plot 284", "issuer": "HMDA", "land_class": "residential",
                   "registration_by": "2026-12-14", "from": "2026-12-15", "max_reserve": "16500000"}
        self.assertEqual([lot["id"] for lot in auctions.matching_lots(self.records, filters, NOW)], ["mokila-v-284"])
        self.assertFalse(auctions.matching_lots(self.records, {**filters, "max_reserve": "16499999"}, NOW))
        with self.assertRaises(ValueError):
            auctions.matching_lots(self.records, {"from": "2026-12-21", "to": "2026-12-15"}, NOW)

    def test_land_types_remain_discoverable_in_history(self):
        for kind in ("commercial", "agricultural", "mixed-use", "industrial"):
            with self.subTest(land_class=kind):
                lots = auctions.matching_lots(self.records, {"land_class": kind, "stage": "all"}, NOW)
                self.assertTrue(lots)
                self.assertTrue(all(lot["land_class"] == kind for lot in lots))

    def test_historical_status_and_reoffers_are_distinct(self):
        december = self.records["kistareddypet-dec-177"]
        prior = self.records[december["reoffered_from"]]
        self.assertEqual(december["parcel_id"], prior["parcel_id"])
        self.assertNotEqual(december["reserve_total"], prior["reserve_total"])
        self.assertEqual(auctions.view_of(prior, NOW)["status"], "outcome_unknown")
        self.assertEqual(auctions.view_of(self.records["neopolis-17-nov26"], NOW)["status"], "no_bid")
        report = self.records["kphb-vii-22"]
        self.assertEqual(report["status"], "high_bid")
        self.assertEqual(report["reported_bid"]["rate"], 298000)
        self.assertEqual(report["terms"]["reserve"], 150000)

    def load_with_events(self, events):
        raw = json.loads(auctions.CATALOG.read_text(encoding="utf-8"))
        raw["events"].extend(events)
        with TemporaryDirectory() as path:
            file = Path(path) / "review.json"
            file.write_text(json.dumps(raw), encoding="utf-8")
            return auctions.load_catalog(file)[0]

    def test_amendment_updates_terms_and_ignores_identical_duplicate_delivery(self):
        change = {"id": "test-amendment", "attempt": "mokila-v-284", "date": "2026-12-12",
                  "status": "amended", "label": "Test notice", "source": "https://example.com/notice",
                  "changes": {"start": "2026-12-17", "end": "2026-12-17", "deadline": "2026-12-16"},
                  "terms": {"step": 1500}}
        lot = self.load_with_events([change, change.copy()])["mokila-v-284"]
        self.assertEqual((lot["status"], lot["deadline"], lot["step_total"]), ("amended", "2026-12-16", 450000))
        self.assertEqual(len(lot["history"]), 2)
        self.assertNotEqual(lot["version"], self.records[lot["id"]]["version"])
        with self.assertRaisesRegex(ValueError, "Conflicting versions"):
            self.load_with_events([change, {**change, "terms": {"step": 2000}}])

    def test_postponed_and_withdrawn_attempts_are_absent_from_upcoming(self):
        first = {"id": "test-postpone", "attempt": "mokila-v-284", "date": "2026-12-12",
                 "status": "postponed", "label": "Test notice", "source": "https://example.com/notice"}
        second = {**first, "id": "test-withdraw", "attempt": "mokila-v-311", "status": "withdrawn"}
        catalog = self.load_with_events([first, second])
        upcoming = {lot["id"] for lot in auctions.matching_lots(catalog, {}, NOW)}
        self.assertNotIn(first["attempt"], upcoming)
        self.assertNotIn(second["attempt"], upcoming)
        self.assertEqual(auctions.view_of(catalog[first["attempt"]], NOW)["stage"], "postponed")


class BidWorksheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records, _ = auctions.load_catalog()
        cls.lot = cls.records["mokila-v-284"]

    def test_budget_snap_reserves_costs_and_counts_deposit_once(self):
        result = auctions.bid_ceiling(self.lot, INPUTS)
        self.assertEqual(result["bid_rate"], 57000)
        self.assertEqual(result["next_bid_total"], 17400000)
        self.assertEqual(result["constraint"], "budget")
        self.assertEqual(result["upfront"], 501180)
        self.assertEqual(result["first_payment"], 4275000)
        self.assertEqual(result["final_payment"], 12325000)
        self.assertEqual(result["all_in"], 17201180)
        self.assertEqual(result["upfront"] + result["first_payment"] + result["final_payment"] +
                         result["other_costs"], result["all_in"])

    def test_bid_exactly_at_budget_is_permitted(self):
        self.assertEqual(auctions.bid_ceiling(self.lot, {**INPUTS, "budget": 17201180})["bid_total"], 17100000)

    def test_binding_early_cash_constraint(self):
        result = auctions.bid_ceiling(self.lot, {**INPUTS, "registration_cash": 500000})
        self.assertEqual((result["status"], result["constraint"]), ("below_reserve", "registration_cash"))
        self.assertIsNone(result["bid_total"])

    def test_first_installment_cash_can_bind(self):
        result = auctions.bid_ceiling(self.lot, {**INPUTS, "first_cash": 4_700_000})
        self.assertEqual((result["bid_total"], result["constraint"]), (16_500_000, "first_cash"))

    def test_required_return_can_bind(self):
        result = auctions.bid_ceiling(self.lot, {**INPUTS, "required_return": 100})
        self.assertEqual((result["status"], result["constraint"]), ("below_reserve", "required_return"))

    def test_historical_or_incomplete_terms_keep_partial_reference(self):
        result = auctions.bid_ceiling(self.records["kphb-vii-22"], INPUTS)
        self.assertEqual(result["status"], "insufficient_evidence")
        self.assertEqual(result["reserve_total"], 22_788_000)
        self.assertIsNone(result["step_total"])
        result = auctions.bid_ceiling(self.lot, {key: val for key, val in INPUTS.items() if key != "exit_price"})
        self.assertIn("Expected resale proceeds", result["missing"])

    def test_rupees_per_acre_and_incompatible_extent_units(self):
        self.assertEqual(self.records["raidurg-p1-aug26"]["reserve_total"], 9_187_500_000)
        self.assertIsNone(self.records["khanamet-dec-bit-1"]["reserve_total"])

    def test_invalid_cash_period_and_number_inputs(self):
        for changes in ({"budget": True}, {"required_return": "NaN"},
                        {"registration_cash": 13_000_000}, {"holding_months": 1},
                        {"selling_cost": 27_000_000}, {"acquisition_cost": "10.001"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                auctions.bid_ceiling(self.lot, {**INPUTS, **changes})


class AuctionHttpTests(unittest.TestCase):
    def test_calendar_detail_and_versioned_calculation(self):
        original = auctions.view_of
        with patch.object(auctions, "view_of", side_effect=lambda lot, now=None: original(lot, now or NOW)), \
             patch.object(server, "browser_key", return_value=""):
            with server.ThreadingHTTPServer((server.HOST, 0), server.Site) as site:
                thread = Thread(target=site.serve_forever, daemon=True)
                thread.start()
                connection = HTTPConnection(server.HOST, site.server_port, timeout=5)
                try:
                    def request(method, path, payload=None):
                        connection.request(method, path, body=json.dumps(payload) if payload is not None else None,
                                           headers={"Content-Type": "application/json"})
                        response = connection.getresponse()
                        return response.status, response.read()

                    status, page = request("GET", "/auctions.html")
                    self.assertEqual(status, 200)
                    self.assertIn(b"auctions.js", page)
                    status, encoded = request("GET", "/api/v1/auctions?stage=upcoming&q=Plot%20284")
                    self.assertEqual(status, 200)
                    self.assertEqual(len(json.loads(encoded)["lots"]), 1)
                    path = "/api/v1/auctions/mokila-v-284"
                    status, encoded = request("GET", path)
                    self.assertEqual(status, 200)
                    lot = json.loads(encoded)
                    status, _ = request("POST", path + "/bid-ceiling", {**INPUTS, "terms_version": "expired"})
                    self.assertEqual(status, 409)
                    status, encoded = request("POST", path + "/bid-ceiling", {**INPUTS, "terms_version": lot["version"]})
                    self.assertEqual((status, json.loads(encoded)["bid_total"]), (200, 17100000))
                    status, _ = request("GET", "/api/v1/auctions/missing")
                    self.assertEqual(status, 404)
                    status, _ = request("GET", "/api/v1/auctions?stage=invalid")
                    self.assertEqual(status, 400)
                finally:
                    connection.close()
                    site.shutdown()
                    thread.join(timeout=5)
