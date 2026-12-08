"""Ported from the v3 bundle tests/test_reference.py (TreeTests; PolicyTests stay with policy.py in WP5); run with pytest from the repo root."""  # noqa: E501

import gzip
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from equivalence import ComparisonError, compare, manifest, manifest_digest


class TreeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.a, self.b = root / "a", root / "b"
        for d in (self.a, self.b):
            d.mkdir()
            (d / "empty").mkdir()
            (d / "data.tsv").write_bytes(b"donor\tvalue\nA\t1\n")

    def test_equal(self):
        out = compare(self.a, self.b)
        self.assertEqual(out["status"], "equal")
        self.assertEqual(out["identical_files"], 1)
        self.assertEqual(
            out["baseline_manifest_sha256"], out["candidate_manifest_sha256"]
        )

    def test_same_size_different_bytes(self):
        (self.b / "data.tsv").write_bytes(b"donor\tvalue\nA\t2\n")
        self.assertEqual(compare(self.a, self.b)["changed_paths"], ["data.tsv"])

    def test_row_order(self):
        (self.a / "data.tsv").write_text("A\t1\nB\t2\n")
        (self.b / "data.tsv").write_text("B\t2\nA\t1\n")
        self.assertEqual(compare(self.a, self.b)["status"], "different")

    def test_missing_and_extra(self):
        (self.b / "data.tsv").rename(self.b / "renamed.tsv")
        out = compare(self.a, self.b)
        self.assertEqual(out["missing_paths"], ["data.tsv"])
        self.assertEqual(out["added_paths"], ["renamed.tsv"])

    def test_empty_directory(self):
        (self.b / "empty").rmdir()
        self.assertEqual(compare(self.a, self.b)["missing_paths"], ["empty"])

    def test_symlink(self):
        (self.b / "alias").symlink_to(self.a / "data.tsv")
        with self.assertRaises(ComparisonError):
            compare(self.a, self.b)

    def test_symlink_directory(self):
        (self.b / "alias").symlink_to(self.a, target_is_directory=True)
        with self.assertRaises(ComparisonError):
            compare(self.a, self.b)

    def test_hardlinked_file(self):
        (self.b / "data.tsv").unlink()
        os.link(self.a / "data.tsv", self.b / "data.tsv")
        with self.assertRaises(ComparisonError):
            compare(self.a, self.b)

    def test_hardlinked_file_different_name(self):
        os.link(self.a / "data.tsv", self.b / "different.tsv")
        with self.assertRaises(ComparisonError):
            compare(self.a, self.b)

    def test_empty_root_rejected(self):
        (self.a / "data.tsv").unlink()
        with self.assertRaises(ComparisonError):
            manifest(self.a)

    def test_same_or_nested_root_rejected(self):
        for target in (self.a, self.a / "empty"):
            with self.assertRaises(ComparisonError):
                compare(self.a, target)

    def test_gzip_metadata_is_real_difference(self):
        for directory, stamp in ((self.a, 1), (self.b, 2)):
            (directory / "data.gz").write_bytes(gzip.compress(b"same", mtime=stamp))
        self.assertEqual(compare(self.a, self.b)["changed_paths"], ["data.gz"])

    def test_manifest_stable_order(self):
        self.assertEqual(
            manifest_digest(manifest(self.a)), manifest_digest(manifest(self.b))
        )

    def test_detect_mutation_after_first_snapshot(self):
        import equivalence

        real = equivalence.equal_bytes

        def mutate(a, b):
            result = real(a, b)
            b.write_bytes(b"changed")
            return result

        with patch.object(equivalence, "equal_bytes", side_effect=mutate):
            with self.assertRaises(ComparisonError):
                compare(self.a, self.b)

    def test_direct_byte_check_even_if_manifest_matches(self):
        # Simulate the comparator detecting a discrepancy beyond hash equality.
        with patch("equivalence.equal_bytes", return_value=False):
            self.assertEqual(compare(self.a, self.b)["status"], "different")


if __name__ == "__main__":
    unittest.main()
