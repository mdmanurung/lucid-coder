"""Toy pairs behind references/patterns.md P01, P04, P05 and P06.

Each pair holds an original and a candidate that must write the same CSV
bytes as a fixture written by hand. A mismatch means the example is not
equivalent; fix the example, never the fixture. The pairs say nothing about
which side readers find clearer.

Run: python3 -m pytest -q skills/review/tests (stdlib only; also runs with
python3 -m unittest discover -s skills/review/tests).
"""

import csv
import io
import unittest
from collections import Counter


def to_csv(rows):
    buffer = io.StringIO(newline="")
    csv.writer(buffer, lineterminator="\n").writerows(rows)
    return buffer.getvalue().encode("utf-8")


# P01: metadata aligned to matrix columns. Contract: unique keys, every
# column ID present.
def p01_original(column_ids, metadata):
    return to_csv([(i, next(v for k, v in metadata if k == i)) for i in column_ids])


def p01_candidate(column_ids, metadata):
    donor_by_sample = dict(metadata)
    sample_meta = [(sample_id, donor_by_sample[sample_id]) for sample_id in column_ids]
    return to_csv(sample_meta)


# P04: filter, then count per donor and cell type, as one expression or as
# named stages.
def p04_original(cells):
    return to_csv(
        [
            (d, t, n)
            for (d, t), n in sorted(
                Counter((d, t) for d, t, c in cells if c != "Unknown").items()
            )
        ]
    )


def p04_candidate(cells):
    eligible_cells = [
        (donor, cell_type)
        for donor, cell_type, condition in cells
        if condition != "Unknown"
    ]
    cell_counts = Counter(eligible_cells)
    return to_csv(
        [(donor, cell_type, n) for (donor, cell_type), n in sorted(cell_counts.items())]
    )


# P05: one threshold used by two decisions that share the same criterion.
def p05_original(group_a, group_b):
    return to_csv(
        [("A", sum(x >= 20 for x in group_a)), ("B", sum(x >= 20 for x in group_b))]
    )


def p05_candidate(group_a, group_b):
    min_cells = 20  # one eligibility criterion for both groups
    return to_csv(
        [
            ("A", sum(x >= min_cells for x in group_a)),
            ("B", sum(x >= min_cells for x in group_b)),
        ]
    )


# P06: the same total per condition, pasted or mapped. The empty condition C
# must still appear with 0.
def p06_original(values):
    return to_csv(
        [
            ("A", sum(v for c, v in values if c == "A")),
            ("B", sum(v for c, v in values if c == "B")),
            ("C", sum(v for c, v in values if c == "C")),
        ]
    )


def p06_candidate(values):
    conditions = ("A", "B", "C")
    totals = [
        (condition, sum(v for label, v in values if label == condition))
        for condition in conditions
    ]
    return to_csv(totals)


# Inputs are deliberately out of order, so a pair that sorts or aligns
# differently fails.
PAIRS = {
    "P01": (
        p01_original,
        p01_candidate,
        (["s2", "s1"], [("s1", "d1"), ("s2", "d2")]),
        b"s2,d2\ns1,d1\n",
    ),
    "P04": (
        p04_original,
        p04_candidate,
        (
            [
                ("d2", "T", "stim"),
                ("d1", "B", "stim"),
                ("d2", "T", "stim"),
                ("d1", "B", "Unknown"),
            ],
        ),
        b"d1,B,1\nd2,T,2\n",
    ),
    "P05": (
        p05_original,
        p05_candidate,
        ([19, 20, 21], [0, 20]),
        b"A,2\nB,1\n",
    ),
    "P06": (
        p06_original,
        p06_candidate,
        ([("B", 2), ("A", 1), ("B", 3)],),
        b"A,1\nB,5\nC,0\n",
    ),
}


class PatternPairTests(unittest.TestCase):
    def check(self, pattern):
        original, candidate, args, expected = PAIRS[pattern]
        self.assertEqual(original(*args), expected, f"{pattern} original")
        self.assertEqual(candidate(*args), expected, f"{pattern} candidate")

    def test_p01_alignment(self):
        self.check("P01")

    def test_p04_named_stages(self):
        self.check("P04")

    def test_p05_one_parameter(self):
        self.check("P05")

    def test_p06_one_map(self):
        self.check("P06")


if __name__ == "__main__":
    unittest.main()
