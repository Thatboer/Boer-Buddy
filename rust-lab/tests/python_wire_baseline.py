import sys,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'legacy'/'companion'))
from usb_link import Reader,ProtocolSession,MAX_ARTWORK,MAX_PREVIEW
class End(Exception): pass
class Port:
    out=sys.stdout.buffer
    inp=sys.stdin.buffer
    def read(self,n):
        b=self.inp.read1(n)
        if not b: raise End()
        return b
    @property
    def in_waiting(self): return 4096
    def write(self,data): self.out.write(data);self.out.flush();return len(data)
ART=bytes(i%256 for i in range(MAX_ARTWORK))
PRE=bytes(i%256 for i in range(MAX_PREVIEW))
class Screen:
    def handle(self,m,p,b):
        if p.startswith('/screen/preview/'): return 200, PRE
        if p=='/screen/ask':return 403, {'error':'Review preview first'}
        return None
class Service:
    screen=Screen()
    def handle(self,m,p,b):
        if p.startswith('/media/artwork/'):return ART
        return {'ok':True,'route':p}
p=Port();r=Reader(p,threading.Event());s=ProtocolSession(Service(),p,r)
try:
    while True:
        line=r.line(time.monotonic()+3600)
        if line is not None:s.process(line)
except End: pass
