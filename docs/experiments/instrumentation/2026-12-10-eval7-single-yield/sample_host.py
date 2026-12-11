"""Capture host load outside the simulation process for interpreting wall timings."""
import datetime
import json
import os
import subprocess
import sys
import time
from pathlib import Path

out=Path(sys.argv[1])
parent=int(sys.argv[2])
with out.open("x",buffering=1) as stream:
    while os.getppid()==parent:
        clocks={}
        for p in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq"):
            try:
                clocks[p.parents[1].name]=int(p.read_text())
            except (OSError,ValueError):
                continue
        s=subprocess.run(["pgrep","-x","sumo"],text=True,stdout=subprocess.PIPE)
        print(json.dumps(dict(time=datetime.datetime.now().astimezone().isoformat(),
                              sumo_pids=s.stdout.split(),loadavg=os.getloadavg(),
                              frequency_khz=clocks)),file=stream)
        time.sleep(60)
