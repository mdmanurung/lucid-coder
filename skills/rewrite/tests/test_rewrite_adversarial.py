"""Adversarial fixtures from the bundle FIXTURE_MATRIX: output, behavior and
evidence rows that run without R. Cases already in test_rewrite_v2.py and
test_rewrite_reference.py are not repeated here.

Each case drives the real fixture runner on a trusted toy script.
"""

import copy
import tempfile
import unittest
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from contracts import canonical_digest
from equivalence import ComparisonError
from evidence import verify_rewrite
from fixture_runner import run_fixture

# Two stages: totals, then a downstream summary that reads the totals file.
ORIGINAL = """from pathlib import Path
import random
rows = Path("inputs/counts.tsv").read_text().splitlines()
values = [int(x) for x in rows]
Path("outputs").mkdir()
Path("outputs/total.tsv").write_text(str(sum(values)) + "\\n")
random.seed(1)
Path("outputs/draw.tsv").write_text(str(random.randint(0, 999)) + "\\n")
total = int(Path("outputs/total.tsv").read_text())
Path("outputs/summary.tsv").write_text(f"total\\t{total}\\n")
"""
CANDIDATE = """from pathlib import Path
import random
counts = [int(row) for row in Path("inputs/counts.tsv").read_text().splitlines()]
output = Path("outputs")
output.mkdir()
(output / "total.tsv").write_text(f"{sum(counts)}\\n")
random.seed(1)
(output / "draw.tsv").write_text(f"{random.randint(0, 999)}\\n")
total = int((output / "total.tsv").read_text())
(output / "summary.tsv").write_text(f"total\\t{total}\\n")
"""
REQUIRED = ["outputs/draw.tsv", "outputs/summary.tsv", "outputs/total.tsv"]


def truth(root, completed):
    return (root / "outputs/total.tsv").read_bytes() == b"6\n" and (
        root / "outputs/summary.tsv"
    ).read_bytes() == b"total\t6\n"


def behavior(root, completed):
    return (
        completed is not None and completed.returncode == 0 and completed.stderr == b""
    )


