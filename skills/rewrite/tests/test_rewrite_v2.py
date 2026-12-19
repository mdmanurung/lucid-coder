"""Ported from the v3 bundle tests/test_v2.py; run with pytest from the repo root."""

import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from contracts import (
    canonical_digest,
    context_errors,
    load_packet,
    output_errors,
    path_ok,
    request_errors,
)
from evidence import verify_rewrite
from fixture_runner import run_fixture

ORIGINAL = """from pathlib import Path\nrows = Path("inputs/counts.tsv").read_text().splitlines()\nvalues = [int(x) for x in rows]\nPath("outputs").mkdir()\nPath("outputs/total.tsv").write_text(str(sum(values)) + "\\n")\nPath("outputs/n.tsv").write_text(str(len(values)) + "\\n")\n"""  # noqa: E501
CANDIDATE = """from pathlib import Path\ncounts = [int(row) for row in Path("inputs/counts.tsv").read_text().splitlines()]\noutput = Path("outputs")\noutput.mkdir()\n(output / "total.tsv").write_text(f"{sum(counts)}\\n")\n(output / "n.tsv").write_text(f"{len(counts)}\\n")\n"""  # noqa: E501


def truth(root, completed):
    return (root / "outputs/total.tsv").read_bytes() == b"6\n" and (
        root / "outputs/n.tsv"
    ).read_bytes() == b"3\n"


