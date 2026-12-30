import json,time,statistics,sys
import psutil
from test_wire import Wire,ROOT,EXE

def bench(mode):
    t=time.perf_counter_ns();w=Wire([str(EXE),'--stdio','--native-monitor'] if mode=='native' else [sys.executable,str(ROOT/'tests/actual_bench_backend.py'),mode]);p=psutil.Process(w.p.pid)
    try:
        assert w.hello().startswith(b'BUSB1 READY');start=(time.perf_counter_ns()-t)/1e6;time.sleep(.2)
        procs=[p,*p.children(recursive=True)];mem=sum(x.memory_info().rss for x in procs)/1048576
        for i in range(1,11):assert w.req(i,'/pc/status')[0]==200
        t=time.perf_counter()
        for i in range(11,211):
            code,data,kind=w.req(i,'/pc/status');assert (code,kind)==(200,'END');assert json.loads(data)['protocol']==4
        pc=(time.perf_counter()-t)*1e6/200
        t=time.perf_counter()
        for i in range(211,221):
            code,data,kind=w.req(i,'/status');assert (code,kind)==(200,'END');assert 'cpu' in json.loads(data)
        status=(time.perf_counter()-t)*1000/10
        return dict(start_ms=start,rss_mib=mem,pc_status_us=pc,full_status_ms=status)
    finally:w.close()
res={x:[] for x in ['direct','hybrid','native','metrics','cached-python']}
for i in range(3):
    for mode in res:res[mode].append(bench(mode))
med={k:{m:round(statistics.median(x[m] for x in v),4) for m in v[0]} for k,v in res.items()}
print(json.dumps({'method':'Three alternating runs using actual Build 38 Python Service and mocked stdio serial. Direct Python protocol vs Rust child relaying through authenticated loopback HTTP vs read-only native Rust monitor (no AI, media, voice, deck integrations) vs existing direct manager with in-process Rust metrics library (all existing features retained) vs a Python-only equivalent nonblocking cache. Total process-tree RSS, 200 /pc/status and ten full /status reads, Linux host; no physical device or production credentials.','summary':med,'samples':res},indent=2))