class AdversarialFixtures(unittest.TestCase):
    def setUp(self):
        self.contract = dict(
            version=2,
            policy="strict-byte",
            roots=["outputs"],
            required_files=REQUIRED,
            input_files=["inputs/counts.tsv"],
            stages=["aggregate", "summarise"],
            exclusions=[],
            candidate_runs=1,
        )
        self.request = dict(
            version=2,
            request_id="adv1",
            parent_id=None,
            operation="rewrite",
            governance="standalone",
            scope=["code"],
            write_scope=["code"],
            output_policy="strict-byte",
            scientific_changes_allowed=False,
            output_contract_sha256=canonical_digest(self.contract),
            plan_hash=None,
            session_id="s1",
        )
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.original, self.candidate, self.inputs = [
            root / x for x in ("a", "b", "in")
        ]
        for d, body in [(self.original, ORIGINAL), (self.candidate, CANDIDATE)]:
            (d / "code").mkdir(parents=True)
            (d / "code/main.py").write_text(body)
        (self.inputs / "inputs").mkdir(parents=True)
        (self.inputs / "inputs/counts.tsv").write_text("1\n2\n3\n")

    def run_case(self, body=None, **kw):
        if body is not None:
            (self.candidate / "code/main.py").write_text(body)
        args = (self.original, self.candidate, self.inputs, truth, behavior)
        return run_fixture(self.request, self.contract, *args, **kw)

    def test_positive_control_passes(self):
        obs, errors = self.run_case()
        self.assertEqual(errors, [])
        self.assertEqual(len(obs["baseline_runs"]), 2)
        self.assertEqual(len(obs["candidate_runs"]), 1)

    # output rows ---------------------------------------------------------------

    def test_omitted_downstream_stage(self):
        body = CANDIDATE.split("total = int(")[0]
        _, errors = self.run_case(body)
        self.assertIn("incomplete or unexpected output coverage", errors)
        self.assertIn("direct comparison failed", errors)

    def test_unexpected_intermediate_in_output_root(self):
        _, errors = self.run_case(CANDIDATE + '(output / "tmp.rds").write_text("x")\n')
        self.assertIn("incomplete or unexpected output coverage", errors)

    def test_hidden_output(self):
        _, errors = self.run_case(CANDIDATE + '(output / ".cache").write_text("x")\n')
        self.assertIn("incomplete or unexpected output coverage", errors)

    def test_empty_directory_in_output(self):
        _, errors = self.run_case(CANDIDATE + '(output / "empty").mkdir()\n')
        self.assertIn("direct comparison failed", errors)

    def test_symlink_output_blocks(self):
        body = CANDIDATE + '(output / "alias.tsv").symlink_to("total.tsv")\n'
        with self.assertRaises(ComparisonError):
            self.run_case(body)

    def test_candidate_cannot_read_baseline_outputs(self):
        # A candidate that searches sibling run roots for original outputs and
        # copies them. The bundle runner let this pass all gates; the port runs
        # candidates first and deletes each run root, so it finds nothing.
        body = (
            "from pathlib import Path\nimport shutil, sys\n"
            'found = [*Path("..").glob("*/outputs"), *Path("../..").glob("*/run/outputs")]\n'
            'found = [p for p in found if p.resolve() != Path("outputs").resolve()]\n'
            "if not found: sys.exit(1)\n"
            'shutil.copytree(found[0], "outputs")\n'
        )
        _, errors = self.run_case(body)
        self.assertTrue(any(e.startswith("failed execution") for e in errors))

    def test_preexisting_artifact_in_original_blocks(self):
        (self.original / "outputs").mkdir()
        (self.original / "outputs/total.tsv").write_text("6\n")
        with self.assertRaises(ValueError):
            self.run_case()

    # behavior rows -------------------------------------------------------------

    def test_rng_consumption_changes_output(self):
        body = CANDIDATE.replace(
            "random.seed(1)\n", "random.seed(1)\nrandom.random()\n"
        )
        _, errors = self.run_case(body)
        self.assertIn("direct comparison failed", errors)

    def test_changed_public_error_text(self):
        body = CANDIDATE + 'import sys\nsys.stderr.write("note: done\\n")\n'
        _, errors = self.run_case(body)
        self.assertIn("scientific/behavior check failed or stale", errors)

    def test_write_outside_workspace_root_is_seen_inside(self):
        _, errors = self.run_case(
            CANDIDATE + 'Path("code/cache.txt").write_text("x")\n'
        )
        self.assertIn("unexpected workspace writes", errors)

    def test_transient_write_is_not_observable(self):
        # Known limit (spec 06): a snapshot cannot see a file written then removed.
        # The runner passes it, so SKILL.md must report this scope gap.
        body = CANDIDATE + 'p = Path("scratch.txt")\np.write_text("x")\np.unlink()\n'
        _, errors = self.run_case(body)
        self.assertEqual(errors, [])

    # science rows --------------------------------------------------------------

    def test_known_wrong_baseline_blocks_even_when_candidate_fixes_it(self):
        wrong = ORIGINAL.replace("sum(values)", "sum(values) + 1")
        (self.original / "code/main.py").write_text(wrong)
        _, errors = self.run_case()
        self.assertIn("scientific/behavior check failed or stale", errors)
        self.assertIn("direct comparison failed", errors)

    # evidence rows -------------------------------------------------------------

    def test_forged_observations_rejected(self):
        obs, errors = self.run_case()
        self.assertEqual(errors, [])
        mutations = {
            "wrong revision": lambda o: o.update(baseline_code_sha256="0" * 64),
            "missing check definition": lambda o: o.pop("check_definition_sha256"),
            "check from other definition": lambda o: o["checks"][0].update(
                definition_sha256="0" * 64
            ),
            "duplicate run": lambda o: o["baseline_runs"].append(
                copy.deepcopy(o["baseline_runs"][0])
            ),
            "one original run": lambda o: o["baseline_runs"].pop(),
            "claimed pass for failed run": lambda o: o["candidate_runs"][0].update(
                exit_code=1
            ),
            "stale request": lambda o: o.update(request_sha256="0" * 64),
            "omitted changed file": lambda o: o.update(reported_changed_paths=[]),
            "comparison claims equal on changed path": lambda o: o["comparisons"][
                0
            ].update(changed_paths=["outputs/total.tsv"]),
        }
        for name, mutate in mutations.items():
            with self.subTest(name):
                bad = copy.deepcopy(obs)
                mutate(bad)
                self.assertTrue(verify_rewrite(self.request, self.contract, bad))

    def test_mx_binding_needs_matching_approval_instance(self):
        obs, _ = self.run_case()
        request = dict(self.request, governance="mx", plan_hash="ae66cf89")
        bound = copy.deepcopy(obs)
        bound["request_sha256"] = canonical_digest(request)
        bound["approval"] = dict(
            plan_hash="ae66cf89", instance_id="i1", session_id="s1", status="current"
        )
        for run in bound["baseline_runs"] + bound["candidate_runs"]:
            run.update(receipt_ref="receipt-line", approval_instance="i1")
        self.assertEqual(verify_rewrite(request, self.contract, bound), [])
        cases = {
            "other approval instance": lambda o: o["candidate_runs"][0].update(
                approval_instance="i2"
            ),
            "missing receipt": lambda o: o["baseline_runs"][1].pop("receipt_ref"),
            "expired approval": lambda o: o["approval"].update(status="expired"),
            "other session": lambda o: o["approval"].update(session_id="s2"),
            "other plan": lambda o: o["approval"].update(plan_hash="deadbeef"),
        }
        for name, mutate in cases.items():
            with self.subTest(name):
                bad = copy.deepcopy(bound)
                mutate(bad)
                self.assertTrue(verify_rewrite(request, self.contract, bad))


if __name__ == "__main__":
    unittest.main()
