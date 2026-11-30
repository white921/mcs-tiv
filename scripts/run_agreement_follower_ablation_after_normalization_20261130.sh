#!/usr/bin/env bash
set -euo pipefail

current_unit="mcs-merge-follower-normalization-v2-20261130.service"
experiment_root="${1:?experiment root is required}"
source_commit="${2:?source commit is required}"
python315="/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv/.venv-py315-sumo128/bin/python3.15"
sumo_home="/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv/.venv-py315-sumo128/lib/python3.15/site-packages/sumo"
normalization_root="/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv-merge-follower-normalization"
sqrt_output="$normalization_root/results/runs/merge-follower-normalization-sqrt-l0466321-development-v2-20261130"
mean_output="$normalization_root/results/runs/merge-follower-normalization-mean-l0408560-development-v2-20261130"
orchestration_log="$sqrt_output/orchestration.jsonl"
smoke_root="/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv-smoke-artifacts/20261130-agreement-follower-ablation"
lambda_value="0.4663214828907273"
fixed_input="fixed_inputs/thesis/eval7-flow-sweep/requesting-1000-accepting-1000/seed-{seed}.jsonl"

printf '{"event":"waiting_for_normalization_queue_submission","unit":"%s"}\n' \
    "$current_unit"
while true; do
    submitted=0
    if [[ -f "$orchestration_log" ]]; then
        submitted="$(grep -c '"event": "slot_filled"' "$orchestration_log" || true)"
    fi
    if (( submitted >= 20 )); then
        break
    fi
    if ! systemctl --user is-active --quiet "$current_unit"; then
        printf '{"event":"normalization_unit_stopped_before_all_submitted","submitted":%s}\n' \
            "$submitted" >&2
        exit 1
    fi
    sleep 30
done
printf '{"event":"normalization_queue_fully_submitted","submitted":%s}\n' \
    "$submitted"

if [[ "$(git -C "$experiment_root" rev-parse HEAD)" != "$source_commit" ]]; then
    printf '{"event":"experiment_source_commit_changed"}\n' >&2
    exit 1
fi
if [[ -n "$(git -C "$experiment_root" status --porcelain)" ]]; then
    printf '{"event":"experiment_worktree_dirty"}\n' >&2
    exit 1
fi

external_active() {
    "$python315" -c '
import json
import pathlib
import sys
active = 0
for root_text in sys.argv[1:]:
    root = pathlib.Path(root_text)
    status = json.loads((root / "experiment-manifest.json").read_text()).get("status")
    if status not in ("running", "completed"):
        raise SystemExit(f"external experiment is not viable: {root}: {status}")
    for path in root.rglob("manifest.json"):
        if json.loads(path.read_text()).get("exit_code") is None:
            active += 1
print(active)
' "$sqrt_output" "$mean_output"
}

wait_for_stable_slot() {
    while true; do
        local external
        local sumo
        external="$(external_active)"
        sumo="$(pgrep -x sumo 2>/dev/null | wc -l || true)"
        if (( external == sumo && sumo < 15 )); then
            return
        fi
        sleep 10
    done
}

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
    wait_for_stable_slot
    "${command[@]}"
}

printf '{"event":"agreement_follower_smoke_started"}\n'
run_smoke a-legacy-no-revalidation legacy-gap 0
run_smoke b-legacy-revalidation legacy-gap 1
run_smoke c-idm-no-revalidation idm 0
run_smoke d-idm-revalidation idm 1
printf '{"event":"agreement_follower_smoke_completed"}\n'

wait_for_stable_slot

exec "$python315" "$experiment_root/scripts/run_lambda_shared_queue.py" \
    --candidate a-legacy-no-revalidation "$lambda_value" sqrt-followers legacy-gap 0 \
        "$experiment_root" agreement-follower-a-legacy-no-revalidation-development-20261130 \
    --candidate b-legacy-revalidation "$lambda_value" sqrt-followers legacy-gap 1 \
        "$experiment_root" agreement-follower-b-legacy-revalidation-development-20261130 \
    --candidate c-idm-no-revalidation "$lambda_value" sqrt-followers idm 0 \
        "$experiment_root" agreement-follower-c-idm-no-revalidation-development-20261130 \
    --candidate d-idm-revalidation "$lambda_value" sqrt-followers idm 1 \
        "$experiment_root" agreement-follower-d-idm-revalidation-development-20261130 \
    --external-output "$sqrt_output" \
    --external-output "$mean_output" \
    --sumo-home "$sumo_home" \
    --python "$python315" \
    --fixed-input-override "$fixed_input" \
    --eval7-flows 1000 1000 \
    --seeds 33 34 35 36 37 38 39 40 41 42 \
    --duration 600 \
    --slots 15
