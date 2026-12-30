"""Same host, equivalent wire workload. Not a full-app benchmark."""
import json,time,statistics,sys
import psutil
from test_wire import Wire,EXE,ROOT

def test(cmd):
    t=time.perf_counter_ns();w=Wire(cmd);p=psutil.Process(w.p.pid)
    try:
        assert w.hello().startswith(b'BUSB1 READY');start=(time.perf_counter_ns()-t)/1e6
        time.sleep(.15);rss=p.memory_info().rss/1048576
        assert w.req(1,'/media/artwork/'+'a'*64)[0]==200
        cpu=p.cpu_times();begin=cpu.user+cpu.system;t=time.perf_counter()
        for i in range(2,2002):
            code,data,kind=w.req(i,'/status');assert (code,kind)==(200,'END');assert json.loads(data)['route']=='/status'
        small=(time.perf_counter()-t)*1e6/2000
        t=time.perf_counter()
        for i in range(2002,2130):
            code,data,kind=w.req(i,'/media/artwork/'+'a'*64);assert (code,len(data),kind)==(200,96800,'END')
        art=(time.perf_counter()-t)*1e6/128
        cpu=p.cpu_times();return dict(start_ms=start,rss_mib=rss,status_us=small,artwork_us=art,cpu_s=cpu.user+cpu.system-begin)
    finally:w.close()
cmds={'python':[sys.executable,str(ROOT/'tests/python_wire_baseline.py')],'rust':[str(EXE),'--stdio','--mock']}
res={k:[] for k in cmds}
for _ in range(5):
    for k,cmd in cmds.items():res[k].append(test(cmd))
summary={k:{metric:round(statistics.median(row[metric] for row in vals),4) for metric in vals[0]} for k,vals in res.items()}
print(json.dumps({'method':'Five alternating fresh-process runs, 2000 JSON status and 128 precomputed 96800-byte artwork round trips via stdio; median; RSS after 150ms idle; same host, mock services only','summary':summary,'samples':res},indent=2))
