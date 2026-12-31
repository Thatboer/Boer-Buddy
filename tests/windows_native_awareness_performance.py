"""Windows CI only. Benchmark a known fixture PID and our own visible windows."""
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
from rust_metrics import RustMetrics
import pc_awareness as candidate

def median_run(action, count):
    before=time.perf_counter_ns()
    for _ in range(count):
        result=action()
        assert result
    return (time.perf_counter_ns()-before)/count/1000

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--library",type=Path,required=True)
    p.add_argument("--baseline",type=Path,required=True)
    args=p.parse_args()
    assert sys.platform=="win32"
    spec=importlib.util.spec_from_file_location("baseline_awareness",args.baseline/"companion/pc_awareness.py")
    baseline=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(baseline)
    native=RustMetrics(args.library)
    pid=os.getpid()
    old=lambda:psutil.Process(pid).name()
    new=lambda:native.process_name(pid)
    assert new().casefold()==old().casefold()
    assert native.process_name(0) is None
    assert native.process_name(0xffffffff) is None
    assert native.process_name("1234") is None
    assert not any(c in new() for c in ("/","\\",":"))
    samples={k:[] for k in ("old","new")}
    for i in range(5):
        for k,action in (("old",old),("new",new)) if i%2==0 else (("new",new),("old",old)):
            samples[k].append(median_run(action,1000))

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
        def scan(module, lookup=None):
            hits=[]
            def counted(value=None):
                if value==pid:
                    hits.append(value)
                return original(value)
            with patch.object(psutil,"Process",side_effect=counted):
                rows=module.visible_windows(lookup) if lookup is not None else module.visible_windows()
            assert rows and sum(r["name"]==app for r in rows)>=2
            assert "BOER SYNTHETIC FIXTURE" not in str(rows)
            return len(hits)
        baseline_hits=scan(baseline)
        cached_hits=scan(candidate)
        native_hits=[]
        def count_lookup(value):
            if value==pid:native_hits.append(value)
            return native.process_name(value)
        fallback_hits=scan(candidate,count_lookup)
        assert baseline_hits>=2 and cached_hits==1 and fallback_hits==0 and len(native_hits)==1
        # End-to-end scan benchmark (includes unchanged Win32 window filtering).
        scans={k:[] for k in ("baseline","candidate")}
        for i in range(5):
            for k,action in (("baseline",baseline.visible_windows),
                    ("candidate",lambda:candidate.visible_windows(native.process_name))):
                scans[k].append(median_run(action,15))
        print(json.dumps({"native_name_lookup_us":{k:round(statistics.median(v),3) for k,v in samples.items()},
                          "visible_window_scan_us":{k:round(statistics.median(v),3) for k,v in scans.items()},
                          "fixture_pid_queries":{"baseline":baseline_hits,"cached":cached_hits,
                                                 "candidate_native":len(native_hits),"candidate_psutil":fallback_hits}},
                         indent=2))
    finally:
        for root in reversed(roots):
            root.destroy()

if __name__=="__main__":
    main()
