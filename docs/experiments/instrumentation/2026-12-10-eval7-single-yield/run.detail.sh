#!/bin/bash
set -eu
job=/home/shige/mcs-eval7-20261209/control/eval7-yield1-1000-600-20261210
exec >>"$job/job.log" 2>&1
date -Is
echo 'Waiting for prior Maria simulations to finish for isolated timing.'
while systemctl --user is-active --quiet mcs-merge850-five-20261210.service || pgrep -x sumo >/dev/null; do sleep 60; done
date -Is
echo 'Starting single-worker measurement.'
wrapper="$job/../merge850-five-20261210/exec-850"
rt="/media/yamada/UbuntuData/home-yamada/Documents/卒業研究/mcs-tiv/.venv-py315-sumo128"
test "$(git -C "$job/source" rev-parse HEAD)" = 0f30655e59c3ebd10730e7c5e152585a7b634542
test -z "$(git -C "$job/source" status --porcelain)"
python3 -u "$job/sample_host.py" "$job/host-load.jsonl" "$$" &
sampler=$!
trap 'kill "$sampler" 2>/dev/null || true' EXIT
"$wrapper" "$rt/bin/python3.15" "$job/source/scripts/run_thesis_batch.py" --sumo-home "$rt/lib/python3.15/site-packages/sumo" --output "$job/runs" --cases eval7 --eval7-flows 1000 1000 --fixed-input-override 'fixed_inputs/thesis/eval7-flow-sweep/requesting-1000-accepting-1000/seed-{seed}.jsonl' --seeds 33 34 35 36 37 38 39 40 41 42 --workers 1 --duration 600 --deceleration-active --deceleration-convex-lambda 0.9 --merge-top-five --single-yield-candidate --diagnostic-traces --checkpoint-interval 60
"$wrapper" "$rt/bin/python3.15" "$job/aggregate.py" "$job"
"$wrapper" "$rt/bin/python3.15" "$job/aggregate_detail.py" "$job"
echo "Verified detailed timings for all 10 seeds."
date -Is
