"""CLI tests for scripts/rewrite.py: the five synthetic demos of the skill flow.

1. clear code -> no-change (no edit, nothing staged)
2. missing coverage -> insufficient-evidence
3. a justified rewrite passes all four gates and is applied without a commit
4. a known-wrong baseline blocks
5. discard keeps the user's own edits in the checkout
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_DIR / "scripts" / "rewrite.py"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
from contracts import canonical_digest

ORIGINAL = """from pathlib import Path
rows = Path("inputs/counts.tsv").read_text().splitlines()
values = [int(x) for x in rows]
Path("outputs").mkdir()
Path("outputs/total.tsv").write_text(str(sum(values)) + "\\n")
Path("outputs/n.tsv").write_text(str(len(values)) + "\\n")
"""
CANDIDATE = """from pathlib import Path
counts = [int(row) for row in Path("inputs/counts.tsv").read_text().splitlines()]
output = Path("outputs")
output.mkdir()
(output / "total.tsv").write_text(f"{sum(counts)}\\n")
(output / "n.tsv").write_text(f"{len(counts)}\\n")
"""
# Independent oracle: the expected total for inputs 1, 2, 3 is 6, set by hand.
TRUTH = """from pathlib import Path
import sys
ok = Path("outputs/total.tsv").read_bytes() == b"6\\n"
ok = ok and Path("outputs/n.tsv").read_bytes() == b"3\\n"
sys.exit(0 if ok else 1)
"""
# Public behavior: exit 0, nothing on stdout or stderr.
BEHAVIOR = """import os, sys
from pathlib import Path
streams = Path(os.environ["LC_REWRITE_STREAMS"])
quiet = (streams / "stdout").read_bytes() == b"" == (streams / "stderr").read_bytes()
sys.exit(0 if quiet and (streams / "exit_code").read_text() == "0" else 1)
"""


def run(*argv):
    done = subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, argv)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    return done.returncode, json.loads(done.stdout)


def review(digest, c3=None, unassessed=()):
    rows = [
        {"dimension": f"C{i}", "status": "no-issue", "reason": "read the whole script"}
        for i in range(1, 6)
    ]
    for row in rows:
        if row["dimension"] in unassessed:
            row.update(
                status="not-assessed", reason="no independent oracle in the repo"
            )
    if c3:
        rows[2] = c3
    return {
        "context": "analysis",
        "source_digest": digest,
        "scientific_status": "no-known-defect",
        "assessments": rows,
    }


class RewriteCli(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.root = self.tmp / "project"
        (self.root / "code").mkdir(parents=True)
        (self.root / "code/main.py").write_text(ORIGINAL)
        (self.root / "inputs").mkdir()
        (self.root / "inputs/counts.tsv").write_text("1\n2\n3\n")
        (self.root / "notes.md").write_text("user notes\n")
        checks = self.tmp / "checks"
        checks.mkdir()
        (checks / "truth.py").write_text(TRUTH)
        (checks / "behavior.py").write_text(BEHAVIOR)
        self.contract = dict(
            version=2,
            policy="strict-byte",
            roots=["outputs"],
            required_files=["outputs/n.tsv", "outputs/total.tsv"],
            input_files=["inputs/counts.tsv"],
            stages=["aggregate"],
            exclusions=[],
            candidate_runs=1,
        )
        request = dict(
            version=2,
            request_id="demo1",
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
        self.files = {
            "contract": self.write("contract.json", self.contract),
            "request": self.write("request.json", request),
            "run": self.write(
                "run.json",
                {
                    "argv": [sys.executable, "-B", "code/main.py"],
                    "checks": {
                        "independent-truth": [sys.executable, str(checks / "truth.py")],
                        "public-behavior": [
                            sys.executable,
                            str(checks / "behavior.py"),
                        ],
                    },
                    "timeout": 30,
                },
            ),
        }
        self.stage_dir = self.tmp / "stage"

    def write(self, name, value):
        path = self.tmp / name
        path.write_text(json.dumps(value))
        return path

    def digest(self):
        return run("digest", "--root", self.root, "--scope", "code")[1]["source_digest"]

    def stage(self):
        code, out = run(
            "stage",
            "--root", self.root,
            "--request", self.files["request"],
            "--contract", self.files["contract"],
            "--stage-dir", self.stage_dir,
        )  # fmt: skip
        self.assertEqual((code, out["status"]), (0, "staged"))
        return Path(out["edit_here"])

    def test_demo1_clear_code_is_no_change(self):
        record = self.write("record.json", review(self.digest()))
        code, out = run(
            "assess", "--root", self.root, "--scope", "code", "--record", record
        )
        self.assertEqual((code, out["outcome"]), (0, "no-change"))
        self.assertEqual((self.root / "code/main.py").read_text(), ORIGINAL)
        self.assertFalse(self.stage_dir.exists())

    def test_demo2_missing_coverage_is_insufficient_evidence(self):
        record = self.write("record.json", review(self.digest(), unassessed=("C1",)))
        code, out = run(
            "assess", "--root", self.root, "--scope", "code", "--record", record
        )
        self.assertEqual((code, out["outcome"]), (1, "insufficient-evidence"))
        # The same at verify time: a run without an independent truth check.
        self.stage()
        run_json = json.loads(self.files["run"].read_text())
        del run_json["checks"]["independent-truth"]
        no_oracle = self.write("run-no-oracle.json", run_json)
        code, out = run("verify", "--stage-dir", self.stage_dir, "--run", no_oracle)
        self.assertEqual((code, out["status"]), (1, "insufficient-evidence"))
        self.assertEqual(out["missing_checks"], ["independent-truth"])

    def test_demo3_justified_rewrite_passes_four_gates(self):
        finding = {
            "dimension": "C2",
            "status": "finding",
            "reason": "output folder named three times",
            "location": {"path": "code/main.py", "start": 4, "end": 6},
            "reader_task": "change the output folder",
            "observed_burden": "three literal paths to edit",
            "minimal_change": "one output variable",
            "expected_benefit": "one definition to change",
            "tradeoffs": "none beyond output bytes, checked by the gate",
            "observation_status": "observed",
        }
        record = review(self.digest())
        record["assessments"][1] = finding
        record_path = self.write("record.json", record)
        code, out = run(
            "assess", "--root", self.root, "--scope", "code", "--record", record_path
        )
        self.assertEqual((code, out["outcome"]), (0, "candidate"))
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        code, out = run(
            "verify", "--stage-dir", self.stage_dir, "--run", self.files["run"]
        )
        self.assertEqual((code, out["status"]), (0, "pass"), out)
        self.assertEqual(set(out["gates"].values()), {"pass"})
        self.assertEqual(out["runs"], ["baseline-1", "baseline-2", "candidate-1"])
        self.assertEqual(out["authority"], "local evidence only; not an MX receipt")
        code, out = run("apply", "--root", self.root, "--stage-dir", self.stage_dir)
        self.assertEqual((code, out["status"]), (0, "applied"))
        self.assertEqual(out["paths"], ["code/main.py"])
        self.assertEqual((self.root / "code/main.py").read_text(), CANDIDATE)

    def test_demo3b_candidate_edited_after_verify_cannot_apply(self):
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        self.assertEqual(
            run("verify", "--stage-dir", self.stage_dir, "--run", self.files["run"])[0],
            0,
        )
        (candidate / "code/main.py").write_text(CANDIDATE + "# late edit\n")
        code, out = run("apply", "--root", self.root, "--stage-dir", self.stage_dir)
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn("candidate changed after verification", out["errors"])
        self.assertEqual((self.root / "code/main.py").read_text(), ORIGINAL)

    def test_demo4_known_wrong_baseline_blocks(self):
        wrong = ORIGINAL.replace("sum(values)", "sum(values) + 1")
        (self.root / "code/main.py").write_text(wrong)
        candidate = self.stage()
        (candidate / "code/main.py").write_text(
            CANDIDATE.replace("sum(counts)", "sum(counts) + 1")
        )
        code, out = run(
            "verify", "--stage-dir", self.stage_dir, "--run", self.files["run"]
        )
        self.assertEqual((code, out["status"]), (1, "blocked-known-wrong-baseline"))
        self.assertEqual(out["wrong_baseline_runs"], ["baseline-1", "baseline-2"])
        self.assertEqual(out["gates"]["4-science"], "fail")
        # Outputs agree byte for byte, yet the rewrite is not accepted.
        self.assertEqual(out["gates"]["1-output-tree"], "pass")
        code, out = run("apply", "--root", self.root, "--stage-dir", self.stage_dir)
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertEqual((self.root / "code/main.py").read_text(), wrong)

    def test_demo5_discard_keeps_user_edits(self):
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        # The user keeps working in the checkout while the candidate is staged.
        user_edit = ORIGINAL + "# user's own edit\n"
        (self.root / "code/main.py").write_text(user_edit)
        (self.root / "notes.md").write_text("user notes, edited\n")
        self.assertEqual(
            run("verify", "--stage-dir", self.stage_dir, "--run", self.files["run"])[0],
            0,
        )
        # Apply refuses: the checkout moved since stage.
        code, out = run("apply", "--root", self.root, "--stage-dir", self.stage_dir)
        self.assertEqual((code, out["status"]), (1, "blocked"))
        code, out = run("discard", "--stage-dir", self.stage_dir)
        self.assertEqual((code, out["status"]), (0, "discarded"))
        self.assertFalse(self.stage_dir.exists())
        self.assertEqual((self.root / "code/main.py").read_text(), user_edit)
        self.assertEqual((self.root / "notes.md").read_text(), "user notes, edited\n")

    def test_stage_dir_is_never_overwritten(self):
        self.stage()
        with self.assertRaises(Exception):
            self.stage()

    def test_discard_refuses_a_folder_it_did_not_make(self):
        code, out = run("discard", "--stage-dir", self.root)
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertTrue((self.root / "code/main.py").exists())

    def test_mx_request_is_refused_by_the_local_runner(self):
        request = json.loads(self.files["request"].read_text())
        request.update(governance="mx", plan_hash="ae66cf89")
        self.files["request"] = self.write("request-mx.json", request)
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        code, out = run(
            "verify", "--stage-dir", self.stage_dir, "--run", self.files["run"]
        )
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn("demo cannot authorize MX execution", out["reason"])


if __name__ == "__main__":
    unittest.main()
