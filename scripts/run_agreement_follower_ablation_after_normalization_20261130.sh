#!/usr/bin/env bash
set -euo pipefail

current_unit="mcs-merge-follower-normalization-v2-20261130.service"
experiment_root="${1:?experiment root is required}"
source_commit="${2:?source commit is required}"
python315="/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv/.venv-py315-sumo128/bin/python3.15"
sumo_home="/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv/.venv-py315-sumo128/lib/python3.15/site-packages/sumo"
normalization_root="/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv-merge-follower-normalization"
smoke_root="/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv-smoke-artifacts/20261130-agreement-follower-ablation"
lambda_value="0.4663214828907273"
fixed_input="fixed_inputs/thesis/eval7-flow-sweep/requesting-1000-accepting-1000/seed-{seed}.jsonl"

printf '{"event":"waiting_for_normalization_batch","unit":"%s"}\n' \
    "$current_unit"
while systemctl --user is-active --quiet "$current_unit"; do
    sleep 30
done

unit_result="$(systemctl --user show "$current_unit" -p Result --value)"
exec_status="$(systemctl --user show "$current_unit" -p ExecMainStatus --value)"
if [[ "$unit_result" != "success" || "$exec_status" != "0" ]]; then
    printf '{"event":"normalization_unit_failed","result":"%s","status":"%s"}\n' \
        "$unit_result" "$exec_status" >&2
    exit 1
fi

"$python315" -c '
import json
import pathlib
import sys
root = pathlib.Path(sys.argv[1]) / "results" / "runs"
names = (
    "merge-follower-normalization-sqrt-l0466321-development-v2-20261130",
    "merge-follower-normalization-mean-l0408560-development-v2-20261130",
)
for name in names:
    manifest = json.loads((root / name / "experiment-manifest.json").read_text())
    status = manifest.get("status")
    if (manifest.get("status") != "completed"
            or manifest.get("completed_simulations") != 10
            or manifest.get("failed_simulations") != 0):
        raise SystemExit(f"normalization batch is not complete: {name}: {status}")
' "$normalization_root"

if [[ "$(git -C "$experiment_root" rev-parse HEAD)" != "$source_commit" ]]; then
    printf '{"event":"experiment_source_commit_changed"}\n' >&2
    exit 1
fi
if [[ -n "$(git -C "$experiment_root" status --porcelain)" ]]; then
    printf '{"event":"experiment_worktree_dirty"}\n' >&2
    exit 1
fi
if pgrep -x sumo >/dev/null; then
    printf '{"event":"sumo_processes_remain_after_normalization"}\n' >&2
    exit 1
fi

mkdir -p "$smoke_root"
common_smoke=(
    --output
    --cases eval7
    --seeds 33
    --workers 1
    --duration 600
    --stop-time 60
    --eval7-flows 1000 1000
    --fixed-input-override "$fixed_input"
    --bus-allocation fixed
    --deceleration-active
    --deceleration-convex-lambda "$lambda_value"
    --deceleration-follower-normalization sqrt-followers
    --agreement-lease-seconds 0
    --no-diagnostic-traces
    --no-prediction-event-trace
    --checkpoint-interval 0
    --sumo-home "$sumo_home"
    --python "$python315"
)

run_smoke() {
    local tag="$1"
    local model="$2"
    local revalidation="$3"
    local output="$smoke_root/$tag"
    local command=(
        "$python315" "$experiment_root/scripts/run_thesis_batch.py"
        "${common_smoke[@]:0:1}" "$output" "${common_smoke[@]:1}"
        --deceleration-follower-model "$model"
    )
    if [[ "$revalidation" == "1" ]]; then
        command+=(--agreement-commit-revalidation)
    fi
    "${command[@]}"
}

printf '{"event":"agreement_follower_smoke_started"}\n'
run_smoke a-legacy-no-revalidation legacy-gap 0
run_smoke b-legacy-revalidation legacy-gap 1
run_smoke c-idm-no-revalidation idm 0
run_smoke d-idm-revalidation idm 1
printf '{"event":"agreement_follower_smoke_completed"}\n'

exec "$python315" "$experiment_root/scripts/run_lambda_shared_queue.py" \
    --candidate a-legacy-no-revalidation "$lambda_value" sqrt-followers legacy-gap 0 \
        "$experiment_root" agreement-follower-a-legacy-no-revalidation-development-20261130 \
    --candidate b-legacy-revalidation "$lambda_value" sqrt-followers legacy-gap 1 \
        "$experiment_root" agreement-follower-b-legacy-revalidation-development-20261130 \
    --candidate c-idm-no-revalidation "$lambda_value" sqrt-followers idm 0 \
        "$experiment_root" agreement-follower-c-idm-no-revalidation-development-20261130 \
    --candidate d-idm-revalidation "$lambda_value" sqrt-followers idm 1 \
        "$experiment_root" agreement-follower-d-idm-revalidation-development-20261130 \
    --sumo-home "$sumo_home" \
    --python "$python315" \
    --fixed-input-override "$fixed_input" \
    --eval7-flows 1000 1000 \
    --seeds 33 34 35 36 37 38 39 40 41 42 \
    --duration 600 \
    --slots 15
