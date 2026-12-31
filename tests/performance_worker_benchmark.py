"""Compare original and candidate Rust stdio→authenticated loopback adapter.

Uses exactly one synthetic HTTP server and alternating fresh native workers.
Measures no physical UART; no real devices, media, model or credentials.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import json
import os
from pathlib import Path
import statistics
import sys
import threading
import time

import psutil

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"rust-lab/tests"))
from test_wire import Wire

KEY="0123456789abcdef0123456789abcdef"
ART=bytes(i%256 for i in range(96800))

class Fixture(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):self.respond()
    def do_POST(self):self.respond()
    def respond(self):
        if self.headers.get("X-Boer-Panel-Key")!=KEY:
            self.send_error(403);return
        body=self.rfile.read(int(self.headers.get("Content-Length",0)))
        if self.command=="POST":
            assert json.loads(body)=={"intent":"apps"}
        data=ART if self.path.startswith("/media/artwork/") else b'{"fixture":true}'
        self.send_response(200)
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

def measure(exe, port, count):
    env=dict(os.environ,BOER_RUST_PANEL_KEY=KEY)
    worker=Wire([str(exe),"--port","stdio-test","--backend-port",str(port)],env)
    process=psutil.Process(worker.p.pid)
    try:
        assert worker.hello().startswith(b"BUSB1 READY")
        for i in range(1,11):assert worker.req(i,"/pc/status")[0]==200
        start_cpu=process.cpu_times()
        def batch(start, path, body, n):
            times=[]
            for i in range(start,start+n):
                t=time.perf_counter_ns()
                code,data,kind=worker.req(i,path,body)
                elapsed=(time.perf_counter_ns()-t)/1000
                assert (code,kind)==(200,"END")
                assert data==(ART if path.startswith("/media/artwork/") else b'{"fixture":true}')
                times.append(elapsed)
            return {"median_us":statistics.median(times),"p95_us":sorted(times)[int(n*.95)-1]}
        result={"ping":batch(11,"/pc/status",None,count),
                "post":batch(11+count,"/pc/awareness",{"intent":"apps"},count),
                "artwork":batch(11+count*2,"/media/artwork/"+"a"*64,None,64)}
        end=process.cpu_times()
        result["cpu_s"]=max(0,end.user+end.system-start_cpu.user-start_cpu.system)
        result["rss_mib"]=process.memory_info().rss/1048576
        return result
    finally:
        worker.close()

def med(rows):
    return {k:med([r[k] for r in rows]) if isinstance(rows[0][k],dict)
            else round(statistics.median(r[k] for r in rows),3) for k in rows[0]}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--candidate",type=Path,required=True)
    p.add_argument("--rounds",type=int,default=5)
    p.add_argument("--count",type=int,default=300)
    args=p.parse_args()
    cases={"baseline":args.baseline,"candidate":args.candidate}
    rows={k:[] for k in cases}
    with ThreadingHTTPServer(("127.0.0.1",0),Fixture) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            for i in range(args.rounds):
                for k,v in (list(cases.items()) if i%2==0 else reversed(list(cases.items()))):
                    rows[k].append(measure(v,server.server_port,args.count))
        finally:
            server.shutdown()
    print(json.dumps({"runs":args.rounds,"requests_per_kind":args.count,
                      "median":{k:med(v) for k,v in rows.items()},"samples":rows},indent=2))
