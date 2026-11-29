#!/usr/bin/env python3
"""Audit and summarize the Accept-lock 0.7 s independent validation."""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
from pathlib import Path
import statistics
import sys


ROOT = Path(__file__).resolve().parents[1]
SCHEDULER_PATH = ROOT / "scripts" / "run_universal_lambda095_holdout.py"
BASE_FINALIZER_PATH = ROOT / "scripts" / "finalize_eval35_lambda0525_comparison.py"
PROFILE = "intersection-accept-lock-validation"
SUMMARY_NAME = "intersection-accept-lock-validation-summary.json"


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load module: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCHEDULER = load_module("accept_lock_validation_scheduler", SCHEDULER_PATH)
SCHEDULER.configure_profile(PROFILE)
BASE = load_module("accept_lock_validation_base_finalizer", BASE_FINALIZER_PATH)
BASE.LAMBDA = SCHEDULER.LAMBDA
BASE.SEEDS = SCHEDULER.SEEDS


def expected_accept_lock(method: str) -> float | None:
    if method == "candidate-accept-0p7":
        return 0.7
    if method == "baseline-accept-1p0":
        return 1.0
    return None


def context_from_output(root: Path, condition: str, method: str, date_tag: str):
    output = root / "results" / "runs" / SCHEDULER.output_name(
        condition, method, date_tag
    )
    experiment = json.loads((output / "experiment-manifest.json").read_text())
    if experiment.get("status") != "completed":
        raise RuntimeError(f"{output}: experiment is not completed")
    if experiment.get("completed_simulations") != len(SCHEDULER.SEEDS):
        raise RuntimeError(f"{output}: completed count mismatch")
    spec = SCHEDULER.CONDITION_SPECS[condition]
    proposal = method != "yamashita"
    expected_lambda = SCHEDULER.LAMBDA if proposal else None
    expected_accept = expected_accept_lock(method)
    checks = {
        "profile": experiment.get("profile") == PROFILE,
        "condition": experiment.get("condition") == condition,
        "case": experiment.get("case") == spec["case"],
        "flows": experiment.get("flows_vph") == list(spec["flows"]),
        "method_variant": experiment.get("method_variant") == method,
        "lambda": experiment.get("deceleration_convex_lambda") == expected_lambda,
        "generic_lock": experiment.get("deceleration_decision_lock_s") == (
            1.0 if proposal else None
        ),
        "accept_lock": (
            experiment.get("deceleration_decision_lock_accept_s")
            == expected_accept
        ),
        "reject_lock": experiment.get("deceleration_decision_lock_reject_s") == (
            1.0 if proposal else None
        ),
        "heading_fallback": (
            experiment.get("lane_metadata_heading_fallback") == proposal
        ),
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise RuntimeError(f"{output}: experiment manifest mismatch: {failed}")
    return {
        "tag": f"{condition}-{method}",
        "root": root,
        "output": output,
        "variant": method,
        "spec": {
            "eval": spec["case"],
            "condition": condition,
            "case": spec["case"],
            "flows": tuple(spec["flows"]),
            "method": "proposal" if proposal else "yamashita",
        },
    }


def analyze_run(context, seed: int, source_commit: str):
    row = BASE.analyze_run(context, seed, source_commit)
    method = context["variant"]
    run = context["output"] / context["spec"]["case"] / f"seed-{seed}"
    manifest = json.loads((run / "manifest.json").read_text())
    prediction = manifest.get("deceleration_prediction")
    proposal = method != "yamashita"
    lock_checks = {}
    if proposal:
        fallback = (prediction or {}).get("lane_metadata_heading_fallback") or {}
        lock_checks = {
            "generic_lock": math.isclose(
                float((prediction or {}).get("decision_lock_s", -1)), 1.0
            ),
            "accept_lock": math.isclose(
                float((prediction or {}).get("decision_lock_accept_s", -1)),
                float(expected_accept_lock(method)),
            ),
            "reject_lock": math.isclose(
                float((prediction or {}).get("decision_lock_reject_s", -1)), 1.0
            ),
            "heading_fallback": fallback.get("enabled") is True,
        }
    else:
        lock_checks = {"no_prediction_for_yamashita": prediction is None}
    row["checks"].update(lock_checks)
    row["errors"].extend(
        name for name, passed in lock_checks.items() if not passed
    )
    row["method"] = method
    row["accept_lock_s"] = expected_accept_lock(method)
    return row


def rows_by_method(condition: str, rows):
    expected = set(SCHEDULER.SEEDS)
    result = {}
    for method in SCHEDULER.METHOD_ORDER:
        selected = {
            row["seed"]: row
            for row in rows
            if row["condition"] == condition and row["method"] == method
        }
        if set(selected) != expected:
            raise RuntimeError(f"{condition}/{method}: incomplete paired seeds")
        result[method] = selected
    for seed in SCHEDULER.SEEDS:
        hashes = {
            result[method][seed]["fixed_input_sha256"]
            for method in SCHEDULER.METHOD_ORDER
        }
        if len(hashes) != 1:
            raise RuntimeError(f"{condition}/seed-{seed}: fixed input mismatch")
    return result


def paired_contrast(condition: str, rows, left: str, right: str):
    methods = rows_by_method(condition, rows)
    pairs = []
    for seed in SCHEDULER.SEEDS:
        lhs = methods[left][seed]
        rhs = methods[right][seed]
        speed_difference = lhs["all_speed_mps"] - rhs["all_speed_mps"]
        pairs.append({
            "seed": seed,
            "left_speed_mps": lhs["all_speed_mps"],
            "right_speed_mps": rhs["all_speed_mps"],
            "speed_difference_mps": speed_difference,
            "stop_time_difference_s": lhs["stop_time_s"] - rhs["stop_time_s"],
            "hard_brake_time_difference_s": (
                lhs["hard_brake_time_s"] - rhs["hard_brake_time_s"]
            ),
        })
    speed_differences = [pair["speed_difference_mps"] for pair in pairs]
    stop_differences = [pair["stop_time_difference_s"] for pair in pairs]
    left_rows = [methods[left][seed] for seed in SCHEDULER.SEEDS]
    right_rows = [methods[right][seed] for seed in SCHEDULER.SEEDS]
    left_speed = statistics.mean(row["all_speed_mps"] for row in left_rows)
    right_speed = statistics.mean(row["all_speed_mps"] for row in right_rows)
    return {
        "condition": condition,
        "left": left,
        "right": right,
        "left_summary": BASE.aggregate(left_rows),
        "right_summary": BASE.aggregate(right_rows),
        "paired": pairs,
        "speed_difference_mean_mps": statistics.mean(speed_differences),
        "speed_improvement_from_means_percent": (
            left_speed / right_speed - 1
        ) * 100,
        "left_faster_seed_count": sum(value > 0 for value in speed_differences),
        "stop_time_difference_mean_s": statistics.mean(stop_differences),
        "paired_speed_bootstrap_95_percent_mps": BASE.bootstrap_interval(
            speed_differences,
            seed=f"accept-lock-validation:{condition}:{left}:{right}",
        ),
    }


def build_summary(rows, source_commit: str):
    comparisons = []
    for condition in SCHEDULER.CONDITION_ORDER:
        comparisons.append({
            "condition": condition,
            "candidate_vs_baseline": paired_contrast(
                condition, rows, "candidate-accept-0p7", "baseline-accept-1p0"
            ),
            "candidate_vs_yamashita": paired_contrast(
                condition, rows, "candidate-accept-0p7", "yamashita"
            ),
            "baseline_vs_yamashita": paired_contrast(
                condition, rows, "baseline-accept-1p0", "yamashita"
            ),
        })
    safety_ok = sum(row["physical_collision_episodes"] for row in rows) == 0
    adoption_checks = {
        item["condition"]: {
            "speed_not_lower_than_baseline": (
                item["candidate_vs_baseline"]["speed_difference_mean_mps"] >= 0
            ),
            "stop_time_not_higher_than_baseline": (
                item["candidate_vs_baseline"]["stop_time_difference_mean_s"] <= 0
            ),
            "mean_speed_higher_than_yamashita": (
                item["candidate_vs_yamashita"]["speed_difference_mean_mps"] > 0
            ),
            "speed_ci_strictly_positive_vs_yamashita": (
                item["candidate_vs_yamashita"]
                ["paired_speed_bootstrap_95_percent_mps"][0] > 0
            ),
        }
        for item in comparisons
    }
    candidate_vs_baseline_relative = [
        item["candidate_vs_baseline"]["speed_improvement_from_means_percent"]
        for item in comparisons
    ]
    candidate_vs_yamashita_relative = [
        item["candidate_vs_yamashita"]["speed_improvement_from_means_percent"]
        for item in comparisons
    ]
    adopt_timing = safety_ok and all(
        value["speed_not_lower_than_baseline"]
        and value["stop_time_not_higher_than_baseline"]
        for value in adoption_checks.values()
    )
    return {
        "schema_version": 1,
        "experiment_id": "intersection-accept-lock-validation",
        "classification": "formal-independent-validation",
        "source_commit": source_commit,
        "lambda": SCHEDULER.LAMBDA,
        "candidate_accept_lock_s": 0.7,
        "baseline_accept_lock_s": 1.0,
        "reject_lock_s": 1.0,
        "seeds": list(SCHEDULER.SEEDS),
        "run_count": len(rows),
        "all_pre_compression_checks_passed": True,
        "physical_collision_count": sum(
            row["physical_collision_episodes"] for row in rows
        ),
        "per_run": rows,
        "comparisons": comparisons,
        "candidate_vs_baseline": {
            "topology_balanced_relative_improvement_percent": statistics.mean(
                candidate_vs_baseline_relative
            ),
            "worst_condition_relative_improvement_percent": min(
                candidate_vs_baseline_relative
            ),
        },
        "candidate_vs_yamashita": {
            "topology_balanced_relative_improvement_percent": statistics.mean(
                candidate_vs_yamashita_relative
            ),
            "worst_condition_relative_improvement_percent": min(
                candidate_vs_yamashita_relative
            ),
        },
        "preregistered_decision": {
            "safety_ok": safety_ok,
            "condition_checks": adoption_checks,
            "adopt_accept_lock_0p7_as_common_intersection_timing": adopt_timing,
            "mean_speed_higher_than_yamashita_in_both_topologies": all(
                value["mean_speed_higher_than_yamashita"]
                for value in adoption_checks.values()
            ),
            "strong_speed_evidence_vs_yamashita_in_both_topologies": all(
                value["speed_ci_strictly_positive_vs_yamashita"]
                for value in adoption_checks.values()
            ),
        },
        "limitations": [
            "The validation is limited to Eval.3 500/500/500 and Eval.5 300/300/300/300.",
            "A positive mean without a strictly positive paired 95% bootstrap interval is treated as conditional evidence, not a general superiority claim.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--date-tag", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if args.workers < 1 or args.workers > 2:
        parser.error("--workers must be 1 or 2")
    root = args.root.resolve()
    contexts = [
        context_from_output(root, condition, method, args.date_tag)
        for condition in SCHEDULER.CONDITION_ORDER
        for method in SCHEDULER.METHOD_ORDER
    ]
    rows = [
        analyze_run(context, seed, args.source_commit)
        for context in contexts
        for seed in SCHEDULER.SEEDS
    ]
    errors = [
        f"{row['context']}/seed-{row['seed']}: {row['errors']}"
        for row in rows if row["errors"]
    ]
    if errors:
        raise RuntimeError("pre-compression audit failed:\n" + "\n".join(errors))
    summary = build_summary(rows, args.source_commit)

    sys.path.insert(0, str(ROOT / "scripts"))
    from compress_diagnostic_artifacts import process as compress  # noqa: E402

    for context in contexts:
        BASE.write_json(context["output"] / SUMMARY_NAME, summary)
        BASE.write_json(
            context["output"] / "post-run-audit.json",
            {
                "schema_version": 1,
                "ok": True,
                "phase": "pre-compression",
                "source_commit": args.source_commit,
                "run_count": len(SCHEDULER.SEEDS),
                "errors": [],
            },
        )
    for context in contexts:
        compress(context["output"], args.workers)
        removed = BASE.remove_source_snapshots(context["output"])
        compression = json.loads(
            (context["output"] / "compression-audit.json").read_text()
        )
        split = json.loads(
            (context["output"] / "storage-split-audit.json").read_text()
        )
        if not (
            compression.get("all_verified") is True
            and split.get("all_verified") is True
        ):
            raise RuntimeError(f"{context['tag']}: compression verification failed")
        BASE.write_json(
            context["output"] / "post-run-audit.json",
            {
                "schema_version": 1,
                "ok": True,
                "phase": "complete",
                "source_commit": args.source_commit,
                "run_count": len(SCHEDULER.SEEDS),
                "compression_verified": True,
                "storage_split_verified": True,
                "compressed_item_count": compression.get("item_count"),
                "removed_reconstructable_source_snapshots": removed,
                "external_storage": "pending",
                "errors": [],
            },
        )
    print(json.dumps({
        "status": "completed",
        "run_count": summary["run_count"],
        "all_pre_compression_checks_passed": True,
        "decision": summary["preregistered_decision"],
    }, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
