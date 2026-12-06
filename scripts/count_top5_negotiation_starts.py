#!/usr/bin/env python3
"""Recover receiver-side starts from complete Eval.7 top-five diagnostic traces."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path


def events(directory, name, *, desired_conflicts=False):
    path = directory / name
    stream = path.open("rb") if path.exists() else gzip.open(str(path) + ".gz", "rb")
    with stream:
        for line in stream:
            # The trace writer emits compact JSON. Most conflict records are
            # planner checks unrelated to receiver-side desired-path checks.
            if desired_conflicts and b'"desired"' not in line:
                continue
            event = json.loads(line)
            if not desired_conflicts or event["check_type"] == "desired":
                yield event


def count_starts(directory, verify_recorded=False):
    manifest = json.loads((directory / "manifest.json").read_text())
    if not (manifest["merge_top_five"] and manifest["exit_code"] == 0
            and manifest["conflict_trace_enabled"] and manifest["negotiation_trace_enabled"]):
        raise ValueError(f"requires a completed top-five run with both traces: {directory}")
    votes = {}
    winners = set()
    positive = set()
    recorded = Counter()
    for event in events(directory, "negotiations.jsonl"):
        key = (event["sim_time"], event["sender_id"], event["desired_path_id"])
        if event["event"] == "started":
            recorded[(*key, event["receiver_id"])] += 1
        elif event["event"] == "top5_vote":
            if key in votes:
                raise ValueError(f"repeated ballot: {key}")
            votes[key] = set(event["negotiation_vehicle_ids"])
            details = event["details"]
            positive.update((*key, receiver) for receiver in details["yield_ranks"])
            if details["unanimous"]:
                winners.add(key)

    starts = set()
    for event in events(directory, "conflicts.jsonl", desired_conflicts=True):
        key = (event["sim_time"], event["other_vehicle_id"], event["other_path_id"])
        if key not in votes:
            continue
        receiver = event["ego_vehicle_id"]
        attempt = (*key, receiver)
        # Only winning packets also reach the live controller that frame.
        # Exclude its nonparticipants and collapse the second check by a voter.
        if receiver not in votes[key] or attempt in starts:
            if key not in winners:
                raise ValueError(f"unexpected conflict for a filtered offer: {attempt}")
            continue
        starts.add(attempt)
    if not positive.issubset(starts) or not recorded.keys() <= starts:
        raise ValueError(f"missing receiver conflicts: {directory}")
    if verify_recorded and Counter(starts) != recorded:
        raise ValueError(f"reconstructed and recorded starts differ: {directory}")
    return {"seed": manifest["seed"], "receiver_starts": len(starts),
            "logged_starts": sum(recorded.values())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch", type=Path)
    parser.add_argument("--verify-recorded", action="store_true",
                        help="require exact event-key agreement with the corrected logger")
    args = parser.parse_args()
    batch = json.loads((args.batch / "experiment-manifest.json").read_text())
    if batch["status"] != "completed":
        parser.error("requires a completed batch")
    rows = [count_starts(args.batch / task["case"] / f"seed-{task['seed']}", args.verify_recorded)
            for task in batch["tasks"]]
    print(json.dumps({"per_seed": rows, "receiver_starts": sum(r["receiver_starts"] for r in rows),
                      "logged_starts": sum(r["logged_starts"] for r in rows)}, indent=2))
