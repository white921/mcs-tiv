import argparse
import datetime
import importlib.util
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "run_thesis_batch", ROOT / "scripts" / "run_thesis_batch.py")
RUNNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)
QUEUE_SPEC = importlib.util.spec_from_file_location(
    "run_lambda_shared_queue",
    ROOT / "scripts" / "run_lambda_shared_queue.py")
QUEUE = importlib.util.module_from_spec(QUEUE_SPEC)
QUEUE_SPEC.loader.exec_module(QUEUE)


class ResultLayoutTests(unittest.TestCase):
    def args(self, **updates):
        values = {
            "run_name": None,
            "deceleration_active": True,
            "deceleration_convex_lambda": RUNNER.DEFAULT_CONVEX_LAMBDA,
            "deceleration_follower_normalization": "maximum-followers",
            "deceleration_follower_model": "legacy-gap",
            "prediction_event_trace": False,
            "agreement_lease_seconds": 0.0,
            "agreement_commit_revalidation": False,
            "merge_negotiation_lead_seconds": 0.0,
            "two_stage_merge_negotiation": False,
            "cases": ["eval3"],
            "seeds": [1, 2, 3, 4, 5],
            "seeds_per_case": None,
            "duration": 600,
        }
        values.update(updates)
        return argparse.Namespace(**values)

    def test_default_directory_is_one_named_child_of_results_runs(self):
        now = datetime.datetime(
            2026, 10, 26, 15, 30, 0,
            tzinfo=datetime.timezone(datetime.timedelta(hours=9)))

        path = RUNNER.default_run_directory(self.args(), now=now)

        self.assertEqual(path.parent, ROOT / "results" / "runs")
        self.assertEqual(
            path.name,
            "20261026T153000+0900__proposal__eval3__600s__seeds-1-2-3-4-5")

    def test_run_name_is_sanitized_but_remains_readable(self):
        path = RUNNER.default_run_directory(
            self.args(run_name=" Eval.3 提案 / seed 1〜5 "))

        self.assertEqual(path.parent, ROOT / "results" / "runs")
        self.assertEqual(path.name, "Eval.3-提案-seed-1-5")

    def test_write_json_has_stable_trailing_newline(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            RUNNER.write_json(path, {"status": "completed"})
            self.assertEqual(
                path.read_text(encoding="utf-8"),
                '{\n  "status": "completed"\n}\n')

    def test_experiment_environment_does_not_inherit_mcs_switches_or_paths(self):
        stale = {
            "PATH": "/usr/bin",
            "MCS_PRIORITY_HOLD_MODE": "conditional",
            "MCS_DECELERATION_MODE": "active",
            "MCS_DECELERATION_CONVEX_LAMBDA": "0.25",
            "MCS_DECELERATION_FOLLOWER_NORMALIZATION": "mean-followers",
            "MCS_DECELERATION_FOLLOWER_MODEL": "idm",
            "MCS_DECELERATION_TIME_HALF_LIFE_S": "99",
            "MCS_DECELERATION_LOSS_LAMBDA": "99",
            "MCS_REJECTION_WAIT_CAP_S": "99",
            "MCS_AGREEMENT_LEASE_S": "99",
            "MCS_AGREEMENT_COMMIT_REVALIDATION": "1",
            "MCS_MERGE_NEGOTIATION_LEAD_S": "99",
            "MCS_TWO_STAGE_MERGE_NEGOTIATION": "1",
            "MCS_DECELERATION_LOSS_MODE": "terminal-held",
            "MCS_FCD_OUTPUT": "/tmp/old-fcd.xml",
            "MCS_CHECKPOINT_DIR": "/tmp/old-checkpoint",
        }

        cleaned = RUNNER.clean_experiment_environment(stale)

        self.assertEqual(cleaned, {"PATH": "/usr/bin"})

    def test_lane_aware_run_explicitly_records_priority_hold_as_off(self):
        self.assertEqual(
            RUNNER.PRIORITY_HOLD_MANIFEST,
            {"mode": "off", "enabled": False})

    def test_manifest_records_default_normalized_convex_formula(self):
        manifest = RUNNER.deceleration_prediction_manifest(self.args())

        self.assertAlmostEqual(manifest["convex_lambda"], 80 / 81)
        self.assertTrue(manifest["legacy_threshold_equivalent"])
        self.assertEqual(manifest["legacy_raw_threshold_formula"], "A+2B")
        self.assertAlmostEqual(manifest["time_weight"], 1 / 81)
        self.assertAlmostEqual(manifest["follower_weight"], 80 / 81)
        self.assertIn("accept iff M<=0", manifest["decision_formula"])
        self.assertEqual(manifest["maximum_followers"], 40)
        self.assertEqual(
            manifest["follower_normalization"], "maximum-followers")
        self.assertEqual(manifest["follower_model"], "legacy-gap")
        self.assertEqual(manifest["z_follow"], "sum(I_i)/N_max")
        self.assertEqual(
            manifest["maximum_followers_basis"]["same_direction_lanes"], 2)
        self.assertEqual(manifest["score_bounds"], [-1.0, 1.0])
        self.assertEqual(
            manifest["follower_scope"],
            "detected followers excluding request and receiver vehicles")
        self.assertEqual(
            manifest["excluded_follower_roles"],
            ["request_vehicle", "receiver_vehicle"])
        self.assertIn("full-run histogram", manifest["follower_count_audit"])

    def test_manifest_records_alternative_follower_normalization(self):
        manifest = RUNNER.deceleration_prediction_manifest(self.args(
            deceleration_convex_lambda=0.42,
            deceleration_follower_normalization="sqrt-followers"))

        self.assertEqual(manifest["follower_normalization"], "sqrt-followers")
        self.assertIn("sqrt(n*N_max)", manifest["z_follow"])
        self.assertFalse(manifest["legacy_threshold_equivalent"])

    def test_manifest_records_idm_follower_model(self):
        manifest = RUNNER.deceleration_prediction_manifest(self.args(
            deceleration_follower_model="idm"))

        self.assertEqual(manifest["follower_model"], "idm")
        self.assertIn("vehicle-specific", manifest["follower_parameters"])

    def test_compact_batch_can_disable_prediction_event_trace(self):
        args = self.args(prediction_event_trace=False)

        self.assertFalse(args.prediction_event_trace)

    def test_shared_queue_forwards_ablation_switches(self):
        queue_args = SimpleNamespace(
            sumo_home=Path("/sumo"), python=Path("/python"), duration=600,
            fixed_input_override="fixed_inputs/seed-{seed}.jsonl",
            eval7_flows=[1000, 1000])
        runner = SimpleNamespace(
            git_metadata=lambda: {"commit": "abc", "dirty": False})

        args = QUEUE.base_args(
            queue_args, runner, Path("/output"), 0.4, "sqrt-followers",
            follower_model="idm", agreement_commit_revalidation=True)

        self.assertEqual(args.deceleration_follower_model, "idm")
        self.assertTrue(args.agreement_commit_revalidation)

    def test_shared_queue_sums_multiple_external_batches(self):
        with tempfile.TemporaryDirectory() as directory:
            roots = [Path(directory) / "first", Path(directory) / "second"]
            for root in roots:
                (root / "eval7" / "seed-1").mkdir(parents=True)
                QUEUE.write_json(
                    root / "experiment-manifest.json", {"status": "running"})
                QUEUE.write_json(
                    root / "eval7" / "seed-1" / "manifest.json",
                    {"exit_code": None})

            status, active = QUEUE.external_state(roots)

        self.assertEqual(status, "running")
        self.assertEqual(active, 2)


if __name__ == "__main__":
    unittest.main()
