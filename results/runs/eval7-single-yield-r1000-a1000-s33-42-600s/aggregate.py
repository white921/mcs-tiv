import json
import math
import sys
from pathlib import Path
from collections import Counter, defaultdict

job = Path(sys.argv[1])

def rows(path):
    with path.open() as stream:
        for line in stream:
            yield json.loads(line)

expected = {r['seed']: r['input_sha256'] for r in json.loads((job/'reference.json').read_text())['reports']}
results = {}
pooled = Counter()
pooled_frames = []
for seed, digest in sorted(expected.items()):
    run = job / 'runs' / 'eval7' / f'seed-{seed}'
    manifest = json.loads((run/'manifest.json').read_text())
    assert manifest['exit_code'] == 0 and manifest['source_unchanged'] and manifest['single_yield_candidate']
    assert manifest['fixed_vehicle_input']['sha256'] == digest and manifest['checkpoints_written'] == 10
    steps = [r['sim_time'] for r in rows(run/'runtime.jsonl')]
    assert len(steps) == 6000 and steps[-1] == 600
    counts = Counter()
    starts = Counter()
    frame_times = defaultdict(int)
    for row in rows(run/'phases.jsonl'):
        starts[row['t'], row['vehicle'], row['offer']] += 1
        frame_times[row['t'], row['vehicle']] += row['ns']
        stages = row['phases']
        calls = stages.get('evaluate', [0,0])[0]
        assert calls in (0, 1)
        counts['decisions'] += 1
        counts['reached'] += calls
        counts['decision_ns'] += row['ns']
        for name, (n, ns) in stages.items():
            counts[name+'_ns'] += ns
            counts[name+'_calls'] += n
    assert starts == Counter((r['sim_time'], r['receiver_id'], r['desired_path_id']) for r in rows(run/'negotiations.jsonl') if r['event'] == 'started')
    official = {(r['sim_time'], r['receiver_id']):r['decision_wall_ms'] for r in rows(run/'receiver-timing.jsonl')}
    assert frame_times.keys() == official.keys()
    assert all(math.isclose(ns/1e6,official[key],abs_tol=1e-7) for key,ns in frame_times.items())
    frames = sorted(ns/1e6 for ns in frame_times.values())
    pooled_frames.extend(frames)
    pooled.update(counts)
    results[seed] = dict(counts=counts, input_sha256=digest, active_frames=len(frames), frames_over_100ms=sum(x>100 for x in frames))
n = pooled['decisions']
reached = pooled['reached']
out = dict(seeds=results, total=pooled, decisions=n, reached=reached, skipped=n-reached, reached_pct=100*reached/n,
           mean_decision_ms=pooled['decision_ns']/n/1e6, mean_generation_ms=pooled['generateAlterPath_ns']/n/1e6,
           mean_evaluation_per_decision_ms=pooled['evaluate_ns']/n/1e6, mean_evaluation_when_reached_ms=pooled['evaluate_ns']/reached/1e6,
           active_frames=len(pooled_frames), frames_over_100ms=sum(x>100 for x in pooled_frames),
           active_frame_p95_ms=sorted(pooled_frames)[math.ceil(.95*len(pooled_frames))-1])
(job/'verified-timing.json').write_text(json.dumps(out,indent=2)+'\n')
