#!/usr/bin/env python3
"""Audit and compact one completed Eval.7 diagnostic cohort."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil

from finalize_eval35_lambda_screening import (
    aggregate,
    analyze_run,
    digest,
    read_json,
    write_json,
)


SEEDS = tuple(range(33, 43))
RETAINED_FILES = (
    "manifest.json",
    "evaluation-metrics.json",
    "deceleration-audit.json",
    "tiv-audit.json",
    "physical-collisions.jsonl",
    "stdout.log",
    "stderr.log",
)


def configuration_errors(
    manifest: dict,
    *,
    follower_normalization: str,
    follower_model: str,
    agreement_revalidation: bool,
    allow_unrecorded_follower_model: bool,
) -> list[str]:
    prediction = manifest.get("deceleration_prediction", {})
    errors = []
    if prediction.get("follower_normalization") != follower_normalization:
        errors.append("follower_normalization")
    recorded_follower_model = prediction.get("follower_model")
    follower_model_matches = recorded_follower_model == follower_model
    if (
        allow_unrecorded_follower_model
        and follower_model == "legacy-gap"
        and recorded_follower_model is None
    ):
        follower_model_matches = True
    if not follower_model_matches:
        errors.append("follower_model")
    revalidation = manifest.get("agreement_commit_revalidation", {})
    if bool(revalidation.get("enabled")) != agreement_revalidation:
        errors.append("agreement_commit_revalidation")
    return errors


def retained_inventory(run: Path) -> list[dict[str, object]]:
    inventory = []
    for name in RETAINED_FILES:
        path = run / name
        if not path.is_file():
            raise RuntimeError(f"required retained artifact is missing: {path}")
        sha256, size = digest(path)
        inventory.append({"path": name, "sha256": sha256, "size_bytes": size})
    return inventory


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--condition", required=True)
    parser.add_argument("--lambda-value", type=float, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument(
        "--follower-normalization",
        choices=("maximum-followers", "sqrt-followers", "mean-followers"),
        required=True,
    )
    parser.add_argument(
        "--follower-model", choices=("legacy-gap", "idm"), required=True
    )
    parser.add_argument(
        "--allow-unrecorded-follower-model",
        action="store_true",
        help=(
            "accept an absent follower_model field as legacy-gap for cohorts "
            "created before that manifest field existed"
        ),
    )
    parser.add_argument("--agreement-revalidation", action="store_true")
    parser.add_argument("--audit-only", action="store_true")
    args = parser.parse_args()

    output = args.output.resolve()
    experiment = read_json(output / "experiment-manifest.json")
    errors = []
    if experiment.get("status") != "completed":
        errors.append("experiment_status")
    if experiment.get("completed_simulations") != len(SEEDS):
        errors.append("completed_simulations")
    if experiment.get("failed_simulations") != 0:
        errors.append("failed_simulations")
    if experiment.get("tasks") != [
        {"case": "eval7", "seed": seed} for seed in SEEDS
    ]:
        errors.append("tasks")

    rows = []
    inventories = {}
    source_inventories = {}
    for seed in SEEDS:
        run = output / "eval7" / f"seed-{seed}"
        row, run_errors = analyze_run(
            run,
            seed=seed,
            source_commit=args.source_commit,
            lambda_value=args.lambda_value,
        )
        rows.append(row)
        errors.extend(f"seed-{seed}:{error}" for error in run_errors)
        manifest = read_json(run / "manifest.json")
        errors.extend(
            f"seed-{seed}:{error}"
            for error in configuration_errors(
                manifest,
                follower_normalization=args.follower_normalization,
                follower_model=args.follower_model,
                agreement_revalidation=args.agreement_revalidation,
                allow_unrecorded_follower_model=(
                    args.allow_unrecorded_follower_model
                ),
            )
        )
        inventories[seed] = retained_inventory(run)
        source = run / "source"
        if not source.is_dir():
            errors.append(f"seed-{seed}:source_snapshot_missing")
        else:
            source_inventories[seed] = {
                "file_count": sum(1 for path in source.rglob("*") if path.is_file()),
                "size_bytes": sum(
                    path.stat().st_size for path in source.rglob("*") if path.is_file()
                ),
            }

    if errors:
        raise RuntimeError("diagnostic audit failed: " + ", ".join(errors[:20]))

    summary = {
        "schema_version": 1,
        "classification": "diagnostic-development",
        "condition": args.condition,
        "case": "eval7",
        "lambda": args.lambda_value,
        "follower_normalization": args.follower_normalization,
        "follower_model": args.follower_model,
        "follower_model_was_unrecorded": args.allow_unrecorded_follower_model,
        "agreement_commit_revalidation": args.agreement_revalidation,
        "source_commit": args.source_commit,
        "seeds": list(SEEDS),
        "aggregate": aggregate(rows),
        "per_seed": rows,
    }
    if args.audit_only:
        print(json.dumps({"status": "audit-passed", "output": str(output)}))
        return 0

    write_json(output / "diagnostic-summary.json", summary)
    for seed, row in zip(SEEDS, rows):
        run = output / "eval7" / f"seed-{seed}"
        write_json(run / "diagnostic-run-summary.json", row)
        shutil.rmtree(run / "source")
        write_json(
            run / "retention-audit.json",
            {
                "schema_version": 1,
                "ok": True,
                "classification": "diagnostic-development",
                "retained_artifacts": inventories[seed],
                "deleted_reconstructable_source_snapshot": {
                    "path": "source",
                    **source_inventories[seed],
                    "source_sha256_recorded_in_manifest": True,
                },
            },
        )
    write_json(
        output / "post-run-audit.json",
        {
            "schema_version": 1,
            "ok": True,
            "classification": "diagnostic-development",
            "condition": args.condition,
            "source_commit": args.source_commit,
            "run_count": len(rows),
            "physical_collision_episodes": summary["aggregate"][
                "physical_collision_episodes"
            ],
            "source_snapshots_removed": len(rows),
            "errors": [],
        },
    )
    print(json.dumps({"status": "completed", "output": str(output)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
