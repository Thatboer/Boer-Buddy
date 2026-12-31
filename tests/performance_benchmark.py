"""Repeatable offline performance comparison (source companion and native worker).

Uses only synthetic desktop/media facts, loopback, a temporary local profile and
read-only aggregate CPU/memory counters. No physical hardware, real media,
screenshots, accounts, microphone or AI. Results are machine-specific.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import statistics
import queue
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import Request, build_opener, ProxyHandler

import psutil

ROOT = Path(__file__).resolve().parents[1]
KEY = "0123456789abcdef0123456789abcdef"
FIXTURE_MEDIA = {"track": "Synthetic track", "artist": "Fixture",
                 "playing": False, "source": "", "sources": 0, "media_ready": True}


def child(repo, library):
    sys.path.insert(0, str(Path(repo) / "companion"))
    import boer_pc
    import pc_awareness
    from unittest.mock import patch

    # Deliberately avoid reading real open applications or media, even in CI.
    pc_awareness.visible_windows = lambda *_: [
        {"name": "Fixture app " + str(i % 10), "game": "", "display": 1 + i % 2,
         "foreground": i == 0, "minimized": False} for i in range(60)]
    pc_awareness.get_media_facts = lambda _: [dict(FIXTURE_MEDIA)]
    with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ,
            {"LOCALAPPDATA": temp, "XDG_CONFIG_HOME": temp}):
        service = boer_pc.Service(boer_pc.Media())
        service.media.status = lambda *_: dict(FIXTURE_MEDIA)
        if library:
            from native_core import configure
            configure(service, library, media=False)
            assert service.native_metrics is not None
        with boer_pc.serve("127.0.0.1", 0, {"127.0.0.1"}, service, KEY) as server:
            print(server.server_port, flush=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                sys.stdin.read()
            finally:
                server.shutdown()
                thread.join(timeout=2)


def sample_ms(values):
    return {"median_ms": round(statistics.median(values), 3),
            "p95_ms": round(sorted(values)[max(0, int(len(values)*.95)-1)], 3)}


def measure(repo, lib, worker=None, count=25):
    start = time.perf_counter()
    cmd = [sys.executable, str(Path(__file__).resolve()), "--child", "--repo", str(repo)]
    if lib:
        cmd += ["--lib", str(lib)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    proc = psutil.Process(p.pid)
    try:
        ready = queue.Queue(maxsize=1)
        threading.Thread(target=lambda: ready.put(p.stdout.readline()),daemon=True).start()
        port = int(ready.get(timeout=30))
        startup = (time.perf_counter()-start)*1000
        opener = build_opener(ProxyHandler({}))
        url = f"http://127.0.0.1:{port}"
        def get(path, body=None):
            t = time.perf_counter()
            headers = {"X-Boer-Panel-Key": KEY, "Content-Type": "application/json"}
            with opener.open(Request(url+path, None if body is None else json.dumps(body).encode(),
                                     headers=headers), timeout=15) as r:
                data = json.load(r)
            if path in ("/status","/pc/status"):
                assert data["protocol"] == 4
                if path=="/status":
                    assert data["track"] == FIXTURE_MEDIA["track"]
            else:
                assert isinstance(data["answer"], str)
                if body and body.get("intent") in ("overview","apps"):
                    assert "Fixture app 0" in data["answer"]
            return (time.perf_counter()-t)*1000
        first = get("/status")
        ping = [get("/pc/status") for _ in range(count)]
        status = [get("/status") for _ in range(count)]
        awareness = [get("/pc/awareness", {"intent":"overview"}) for _ in range(count)]
        at = time.perf_counter()
        with ThreadPoolExecutor(max_workers=4) as pool:
            concurrent = list(pool.map(lambda _: get("/status"), range(count)))
        total = (time.perf_counter()-at)*1000
        a = proc.cpu_times()
        time.sleep(1.5)
        b = proc.cpu_times()
        idle = max(0,100 * (b.user+b.system-a.user-a.system)/1.5)
        result = dict(startup_ms=round(startup,3), first_status_ms=round(first,3),
                      pc_status=sample_ms(ping), status=sample_ms(status),
                      awareness=sample_ms(awareness), concurrent=sample_ms(concurrent),
                      concurrent_total_ms=round(total,3), idle_cpu_pct_one_core=round(idle,3),
                      rss_mib=round(proc.memory_info().rss/1048576,3))
        if worker:
            # Rust serial worker with its existing stdio test entry point.
            sys.path.insert(0,str(Path(repo)/"rust-lab/tests"))
            from test_wire import Wire
            env = dict(os.environ, BOER_RUST_PANEL_KEY=KEY)
            w = Wire([str(worker), "--port", "stdio-test", "--backend-port", str(port)], env)
            try:
                assert w.hello().startswith(b"BUSB1 READY")
                def request(i, path, body=None):
                    start=time.perf_counter()
                    code,data,kind=w.req(i,path,body)
                    assert (code,kind)==(200,"END") and isinstance(json.loads(data),dict)
                    if path=="/pc/awareness":
                        assert "Fixture app 0" in json.loads(data)["answer"]
                    return (time.perf_counter()-start)*1000
                result["worker_ping"] = sample_ms([request(i,"/pc/status") for i in range(1,count+1)])
                result["worker_awareness"] = sample_ms([
                    request(i+count,"/pc/awareness",{"intent":"apps"}) for i in range(1,count+1)])
            finally:
                w.close()
        return result
    finally:
        if p.stdin:
            p.stdin.close()
        try:
            p.wait(timeout=8)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        if p.stdout:
            p.stdout.close()
        if p.stderr:
            p.stderr.close()


def median(rows):
    return {k: median([r[k] for r in rows]) if isinstance(rows[0][k],dict)
            else round(statistics.median(r[k] for r in rows),3) for k in rows[0]}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--repo", type=Path, default=ROOT)
    p.add_argument("--lib", type=Path)
    p.add_argument("--worker", type=Path)
    p.add_argument("--baseline-repo", type=Path)
    p.add_argument("--baseline-lib", type=Path)
    p.add_argument("--baseline-worker", type=Path)
    p.add_argument("--child", action="store_true")
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--count", type=int, default=25)
    args = p.parse_args()
    if args.child:
        child(args.repo,args.lib)
    else:
        cases={"candidate_legacy":(args.repo,None,None)}
        if args.lib:
            cases["candidate_native"]=(args.repo,args.lib,args.worker)
        if args.baseline_repo:
            cases["baseline_legacy"]=(args.baseline_repo,None,None)
            if args.baseline_lib:
                cases["baseline_native"]=(args.baseline_repo,args.baseline_lib,args.baseline_worker)
        rows={k:[] for k in cases}
        for r in range(args.rounds):
            for k,values in (list(cases.items()) if r%2==0 else reversed(list(cases.items()))):
                rows[k].append(measure(*values,count=args.count))
        print(json.dumps({"platform":sys.platform,"rounds":args.rounds,"requests":args.count,
                          "medians":{k:median(v) for k,v in rows.items()},"samples":rows},indent=2))
