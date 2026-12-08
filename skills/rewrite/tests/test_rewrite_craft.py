"""Ported from the v3 bundle tests/test_craft.py (CraftTests; pattern pairs go with WP2B, HumanSummaryTests with WP6); run with pytest from the repo root."""  # noqa: E501

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from craft import triage  # noqa: E402

DIGEST = "a" * 64


def review():
    return {
        "context": "analysis",
        "source_digest": DIGEST,
        "scientific_status": "no-known-defect",
        "assessments": [
            {
                "dimension": f"C{i}",
                "status": "no-issue",
                "reason": "synthetic observation",
            }
            for i in range(1, 6)
        ],
    }


def finding():
    return {
        "dimension": "C3",
        "status": "finding",
        "reason": "duplicated criterion",
        "location": {"path": "scripts/a.R", "start": 10, "end": 11},
        "reader_task": "change threshold",
        "observed_burden": "two definitions of same criterion",
        "minimal_change": "share one parameter",
        "expected_benefit": "one logical definition",
        "tradeoffs": "confirm scope and output bytes",
        "observation_status": "observed",
    }


class CraftTests(unittest.TestCase):
    def run_review(self, r):
        return triage(r, observed_source_digest=DIGEST)

    def test_no_change(self):
        self.assertEqual(self.run_review(review()), "no-change")

    def test_supported_finding(self):
        r = review()
        r["assessments"][2] = finding()
        self.assertEqual(self.run_review(r), "propose-minimal-change")

    def test_missing_coverage(self):
        r = review()
        r["assessments"].pop()
        with self.assertRaises(ValueError):
            self.run_review(r)

    def test_unknown_not_good(self):
        r = review()
        r["assessments"][0]["status"] = "not-assessed"
        self.assertEqual(self.run_review(r), "insufficient-evidence")

    def test_all_not_applicable(self):
        r = review()
        for x in r["assessments"]:
            x["status"] = "not-applicable"
        self.assertEqual(self.run_review(r), "insufficient-evidence")

    def test_stale(self):
        r = review()
        r["source_digest"] = "b" * 64
        self.assertEqual(self.run_review(r), "stale-review")

    def test_wrong_science(self):
        r = review()
        r["scientific_status"] = "known-defect"
        r["assessments"][2] = finding()
        self.assertEqual(self.run_review(r), "route-scientific-correction")

    def test_unresolved_science(self):
        r = review()
        r["scientific_status"] = "unresolved"
        self.assertEqual(self.run_review(r), "insufficient-evidence")

    def test_hypothesis(self):
        r = review()
        f = finding()
        f["observation_status"] = "hypothesis"
        r["assessments"][2] = f
        self.assertEqual(self.run_review(r), "insufficient-evidence")

    def test_bad_line(self):
        r = review()
        f = finding()
        f["location"]["end"] = 2
        r["assessments"][2] = f
        with self.assertRaises(ValueError):
            self.run_review(r)

    def test_scope_escape(self):
        r = review()
        f = finding()
        f["location"]["path"] = "../a.R"
        r["assessments"][2] = f
        with self.assertRaises(ValueError):
            self.run_review(r)

    def test_no_reader_task(self):
        r = review()
        f = finding()
        f["reader_task"] = ""
        r["assessments"][2] = f
        with self.assertRaises(ValueError):
            self.run_review(r)

    def test_cap(self):
        r = review()
        r["assessments"][2:3] = [finding() for _ in range(11)]
        with self.assertRaises(ValueError):
            self.run_review(r)

    def test_contradictory_dimension(self):
        r = review()
        r["assessments"].append(finding())
        with self.assertRaises(ValueError):
            self.run_review(r)
