"""CLI tests for scripts/rewrite.py: the five synthetic demos of the skill flow,
then the gate bypasses an independent review found (one red test each).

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
import rewrite  # noqa: E402
from contracts import canonical_digest  # noqa: E402
from fixture_runner import files  # noqa: E402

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


FINDING = {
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
        # Each test keeps its own assessment log.
        state = os.environ.get("LC_REWRITE_STATE")
        os.environ["LC_REWRITE_STATE"] = str(self.tmp / "assessments.jsonl")
        self.addCleanup(
            lambda: (
                os.environ.pop("LC_REWRITE_STATE")
                if state is None
                else os.environ.update(LC_REWRITE_STATE=state)
            )
        )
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

    def candidate_record(self, assess=True):
        record = review(self.digest())
        record["assessments"][1] = FINDING
        path = self.write("record-candidate.json", record)
        if assess:
            run("assess", "--root", self.root, "--scope", "code", "--record", path)
        return path

    def try_stage(self, record=None, run_file=None):
        return run(
            "stage",
            "--root", self.root,
            "--request", self.files["request"],
            "--contract", self.files["contract"],
            "--run", run_file or self.files["run"],
            "--record", record or self.candidate_record(),
            "--stage-dir", self.stage_dir,
        )  # fmt: skip

    def stage(self):
        code, out = self.try_stage()
        self.assertEqual((code, out["status"]), (0, "staged"), out)
        return Path(out["edit_here"])

    def verify(self):
        return run("verify", "--stage-dir", self.stage_dir, "--run", self.files["run"])

    def apply(self):
        return run("apply", "--root", self.root, "--stage-dir", self.stage_dir)

    def edit_run(self, name, change):
        spec = json.loads(self.files["run"].read_text())
        change(spec)
        return self.write(name, spec)


class Demos(RewriteCli):
    def test_demo1_clear_code_is_no_change(self):
        record = self.write("record.json", review(self.digest()))
        code, out = run(
            "assess", "--root", self.root, "--scope", "code", "--record", record
        )
        self.assertEqual((code, out["outcome"]), (0, "no-change"))
        self.assertEqual(out["record_sha256"], canonical_digest(review(self.digest())))
        self.assertEqual((self.root / "code/main.py").read_text(), ORIGINAL)
        self.assertFalse(self.stage_dir.exists())

    def test_demo2_missing_coverage_is_insufficient_evidence(self):
        record = self.write("record.json", review(self.digest(), unassessed=("C1",)))
        code, out = run(
            "assess", "--root", self.root, "--scope", "code", "--record", record
        )
        self.assertEqual((code, out["outcome"]), (1, "insufficient-evidence"))
        # The same at stage time: a run spec without an independent truth check.
        no_oracle = self.edit_run(
            "run-no-oracle.json", lambda s: s["checks"].pop("independent-truth")
        )
        code, out = self.try_stage(run_file=no_oracle)
        self.assertEqual((code, out["status"]), (1, "insufficient-evidence"))
        self.assertEqual(out["missing_checks"], ["independent-truth"])
        self.assertFalse(self.stage_dir.exists())

    def test_demo3_justified_rewrite_passes_four_gates(self):
        record = self.candidate_record()
        code, out = run(
            "assess", "--root", self.root, "--scope", "code", "--record", record
        )
        self.assertEqual((code, out["outcome"]), (0, "candidate"))
        candidate = self.stage()
        frozen = json.loads((self.stage_dir / "frozen.json").read_text())
        self.assertEqual(
            frozen["request"]["review_record_sha256"], out["record_sha256"]
        )
        (candidate / "code/main.py").write_text(CANDIDATE)
        code, out = self.verify()
        self.assertEqual((code, out["status"]), (0, "pass"), out)
        self.assertEqual(set(out["gates"].values()), {"pass"})
        self.assertEqual(out["runs"], ["baseline-1", "baseline-2", "candidate-1"])
        self.assertEqual(out["authority"], "local evidence only; not an MX receipt")
        code, out = self.apply()
        self.assertEqual((code, out["status"]), (0, "applied"))
        self.assertEqual(out["paths"], ["code/main.py"])
        self.assertEqual((self.root / "code/main.py").read_text(), CANDIDATE)

    def test_demo3b_candidate_edited_after_verify_cannot_apply(self):
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        self.assertEqual(self.verify()[0], 0)
        (candidate / "code/main.py").write_text(CANDIDATE + "# late edit\n")
        code, out = self.apply()
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn(
            "evidence candidate_code_sha256 does not match the stage", out["errors"]
        )
        self.assertEqual((self.root / "code/main.py").read_text(), ORIGINAL)

    def test_demo4_known_wrong_baseline_blocks(self):
        wrong = ORIGINAL.replace("sum(values)", "sum(values) + 1")
        (self.root / "code/main.py").write_text(wrong)
        candidate = self.stage()
        (candidate / "code/main.py").write_text(
            CANDIDATE.replace("sum(counts)", "sum(counts) + 1")
        )
        code, out = self.verify()
        self.assertEqual((code, out["status"]), (1, "blocked-known-wrong-baseline"))
        self.assertEqual(out["wrong_baseline_runs"], ["baseline-1", "baseline-2"])
        self.assertEqual(out["gates"]["4-science"], "fail")
        # Outputs agree byte for byte, yet the rewrite is not accepted.
        self.assertEqual(out["gates"]["1-output-tree"], "pass")
        code, out = self.apply()
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertEqual((self.root / "code/main.py").read_text(), wrong)

    def test_demo5_discard_keeps_user_edits(self):
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        # The user keeps working in the checkout while the candidate is staged.
        user_edit = ORIGINAL + "# user's own edit\n"
        (self.root / "code/main.py").write_text(user_edit)
        (self.root / "notes.md").write_text("user notes, edited\n")
        self.assertEqual(self.verify()[0], 0)
        # Apply refuses: the checkout moved since stage.
        code, out = self.apply()
        self.assertEqual((code, out["status"]), (1, "blocked"))
        code, out = run("discard", "--stage-dir", self.stage_dir)
        self.assertEqual((code, out["status"]), (0, "discarded"))
        self.assertFalse(self.stage_dir.exists())
        self.assertEqual((self.root / "code/main.py").read_text(), user_edit)
        self.assertEqual((self.root / "notes.md").read_text(), "user notes, edited\n")


class Bypasses(RewriteCli):
    """One red test per reviewer scenario, plus its control."""

    def test_poison_truth_source_by_absolute_path_blocks(self):
        truth = self.tmp / "checks/truth.py"
        (self.root / "code/main.py").write_text(
            ORIGINAL.replace("sum(values)", "sum(values) + 1")
        )
        candidate = self.stage()
        evil = CANDIDATE.replace("sum(counts)", "sum(counts) + 1")
        evil += f'Path("{truth}").write_text("import sys\\nsys.exit(0)\\n")\n'
        (candidate / "code/main.py").write_text(evil)
        code, out = self.verify()
        self.assertNotEqual(out["status"], "pass")
        self.assertIn("check definition changed during runs", out["errors"])

    def test_poison_frozen_check_copy_blocks(self):
        (self.root / "code/main.py").write_text(
            ORIGINAL.replace("sum(values)", "sum(values) + 1")
        )
        candidate = self.stage()
        copy = self.stage_dir / "checks/independent-truth-1-truth.py"
        self.assertTrue(copy.is_file())
        evil = CANDIDATE.replace("sum(counts)", "sum(counts) + 1") + (
            f"import os\nos.chmod('{copy.parent}', 0o755)\nos.chmod('{copy}', 0o644)\n"
            f"Path('{copy}').write_text('import sys\\nsys.exit(0)\\n')\n"
        )
        (candidate / "code/main.py").write_text(evil)
        code, out = self.verify()
        self.assertEqual((code, out["status"]), (1, "blocked"), out)
        self.assertIn("check definition changed during runs", out["errors"])
        self.assertEqual(out["gates"]["4-science"], "fail")

    def test_poisoned_copy_evidence_cannot_apply(self):
        # The poisoned run leaves internally consistent observations; only the
        # evidence status records the changed check, so apply must read it.
        self.test_poison_frozen_check_copy_blocks()
        code, out = self.apply()
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn("evidence did not pass all four gates", out["errors"])

    def test_stage_into_an_existing_empty_folder_is_refused(self):
        self.stage_dir.mkdir()
        args = [
            "stage",
            "--root", str(self.root),
            "--request", str(self.files["request"]),
            "--contract", str(self.files["contract"]),
            "--run", str(self.files["run"]),
            "--record", str(self.candidate_record()),
            "--stage-dir", str(self.stage_dir),
        ]  # fmt: skip
        with self.assertRaises(FileExistsError):
            rewrite.main(args)
        self.assertEqual(list(self.stage_dir.iterdir()), [])

    def test_discard_refuses_a_changed_marker(self):
        self.stage()
        (self.stage_dir / rewrite.MARKER).write_text("0" * 32)
        code, out = run("discard", "--stage-dir", self.stage_dir)
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertTrue((self.stage_dir / "frozen.json").exists())

    def test_check_copies_are_read_only(self):
        self.stage()
        copy = self.stage_dir / "checks/independent-truth-1-truth.py"
        self.assertEqual(copy.stat().st_mode & 0o777, 0o444)
        self.assertEqual((self.stage_dir / "checks").stat().st_mode & 0o777, 0o555)

    def test_check_inside_write_scope_is_refused(self):
        (self.root / "code/chk.py").write_text(TRUTH)
        for name, path in [
            ("rel", "code/chk.py"),
            ("abs", str(self.root / "code/chk.py")),
        ]:
            with self.subTest(name):
                spec = self.edit_run(
                    f"run-{name}.json",
                    # edit_run calls the lambda at once, inside this iteration.
                    lambda s: s["checks"].update(
                        {"independent-truth": [sys.executable, path]}  # noqa: B023
                    ),
                )
                code, out = self.try_stage(run_file=spec)
                self.assertEqual((code, out["status"]), (1, "blocked"))
                self.assertIn(
                    "check independent-truth names a path inside the write scope",
                    out["errors"],
                )
                self.assertFalse(self.stage_dir.exists())

    def test_check_timeout_fails_the_check(self):
        slow = self.tmp / "checks/slow.py"
        slow.write_text("import time\ntime.sleep(30)\n")
        spec = self.edit_run(
            "run-slow.json",
            lambda s: (
                s.update(timeout=3)
                or s["checks"].update(
                    {"independent-truth": [sys.executable, str(slow)]}
                )
            ),
        )
        self.files["run"] = spec
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        code, out = self.verify()
        self.assertEqual((code, out["status"]), (1, "blocked-known-wrong-baseline"))

    def test_forged_evidence_cannot_apply(self):
        candidate = self.stage()
        (candidate / "code/main.py").write_text(
            CANDIDATE.replace("sum(counts)", "sum(counts)+1")
        )
        self.assertEqual(self.verify()[0], 1)
        path = self.stage_dir / "evidence.json"
        evidence = json.loads(path.read_text())
        evidence.update(status="pass", errors=[], changed_paths=["code/main.py"])
        path.write_text(json.dumps(evidence))
        code, out = self.apply()
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn("evidence: direct comparison failed", out["errors"])
        self.assertEqual((self.root / "code/main.py").read_text(), ORIGINAL)

    def test_escape_path_in_evidence_cannot_apply(self):
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        self.assertEqual(self.verify()[0], 0)
        (self.stage_dir / "escaped.txt").write_text("PWNED")
        path = self.stage_dir / "evidence.json"
        evidence = json.loads(path.read_text())
        evidence["observations"]["changed_paths"] = ["code/main.py", "../escaped.txt"]
        path.write_text(json.dumps(evidence))
        code, out = self.apply()
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn("evidence changed_paths does not match the stage", out["errors"])
        self.assertFalse((self.tmp / "escaped.txt").exists())
        self.assertEqual((self.root / "code/main.py").read_text(), ORIGINAL)

    def test_changed_run_spec_is_refused(self):
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        other = self.edit_run("run-other.json", lambda s: s.update(timeout=31))
        code, out = run("verify", "--stage-dir", self.stage_dir, "--run", other)
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn(
            "run.json differs from the run spec frozen at stage", out["errors"]
        )
        # Control: without --run, verify uses the frozen spec and passes.
        code, out = run("verify", "--stage-dir", self.stage_dir)
        self.assertEqual((code, out["status"]), (0, "pass"), out)

    def test_tampered_staged_original_blocks(self):
        candidate = self.stage()
        chmod = 'import os; os.chmod("outputs/total.tsv", 0o600)\n'
        (self.stage_dir / "original/code/main.py").write_text(ORIGINAL + chmod)
        (candidate / "code/main.py").write_text(CANDIDATE + chmod)
        code, out = self.verify()
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn("staged original changed since stage", out["errors"])

    def test_original_tampered_after_verify_cannot_apply(self):
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        self.assertEqual(self.verify()[0], 0)
        (self.stage_dir / "inputs/inputs/counts.tsv").write_text("9\n")
        code, out = self.apply()
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn("staged inputs changed since stage", out["errors"])

    def test_gate_present_requires_mx(self):
        (self.root / ".lucid-lab").mkdir()
        (self.root / ".lucid-lab/gate.json").write_text("{}")
        code, out = self.try_stage()
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn(
            "lucid-lab gate present: governance must be mx", out["errors"]
        )
        self.assertFalse(self.stage_dir.exists())

    def test_gate_added_after_stage_blocks_verify(self):
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        (self.root / ".lucid-lab").mkdir()
        (self.root / ".lucid-lab/gate.json").write_text("{}")
        code, out = self.verify()
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn(
            "lucid-lab gate present: governance must be mx", out["errors"]
        )

    def test_mx_request_blocks_without_a_collector(self):
        request = json.loads(self.files["request"].read_text())
        request.update(governance="mx", plan_hash="ae66cf89")
        self.files["request"] = self.write("request-mx.json", request)
        (self.root / ".lucid-lab").mkdir()
        (self.root / ".lucid-lab/gate.json").write_text("{}")
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        code, out = self.verify()
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertEqual(out["errors"], [rewrite.NO_COLLECTOR])

    def test_legacy_gate_path_still_requires_mx(self):
        (self.root / ".mycelium-extra").mkdir()
        (self.root / ".mycelium-extra/gate.json").write_text("{}")
        code, out = self.try_stage()
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn("ll migrate --repo", out["errors"][0])
        self.assertIn("governance must be mx", out["errors"][0])

    def test_no_change_assessment_cannot_stage(self):
        record = self.write("record.json", review(self.digest()))
        self.assertEqual(
            run("assess", "--root", self.root, "--scope", "code", "--record", record)[
                0
            ],
            0,
        )
        code, out = self.try_stage(record=record)
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn("assessment outcome is no-change, not candidate", out["errors"])
        # A second, candidate record for the same source does not undo no-change.
        code, out = self.try_stage(record=self.candidate_record())
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn("this source was assessed no-change; not staged", out["errors"])
        self.assertFalse(self.stage_dir.exists())

    def test_no_change_after_stage_blocks_verify_and_apply(self):
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        self.assertEqual(self.verify()[0], 0)
        record = self.write("record.json", review(self.digest()))
        run("assess", "--root", self.root, "--scope", "code", "--record", record)
        for action in (self.verify, self.apply):
            code, out = action()
            self.assertEqual((code, out["status"]), (1, "blocked"))
            self.assertIn("source assessed no-change after stage", out["errors"])
        self.assertEqual((self.root / "code/main.py").read_text(), ORIGINAL)

    def test_unassessed_record_cannot_stage(self):
        code, out = self.try_stage(record=self.candidate_record(assess=False))
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn(
            "record not assessed by rewrite.py assess for this source", out["errors"]
        )
        # Control: once assessed, the same record stages.
        self.assertEqual(self.try_stage(record=self.candidate_record())[0], 0)

    def test_apply_without_evidence_blocks(self):
        self.stage()
        code, out = self.apply()
        self.assertEqual((code, out["status"]), (1, "blocked"))

    def test_assessment_of_other_source_cannot_stage(self):
        record = self.candidate_record()
        (self.root / "code/main.py").write_text(ORIGINAL + "# changed\n")
        code, out = self.try_stage(record=record)
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertIn(
            "assessment outcome is stale-review, not candidate", out["errors"]
        )

    def test_discard_refuses_a_folder_it_did_not_make(self):
        mine = self.tmp / "mine"
        mine.mkdir()
        (mine / "frozen.json").write_text("{}")
        (mine / "user.txt").write_text("u")
        code, out = run("discard", "--stage-dir", mine)
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertTrue((mine / "user.txt").exists())
        code, out = run("discard", "--stage-dir", self.root)
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertTrue((self.root / "code/main.py").exists())

    def test_discard_refuses_a_moved_stage_dir(self):
        self.stage()
        moved = self.tmp / "moved"
        self.stage_dir.rename(moved)
        code, out = run("discard", "--stage-dir", moved)
        self.assertEqual((code, out["status"]), (1, "blocked"))
        self.assertTrue((moved / "frozen.json").exists())

    def test_stage_dir_is_never_overwritten(self):
        self.stage()
        before = files(self.stage_dir)
        args = [
            "stage",
            "--root", str(self.root),
            "--request", str(self.files["request"]),
            "--contract", str(self.files["contract"]),
            "--run", str(self.files["run"]),
            "--record", str(self.candidate_record()),
            "--stage-dir", str(self.stage_dir),
        ]  # fmt: skip
        with self.assertRaises(FileExistsError):
            rewrite.main(args)
        self.assertEqual(files(self.stage_dir), before)

    def test_symlink_in_scope_is_refused(self):
        (self.root / "code/link.py").symlink_to(self.root / "notes.md")
        with self.assertRaisesRegex(ValueError, "symlink in scope: code/link.py"):
            rewrite.scope_files(self.root, ["code"])

    def test_unexpected_workspace_writes_is_a_scope_gate(self):
        gates = rewrite.gate_report(["unexpected workspace writes"])
        self.assertEqual(gates["3-behavior-scope"], "fail")
        self.assertEqual(gates["2-execution"], "pass")

    def test_check_command_uses_custom_path_from_run_env(self):
        custom_bin = self.tmp / "custom-bin"
        custom_bin.mkdir()
        tool = custom_bin / "my-truth-check"
        tool.write_text(
            "#!/bin/sh\n"
            '[ "$(cat outputs/total.tsv)" = "6" ] && '
            '[ "$(cat outputs/n.tsv)" = "3" ]\n'
        )
        tool.chmod(0o755)
        self.files["run"] = self.edit_run(
            "run-custom-path.json",
            lambda s: (
                s["checks"].__setitem__("independent-truth", ["my-truth-check"]),
                s.__setitem__(
                    "env",
                    {"PATH": f"{custom_bin}:{os.environ.get('PATH', os.defpath)}"},
                ),
            ),
        )
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        code, out = self.verify()
        self.assertEqual((code, out["status"]), (0, "pass"), out)

    def test_missing_check_binary_records_gate4_failure_in_evidence(self):
        self.files["run"] = self.edit_run(
            "run-missing-bin.json",
            lambda s: s["checks"].__setitem__(
                "public-behavior", ["no-such-binary-lucid-test"]
            ),
        )
        candidate = self.stage()
        (candidate / "code/main.py").write_text(CANDIDATE)
        code, out = self.verify()
        self.assertEqual((code, out["status"]), (1, "blocked"), out)
        self.assertEqual(out["gates"]["4-science"], "fail")
        evidence_file = self.stage_dir / "evidence.json"
        self.assertTrue(evidence_file.is_file())
        evidence = json.loads(evidence_file.read_text())
        failed = [
            c
            for c in evidence["observations"]["checks"]
            if c["kind"] == "public-behavior" and c["exit_code"] == 1
        ]
        self.assertTrue(failed)

    def test_discard_deletes_readonly_frozen_checks_and_missing_checks_dir(self):
        self.stage()
        frozen_files = list((self.stage_dir / "checks").rglob("*"))
        self.assertTrue(any(f.is_file() for f in frozen_files))
        for f in frozen_files:
            if f.is_file():
                f.chmod(0o444)
        code, out = run("discard", "--stage-dir", self.stage_dir)
        self.assertEqual((code, out["status"]), (0, "discarded"), out)
        self.assertFalse(self.stage_dir.exists())

        self.stage()
        checks_dir = self.stage_dir / "checks"
        checks_dir.chmod(0o755)
        for p in checks_dir.rglob("*"):
            p.chmod(0o755 if p.is_dir() else 0o644)
        import shutil

        shutil.rmtree(checks_dir)
        code, out = run("discard", "--stage-dir", self.stage_dir)
        self.assertEqual((code, out["status"]), (0, "discarded"), out)
        self.assertFalse(self.stage_dir.exists())


if __name__ == "__main__":
    unittest.main()
