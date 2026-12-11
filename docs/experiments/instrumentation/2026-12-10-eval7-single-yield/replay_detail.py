"""Check new timers on recorded real arguments without launching SUMO."""
import contextlib
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns, thread_time_ns
from types import SimpleNamespace

job, fixture, output = map(Path, sys.argv[1:])
output.mkdir(exist_ok=False)
os.environ["MCS_RECEIVER_TIMING_AUDIT"] = str(output/"receiver-timing.jsonl")
source = (fixture/"replay.py").read_text().split("with (here/'per-vote.jsonl')")[0]
source = source.replace("src=Path('/home/shige/mcs-eval7-20261209/source')", "src=Path("+repr(str(job/"source"))+")")
ns = {"__file__":str(fixture/"replay.py")}
exec(compile(source, str(fixture/"replay.py"), "exec"),ns)
import vote_probe
with open(os.devnull, "w") as null, contextlib.redirect_stdout(null):
    for sample in ns["iter_samples"]("proposed"):
        vote_probe.begin()
        start_cpu = thread_time_ns()
        start = perf_counter_ns()
        result = ns["replay"](sample,"proposed")
        wall, cpu = perf_counter_ns()-start, thread_time_ns()-start_cpu
        vote_probe.finish(SimpleNamespace(simTime=result["t"],id=result["receiver"],typeID="fixture"),
                          SimpleNamespace(pathID=result["offer"]),wall,cpu,None)
rows = [json.loads(x) for x in (output/"phases.jsonl").read_text().splitlines()]
assert len(rows)==135
for row in rows:
    tree=row["phase_tree"]
    assert row["root_self_ns"]+sum(v[2] for v in tree.values())==row["ns"]
    assert row["root_self_cpu_ns"]+sum(v[4] for v in tree.values())==row["thread_cpu_ns"]
    assert all(min(v)>=0 for v in tree.values())
    assert row["phases"]["generateAlterPath"][0]==1
assert sum(r["phases"].get("evaluate",[0])[0] for r in rows)==53
print("Verified 135 recorded decisions including 53 evaluations; trajectory signatures, decisions and two timer partitions matched.")
