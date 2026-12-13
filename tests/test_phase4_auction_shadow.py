"""Prospective auction workflow tests on synthetic notices and outcomes."""
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest

import auction_shadow
import benchmark


def ist(value):
    return datetime.fromisoformat(value + "+05:30")


CAPTURED_AT = ist("2026-12-13T10:30:00")
SESSION = ist("2026-12-14T11:00:00")
OUTCOME = ist("2026-12-14T16:00:00")
CORRECTION = ist("2026-12-15T16:00:00")


def notice():
    lots = [
        {"attempt_id": "fixture-1", "parcel_id": "kokapet-17", "prior_attempt_id": "old-attempt",
         "area": "Kokapet", "starts_at": SESSION.isoformat(), "reserve": 110, "area_acres": 4.59,
         "comparable": True, "comparison_note": "Synthetic comparable", "unit": auction_shadow.UNIT},
        {"attempt_id": "fixture-2", "parcel_id": "fixture-plot-2",
         "area": "Kokapet", "starts_at": SESSION.isoformat(), "reserve": 120, "area_acres": 4.25,
         "comparable": True, "comparison_note": "Synthetic comparable", "unit": auction_shadow.UNIT},
        {"attempt_id": "fixture-3", "parcel_id": "fixture-plot-3",
         "area": "Khanamet", "starts_at": "2026-12-14T14:00:00+05:30",
         "comparable": False, "unit": "inr_total"},
    ]
    return {
        "release_id": "fixture-cohort", "issuer": "HMDA", "notice_version": "test-v1",
        "notice_url": "https://example.test/issuer-notice", "notice_published_at": "2026-12-10T10:00:00+05:30",
        "lot_count": len(lots), "lots": lots,
    }


def outcome(attempt="fixture-1", *, state="high_bid_reported", high=160, accepted=None, published=OUTCOME, **extra):
    return {
        "attempt_id": attempt, "source_url": "https://example.test/results", "source_published_at": published.isoformat(),
        "unit": auction_shadow.UNIT, "state": state, "reported_high": high, "accepted_price": accepted, **extra,
    }


class AuctionShadowTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.db = Path(temporary.name) / "research.sqlite3"
        self.notice = notice()
        self.identifier = self.notice["release_id"]

    def capture(self, now=CAPTURED_AT):
        return auction_shadow.capture(self.db, self.notice, now=now)

    def test_capture_freezes_complete_release_and_excludes_shared_parcels(self):
        frozen, changed = self.capture()
        self.assertTrue(changed)
        self.assertTrue(frozen["research_only"])
        self.assertEqual(frozen["target"], "reported_high_bid")
        self.assertEqual(frozen["benchmark_sha256"], benchmark.load_dataset()[1])
        self.assertEqual(auction_shadow.timestamp(frozen["captured_at"]), CAPTURED_AT)
        self.assertEqual(frozen["first_session"], SESSION.isoformat())
        first, second, outside = frozen["predictions"]
        self.assertNotIn("kokapet-17", first["training_parcels"])
        self.assertNotIn("kokapet-17", second["training_parcels"])
        self.assertEqual(first["training_release"], "kokapet-2025")
        self.assertAlmostEqual(first["prediction"] / first["reserve"], second["prediction"] / second["reserve"])
        self.assertEqual(outside["reason"], "outside_reviewed_cohort")
        self.assertIsNone(outside["prediction"])
        self.assertEqual(self.capture(now=OUTCOME), (frozen, False))
        self.notice["lots"][0]["reserve"] += 1
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.capture()

    def test_capture_rejects_after_first_session_or_before_publication(self):
        for now in (SESSION, OUTCOME, ist("2026-12-09T12:00:00")):
            with self.subTest(now=now), self.assertRaisesRegex(ValueError, "precede the first session"):
                self.capture(now)
        with self.assertRaisesRegex(sqlite3.OperationalError, "shadow_captures"):
            auction_shadow.report(self.db, self.identifier, as_of=OUTCOME)

    def test_incomplete_or_out_of_cohort_notice_cannot_create_capture(self):
        short = deepcopy(self.notice)
        short["lots"].pop()
        with self.assertRaisesRegex(ValueError, "complete issuer release"):
            auction_shadow.capture(self.db, short, now=CAPTURED_AT)
        duplicate = deepcopy(self.notice)
        duplicate["lots"][1]["parcel_id"] = duplicate["lots"][0]["parcel_id"]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            auction_shadow.capture(self.db, duplicate, now=CAPTURED_AT)
        out = deepcopy(self.notice)
        out["lots"] = [out["lots"][-1]]
        out["lot_count"] = 1
        with self.assertRaisesRegex(ValueError, "No lots qualify"):
            auction_shadow.capture(self.db, out, now=CAPTURED_AT)

    def test_same_day_historical_results_do_not_leak_into_capture(self):
        self.notice["notice_published_at"] = "2026-08-28T09:00:00+05:30"
        for lot in self.notice["lots"]:
            lot.update(area="Raidurg", starts_at="2026-08-31T11:00:00+05:30", comparable=True,
                       comparison_note="Synthetic review", unit=auction_shadow.UNIT, area_acres=5, reserve=139)
        taken, _ = self.capture(now=ist("2026-08-29T10:00:00"))
        self.assertTrue(all(row["training_release"] == "raidurg-2026-may-jun" for row in taken["predictions"]))

    def test_unknown_no_bid_and_award_are_separate_from_high_bid_score(self):
        frozen, _ = self.capture()
        before = auction_shadow.report(self.db, self.identifier, as_of=CAPTURED_AT)
        self.assertEqual(before["n_scored"], 0)
        self.assertTrue(all(row["state"] == "unknown" for row in before["results"]))
        revision, _ = auction_shadow.append_outcome(self.db, self.identifier, outcome(), now=OUTCOME)
        self.assertEqual(auction_shadow.append_outcome(self.db, self.identifier, outcome(), now=OUTCOME), (revision, False))
        auction_shadow.append_outcome(self.db, self.identifier, outcome("fixture-2", state="no_bid", high=None), now=OUTCOME)
        report = auction_shadow.report(self.db, self.identifier, as_of=OUTCOME)
        a, b, c = report["results"]
        self.assertEqual((a["state"], a["accepted_price"], b["state"], c["state"]),
                         ("high_bid_reported", None, "no_bid", "unknown"))
        self.assertEqual(report["n_scored"], 1)
        self.assertEqual(report["scores"]["reserve"]["median_absolute_error"], 50)
        self.assertEqual(report["predictions"], frozen["predictions"])
        self.assertEqual(report["scores"]["prior_local_median"]["median_absolute_error"],
                         abs(frozen["predictions"][0]["prior_local_median"] - 160))

    def test_corrections_are_append_only_and_prior_score_replays(self):
        self.capture()
        first, _ = auction_shadow.append_outcome(self.db, self.identifier, outcome(), now=OUTCOME)
        accepted = outcome(state="accepted", high=170, accepted=170, published=CORRECTION)
        with self.assertRaisesRegex(ValueError, "latest outcome"):
            auction_shadow.append_outcome(self.db, self.identifier, accepted, now=CORRECTION)
        accepted["supersedes"] = first
        second, _ = auction_shadow.append_outcome(self.db, self.identifier, accepted, now=CORRECTION)
        earlier = auction_shadow.report(self.db, self.identifier, as_of=OUTCOME)
        current = auction_shadow.report(self.db, self.identifier, as_of=CORRECTION)
        self.assertEqual(earlier["results"][0]["reported_high"], 160)
        self.assertEqual(current["results"][0]["accepted_price"], 170)
        self.assertEqual(current["scores"]["reserve"]["median_absolute_error"], 60)
        self.assertEqual([row["revision"] for row in current["results"][0]["outcomes"]], [first, second])
        self.assertEqual(current["captured_at"], earlier["captured_at"])

    def test_rejected_cancelled_and_invalid_prices_cannot_fill_missing_outcomes(self):
        self.capture()
        for specimen, reason in [
            (outcome(state="no_bid"), "reported high bid"),
            (outcome(state="unknown", accepted=161), "award evidence"),
            ({**outcome(), "unit": "inr_total"}, "price basis"),
            (outcome(high=109), "advertised reserve"),
            (outcome(published=CORRECTION), "Outcome dates"),
        ]:
            with self.subTest(specimen=specimen), self.assertRaisesRegex(ValueError, reason):
                auction_shadow.append_outcome(self.db, self.identifier, specimen, now=OUTCOME)
        auction_shadow.append_outcome(self.db, self.identifier, outcome(state="cancelled"), now=OUTCOME)
        report = auction_shadow.report(self.db, self.identifier, as_of=OUTCOME)
        self.assertEqual(report["results"][0]["state"], "cancelled")
        self.assertEqual(report["results"][0]["reported_high"], 160)
        self.assertEqual(report["n_scored"], 0)
