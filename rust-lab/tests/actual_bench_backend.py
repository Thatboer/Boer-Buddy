"""Build 38 feature service with original direct USB or Rust relay; no real device."""
import sys,os,secrets,subprocess,threading,time,tempfile
from test_wire import ROOT, EXE
sys.path.insert(0,str(ROOT/'legacy'/'companion'))
from usb_link import Reader,ProtocolSession
import boer_pc
class End(Exception):pass
class Port:
    def read(self,n):
        data=sys.stdin.buffer.read1(n)
        if not data:raise End()
        return data
    @property
    def in_waiting(self):return 4096
    def write(self,data):sys.stdout.buffer.write(data);sys.stdout.buffer.flush();return len(data)
with tempfile.TemporaryDirectory() as tmp:
    os.environ['LOCALAPPDATA']=tmp
    service=boer_pc.Service(boer_pc.Media())
    if sys.argv[1]=='cached-python':
        import psutil
        from pathlib import Path
        class Cached:
            def __init__(self):
                psutil.cpu_percent(interval=None); self.last=time.monotonic(); self.last_disk=time.monotonic(); self.data={'memory':round(psutil.virtual_memory().percent),'disk':round(psutil.disk_usage(str(Path.home())).percent)}
            def sample(self):
                now=time.monotonic()
                if now-self.last>=.2:
                    self.data.update(cpu=round(psutil.cpu_percent(interval=None)),memory=round(psutil.virtual_memory().percent));self.last=now
                if now-self.last_disk>=3:
                    self.data['disk']=round(psutil.disk_usage(str(Path.home())).percent);self.last_disk=now
                return self.data.copy()
        service.native_metrics=Cached()
    if sys.argv[1]=='metrics':
        from rust_metrics import RustMetrics
        lib=EXE.parent/('boer_buddy_rust_link.dll' if os.name=='nt' else 'libboer_buddy_rust_link.so')
        service.native_metrics=RustMetrics(lib)
    if sys.argv[1] in ('direct','metrics','cached-python'):
        p=Port();r=Reader(p,threading.Event());s=ProtocolSession(service,p,r)
        try:
            while True:
                line=r.line(time.monotonic()+3600)
                if line is not None:s.process(line)
        except End:pass
    else:
        key=secrets.token_hex(16)
        with boer_pc.serve('127.0.0.1',0,{'127.0.0.1'},service,key) as server:
            t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
            try:
                child=subprocess.Popen([str(EXE),'--port','stdio-test','--backend-port',str(server.server_port)],env=dict(os.environ,BOER_RUST_PANEL_KEY=key))
                child.wait()
            finally:server.shutdown();t.join(2)
