import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from dart.experiment import main, validate_plan
from dart.planning import make_plan


class ExperimentTests(unittest.TestCase):
    def test_reject_unpaired_trace_and_policy_omission(self):
        plan = make_plan(10, 100, 1)
        self.assertEqual(len(validate_plan(plan)), 540)
        modified = copy.deepcopy(plan)
        modified["runs"][0]["arrivals_seconds"] = [.01]
        with self.assertRaises(ValueError):
            validate_plan(modified)
        plan["runs"].pop()
        with self.assertRaises(ValueError):
            validate_plan(plan)

    def test_nonfinite_deadline_and_invalid_faults(self):
        plan = make_plan(10, 100, 1)
        plan["runs"][0]["deadline_ms"] = float("nan")
        with self.assertRaises(ValueError):
            validate_plan(plan)
        plan["runs"][0]["deadline_ms"] = 100
        plan["runs"][0]["outage_intervals_seconds"] = [[.1, 2]]
        with self.assertRaises(ValueError):
            validate_plan(plan)

    def test_process_timeout_stops_and_resume_checks_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan, profile, output = root / "plan.json", root / "profile.json", root / "run"
            plan.write_text(json.dumps(make_plan(10, 100, 1)))
            profile.write_text(json.dumps({"cost_contract": "host_return_v1", "identity": {}}))
            argv = ["experiment", "--plan", str(plan), "--profile", str(profile),
                    "--output-dir", str(output), "--max-blocks", "1",
                    "--capacity-fallback", "local", "--arrival-reserve-prefixes", "2"]
            with patch("sys.argv", argv), patch("dart.experiment.wait_idle", return_value="test"), \
                    patch("dart.experiment.subprocess.run", side_effect=subprocess.TimeoutExpired("child", .01)) as child:
                with self.assertRaises(SystemExit):
                    main()
            command = child.call_args.args[0]
            self.assertEqual(command[command.index("--capacity-fallback") + 1], "local")
            self.assertEqual(command[command.index("--arrival-reserve-prefixes") + 1], "2.0")
            index = json.loads((output / "index.json").read_text())
            self.assertEqual(len(index["runs"]), 1)
            self.assertEqual(index["runs"]["0"]["status"], "invalid_process_timeout")
            summary = json.loads((output / "summary.json").read_text())
            self.assertEqual(summary["runs"][1]["status"], "not_run")
            profile.write_text(json.dumps({"cost_contract": "host_return_v1", "identity": {"changed": True}}))
            with patch("sys.argv", argv + ["--resume"]):
                with self.assertRaisesRegex(ValueError, "Resume requires"):
                    main()