def behavior(root, completed):
    return (
        completed is not None
        and completed.returncode == 0
        and completed.stderr == b""
        and completed.stdout == b""
    )


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.contract = dict(
            version=2,
            policy="strict-byte",
            roots=["outputs"],
            required_files=["outputs/n.tsv", "outputs/total.tsv"],
            input_files=["inputs/counts.tsv"],
            stages=["aggregate"],
            exclusions=[],
            candidate_runs=2,
        )
        self.request = dict(
            version=2,
            request_id="r1",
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

    def test_valid(self):
        self.assertEqual(request_errors(self.request), [])
        self.assertEqual(output_errors(self.contract), [])

    def test_scope_escape(self):
        self.request["write_scope"] = ["code-other"]
        self.assertTrue(request_errors(self.request))

    def test_parent_cycle(self):
        self.request["parent_id"] = "r1"
        self.assertTrue(request_errors(self.request))

    def test_mx_without_plan(self):
        self.request["governance"] = "mx"
        self.assertTrue(request_errors(self.request))

    def test_review_readonly(self):
        self.request["operation"] = "review"
        self.assertTrue(request_errors(self.request))

    def test_contract_overlap(self):
        self.contract["roots"].append("outputs/inner")
        self.assertTrue(output_errors(self.contract))

    def test_missing_stage(self):
        self.contract["stages"] = []
        self.assertTrue(output_errors(self.contract))

    def test_input_overlap(self):
        self.contract["input_files"] = ["outputs/a"]
        self.assertTrue(output_errors(self.contract))

    def test_exclusion(self):
        self.contract["exclusions"] = ["outputs/n.tsv"]
        self.assertTrue(output_errors(self.contract))

    def test_unsafe_paths(self):
        for p in (
            "/x",
            "../x",
            "a//b",
            "a/./b",
            "a/../b",
            "a/.git/x",
            "a/.mycelium-extra/x",
            "a/.lucid-lab/x",
            "C:x",
            "a\\b",
            "a\x7f",
        ):
            self.assertFalse(path_ok(p), p)

    def test_duplicate_keys(self):
        with self.assertRaises(ValueError):
            load_packet(b'{"a":1,"a":2}')

    def test_oversized_packet(self):
        with self.assertRaises(ValueError):
            load_packet(b" " * 70000)

    def test_nan(self):
        with self.assertRaises(ValueError):
            load_packet(b'{"a": NaN}')

    def test_context_source(self):
        p = {
            "status": "complete",
            "items": [
                {
                    "source": {
                        "path": "x.md",
                        "line_start": 3,
                        "line_end": 1,
                        "sha256": "a" * 64,
                    }
                }
            ],
        }
        self.assertTrue(context_errors(p))

    def test_contested_context(self):
        p = {
            "status": "complete",
            "items": [
                {
                    "source": {
                        "path": "x.md",
                        "line_start": 1,
                        "line_end": 3,
                        "sha256": "a" * 64,
                    },
                    "status": "contested",
                    "consequential": True,
                    "authority": "evidence",
                }
            ],
        }
        self.assertTrue(context_errors(p))

    def test_unconfirmed_binding(self):
        p = {
            "status": "partial",
            "items": [
                {
                    "source": {
                        "path": "x.md",
                        "line_start": 1,
                        "line_end": 3,
                        "sha256": "a" * 64,
                    },
                    "status": "unknown",
                    "consequential": True,
                    "authority": "binding",
                }
            ],
        }
        self.assertTrue(context_errors(p))


class ExecutionTests(ContractTests):
    # Inherit setup but avoid repeating base cases in this class below.
    def setUp(self):
        super().setUp()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.original, self.candidate, self.inputs = [
            root / x for x in ("a", "b", "input")
        ]
        for d, body in [(self.original, ORIGINAL), (self.candidate, CANDIDATE)]:
            (d / "code").mkdir(parents=True)
            (d / "code/main.py").write_text(body)
        (self.inputs / "inputs").mkdir(parents=True)
        (self.inputs / "inputs/counts.tsv").write_text("1\n2\n3\n")

    def run_case(self, body=None, **kw):
        if body is not None:
            (self.candidate / "code/main.py").write_text(body)
        return run_fixture(
            self.request,
            self.contract,
            self.original,
            self.candidate,
            self.inputs,
            truth,
            behavior,
            **kw,
        )

    def test_actual_execution_pass(self):
        obs, errs = self.run_case()
        self.assertEqual(errs, [])
        self.assertEqual(len(obs["candidate_runs"]), 2)
        self.assertEqual(len(obs["comparisons"]), 3)

    def test_missing_output(self):
        _, e = self.run_case(
            CANDIDATE.replace('(output / "n.tsv").write_text(f"{len(counts)}\\n")', "")
        )
        self.assertIn("incomplete or unexpected output coverage", e)

    def test_added_output(self):
        _, e = self.run_case(CANDIDATE + '(output/"extra").write_text("x")\n')
        self.assertIn("incomplete or unexpected output coverage", e)

    def test_changed_bytes(self):
        _, e = self.run_case(CANDIDATE.replace("sum(counts)", "sum(counts)+1"))
        self.assertIn("direct comparison failed", e)

    def test_both_wrong(self):
        (self.original / "code/main.py").write_text(
            ORIGINAL.replace("sum(values)", "sum(values)+1")
        )
        _, e = self.run_case(CANDIDATE.replace("sum(counts)", "sum(counts)+1"))
        self.assertIn("scientific/behavior check failed or stale", e)
        self.assertNotIn("direct comparison failed", e)

    def test_failed_after_output(self):
        _, e = self.run_case(CANDIDATE + "raise SystemExit(1)\n")
        self.assertTrue(any(x.startswith("failed execution") for x in e))

    def test_input_mutation(self):
        _, e = self.run_case(CANDIDATE + 'Path("inputs/counts.tsv").write_text("2")\n')
        self.assertIn("inputs changed", e)
        self.assertIn("unexpected workspace writes", e)

    def test_external_workspace_write(self):
        _, e = self.run_case(CANDIDATE + 'Path("extra.txt").write_text("x")\n')
        self.assertIn("unexpected workspace writes", e)

    def test_warning(self):
        _, e = self.run_case(
            CANDIDATE + 'import sys\nprint("warning",file=sys.stderr)\n'
        )
        self.assertIn("scientific/behavior check failed or stale", e)

    def test_mode_change(self):
        _, e = self.run_case(CANDIDATE + '(output/"total.tsv").chmod(0o755)\n')
        self.assertIn("direct comparison failed", e)

    def test_hidden_changed_file(self):
        _, e = self.run_case(reported_paths=[])
        self.assertIn("reported change list differs from actual diff", e)

    def test_scope_violation(self):
        (self.candidate / "unexpected.py").write_text("# unexpected\n")
        _, e = self.run_case()
        self.assertIn("actual change outside write scope", e)

    def test_stale_and_forged_evidence(self):
        o, e = self.run_case()
        self.assertEqual(e, [])
        for mutate in [
            lambda x: x.update(current_candidate_code_sha256="0" * 64),
            lambda x: x["candidate_runs"][1].update(
                run_id=x["candidate_runs"][0]["run_id"]
            ),
            lambda x: x["comparisons"].pop(),
            lambda x: x["checks"].pop(),
            lambda x: x["candidate_runs"][0].update(code_sha256="0" * 64),
            lambda x: x["candidate_runs"][0].update(output_files=[]),
            lambda x: x.update(contract_sha256="0" * 64),
            lambda x: x["candidate_runs"][0].update(inputs_before_sha256="0" * 64),
        ]:
            bad = copy.deepcopy(o)
            mutate(bad)
            self.assertTrue(verify_rewrite(self.request, self.contract, bad))

    def test_mx_demo_refuses(self):
        self.request.update(governance="mx", plan_hash="12345678")
        with self.assertRaises(ValueError):
            self.run_case()

    def test_candidate_preexisting_output(self):
        (self.candidate / "outputs").mkdir()
        (self.candidate / "outputs/total.tsv").write_text("6\n")
        with self.assertRaises(ValueError):
            self.run_case()


# Contract tests run once; inherited cases are not extra evidence.
for name in list(ContractTests.__dict__):
    if name.startswith("test_"):
        setattr(ExecutionTests, name, None)
