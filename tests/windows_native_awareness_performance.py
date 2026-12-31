"""Windows CI only. Benchmark one-shot PID caching with our own visible fixture windows."""
from pathlib import Path
import argparse
import importlib.util
import json
import os
import statistics
import sys
import time
import tkinter as tk
from unittest.mock import patch
import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"companion"))
import pc_awareness as candidate

def median_run(action, count):
    before=time.perf_counter_ns()
    for _ in range(count):
        result=action()
        assert result
    return (time.perf_counter_ns()-before)/count/1000

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--baseline",type=Path,required=True)
    args=p.parse_args()
    assert sys.platform=="win32"
    spec=importlib.util.spec_from_file_location("baseline_awareness",args.baseline/"companion/pc_awareness.py")
    baseline=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(baseline)
    pid=os.getpid()
    old=lambda:psutil.Process(pid).name()

    # Only synthetic window names and this process's PID are counted; no actual
    # desktop window titles or process names are printed, stored or uploaded.
    roots=[]
    try:
        for i in range(8):
            root=tk.Tk()
            roots.append(root)
            root.title("BOER SYNTHETIC FIXTURE " + str(i))
            root.geometry(f"120x100+{12+i*130}+120")
            root.update()
        roots[0].lift()
        roots[0].focus_force()
        roots[0].update()
        original=psutil.Process
        app=candidate.app_name(old())[0]
        def scan(module):
            hits=[]
            def counted(value=None):
                if value==pid:
                    hits.append(value)
                return original(value)
            with patch.object(psutil,"Process",side_effect=counted):
                rows=module.visible_windows()
            assert rows and sum(r["name"]==app for r in rows)>=2
            assert "BOER SYNTHETIC FIXTURE" not in str(rows)
            return len(hits)
        baseline_hits=scan(baseline)
        cached_hits=scan(candidate)
        assert baseline_hits>=2 and cached_hits==1
        # A second explicit request must run a fresh PID lookup, not reuse
        # the previous snapshot or any process identities from it.
        assert scan(candidate)==1
        # End-to-end scan benchmark (includes unchanged Win32 window filtering).
        scans={k:[] for k in ("baseline","candidate")}
        for i in range(5):
            for k,action in (("baseline",baseline.visible_windows),
                    ("candidate",candidate.visible_windows)):
                scans[k].append(median_run(action,15))
        print(json.dumps({"visible_window_scan_us":
                          {k:round(statistics.median(v),3) for k,v in scans.items()},
                          "fixture_pid_queries":{"baseline":baseline_hits,"candidate":cached_hits,
                                                 "next_request":1}},indent=2))
    finally:
        for root in reversed(roots):
            root.destroy()

if __name__=="__main__":
    main()
