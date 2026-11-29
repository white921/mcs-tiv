import importlib.util
from pathlib import Path
from unittest import mock
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "finalize_intersection_accept_lock_validation.py"
SPEC = importlib.util.spec_from_file_location("accept_lock_validation_finalizer", SCRIPT)
FINALIZER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FINALIZER)


def make_rows(candidate_eval3_speed=10.5):
    rows = []
    speeds = {
        "candidate-accept-0p7": {"eval3-500": candidate_eval3_speed, "eval5-300": 10.5},
        "baseline-accept-1p0": {"eval3-500": 10.0, "eval5-300": 10.0},
        "yamashita": {"eval3-500": 9.5, "eval5-300": 9.5},
    }
    stops = {
        "candidate-accept-0p7": 8.0,
        "baseline-accept-1p0": 10.0,
        "yamashita": 12.0,
    }
    for condition in FINALIZER.SCHEDULER.CONDITION_ORDER:
        for method in FINALIZER.SCHEDULER.METHOD_ORDER:
            for seed in FINALIZER.SCHEDULER.SEEDS:
                speed = speeds[method][condition]
                rows.append({
                    "condition": condition,
                    "method": method,
                    "seed": seed,
                    "all_speed_mps": speed,
                    "car_speed_mps": speed,
                    "bus_speed_mps": speed,
                    "stop_time_s": stops[method],
                    "hard_brake_time_s": 1.0,
                    "physical_collision_episodes": 0,
                    "fixed_input_sha256": f"{condition}-{seed}",
                })
    return rows


class IntersectionAcceptLockValidationFinalizerTests(unittest.TestCase):
    def test_summary_adopts_candidate_when_both_topologies_pass(self):
        with mock.patch.object(
            FINALIZER.BASE,
            "bootstrap_interval",
            return_value=[0.1, 0.9],
        ):
            summary = FINALIZER.build_summary(make_rows(), "a" * 40)
        decision = summary["preregistered_decision"]
        self.assertEqual(summary["run_count"], 60)
        self.assertTrue(decision["adopt_accept_lock_0p7_as_common_intersection_timing"])
        self.assertTrue(decision["mean_speed_higher_than_yamashita_in_both_topologies"])
        self.assertTrue(decision["strong_speed_evidence_vs_yamashita_in_both_topologies"])

    def test_summary_rejects_candidate_when_one_topology_is_slower(self):
        with mock.patch.object(
            FINALIZER.BASE,
            "bootstrap_interval",
            return_value=[-0.9, 0.9],
        ):
            summary = FINALIZER.build_summary(
                make_rows(candidate_eval3_speed=9.9), "a" * 40
            )
        decision = summary["preregistered_decision"]
        self.assertFalse(
            decision["adopt_accept_lock_0p7_as_common_intersection_timing"]
        )

    def test_paired_contrast_rejects_mismatched_fixed_input(self):
        rows = make_rows()
        rows[0]["fixed_input_sha256"] = "mismatch"
        with self.assertRaisesRegex(RuntimeError, "fixed input mismatch"):
            FINALIZER.paired_contrast(
                "eval3-500",
                rows,
                "candidate-accept-0p7",
                "baseline-accept-1p0",
            )


if __name__ == "__main__":
    unittest.main()
