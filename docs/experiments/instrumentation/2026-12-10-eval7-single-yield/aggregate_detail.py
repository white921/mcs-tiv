"""Summarize the decision trace without rerunning SUMO. All raw timings use ns."""
import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean


def rows(path):
    with path.open() as stream:
        for line in stream:
            yield json.loads(line)


def distribution(values):
    if not values:
        return {}
    s = sorted(values)
    return dict(n=len(s), mean_ms=mean(s)/1e6, max_ms=s[-1]/1e6,
                **{f"p{p}_ms":s[math.ceil(p*len(s)/100)-1]/1e6 for p in (50,95,99)})


def key(r):
    return (r["t"], r["vehicle"], r["offer"])


class Totals:
    def __init__(self):
        self.wall, self.cpu = [], []
        self.counts = Counter()
        self.outcomes = Counter()
        self.slowest = []
        self.phases = defaultdict(lambda: [0, 0, 0, 0, [], []])
        self.screens = defaultdict(list)
        self.screen_cpu = Counter()

    def add_screen(self, r):
        self.screens[r["reason"]].append(r["ns"])
        self.screen_cpu[r["reason"]] += r["thread_cpu_ns"]

    def add(self, r, seed):
        tree = dict(r["phase_tree"])
        assert r["schema"]==2 and all(len(v)==5 and min(v)>=0 for v in tree.values())
        assert r["ns"] == r["root_self_ns"]+sum(v[2] for v in tree.values())
        assert r["thread_cpu_ns"] == r["root_self_cpu_ns"]+sum(v[4] for v in tree.values())
        assert min(r["root_self_ns"],r["root_self_cpu_ns"])>=0
        assert r["phases"].get("evaluate",[0])[0] in (0,1)
        assert r["counts"].get("ranked_candidates",0) in (0,1)
        tree["decision_other"] = [1,r["root_self_ns"],r["root_self_ns"],r["root_self_cpu_ns"],r["root_self_cpu_ns"]]
        self.wall.append(r["ns"])
        self.cpu.append(r["thread_cpu_ns"])
        self.counts.update(r["counts"])
        self.outcomes["accepted" if r["accepted"] else "no_accept"] += 1
        self.outcomes["evaluation_reached" if "evaluate" in r["phases"] else "evaluation_skipped"] += 1
        if len(self.slowest)<10 or r["ns"]>self.slowest[-1]["ns"]:
            self.slowest.append(dict(seed=seed,t=r["t"],vehicle=r["vehicle"],offer=r["offer"],ns=r["ns"]))
            self.slowest.sort(key=lambda x:x["ns"], reverse=True)
            del self.slowest[10:]
        for name,(calls,wall,own,cpu,own_cpu) in tree.items():
            v=self.phases[name]
            v[0]+=calls
            v[1]+=wall
            v[2]+=own
            v[3]+=own_cpu
            v[4].append(wall)
            v[5].append(own)

    def summary(self):
        n=len(self.wall)
        total=sum(self.wall)
        return dict(decision_wall=distribution(self.wall), decision_thread_cpu=distribution(self.cpu),
                    outcomes=dict(self.outcomes),work_counts=dict(self.counts),slowest=self.slowest,
                    screening={k:dict(wall=distribution(v),total_thread_cpu_ms=self.screen_cpu[k]/1e6)
                               for k,v in self.screens.items()},
                    phases={k:dict(calls=v[0], decisions_reached=len(v[4]),
                                   inclusive_ms_per_call=v[1]/v[0]/1e6,
                                   inclusive_ms_per_started_decision=v[1]/n/1e6,
                                   self_ms_per_started_decision=v[2]/n/1e6,
                                   self_thread_cpu_ms_per_started_decision=v[3]/n/1e6,
                                   share_of_all_decision_wall_pct=100*v[2]/total,
                                   inclusive_per_reached_decision=distribution(v[4]),
                                   self_per_reached_decision=distribution(v[5]))
                            for k,v in self.phases.items()})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job",type=Path)
    parser.add_argument("--seed",type=int,choices=range(33,43))
    args=parser.parse_args()
    seeds=[args.seed] if args.seed is not None else list(range(33,43))
    pooled=Totals()
    per_seed={}
    for seed in seeds:
        run=args.job/"runs"/"eval7"/f"seed-{seed}"
        manifest=json.loads((run/"manifest.json").read_text())
        assert manifest["exit_code"]==0 and manifest["source_unchanged"] and manifest["single_yield_candidate"]
        one=Totals()
        screened, decisions = Counter(), Counter()
        for r in rows(run/"receiver-screen.jsonl"):
            one.add_screen(r)
            pooled.add_screen(r)
            if r["reason"]=="conflict":
                screened[key(r)]+=1
        for r in rows(run/"phases.jsonl"):
            one.add(r,seed)
            pooled.add(r,seed)
            decisions[key(r)]+=1
        starts=Counter((r["sim_time"],str(r["receiver_id"]),r["desired_path_id"])
                       for r in rows(run/"negotiations.jsonl") if r["event"]=="started")
        assert decisions and decisions==screened==starts
        per_seed[seed]=one.summary()
    name="detailed-timing.json" if args.seed is None else f"detailed-timing-seed-{args.seed}.json"
    out=args.job/name
    tmp=out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(dict(per_seed=per_seed,pooled=pooled.summary()),indent=2,allow_nan=False)+"\n")
    tmp.replace(out)


if __name__=="__main__":
    main()
