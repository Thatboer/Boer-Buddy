"""Explicitly opted-in native metrics only; reports no private process data."""
import ctypes,json
from pathlib import Path
class RustMetrics:
    def __init__(self,library):
        path=Path(library).resolve(strict=True)
        self.dll=ctypes.CDLL(str(path))
        self.fn=self.dll.boer_metrics_json
        self.fn.argtypes=[ctypes.POINTER(ctypes.c_ubyte),ctypes.c_size_t]
        self.fn.restype=ctypes.c_size_t
        self.process_fn=getattr(self.dll,"boer_process_name",None)
        if self.process_fn is not None:
            self.process_fn.argtypes=[ctypes.c_uint32,ctypes.POINTER(ctypes.c_ubyte),ctypes.c_size_t]
            self.process_fn.restype=ctypes.c_size_t
        self.sample()  # warm the CPU delta without blocking the next UI request
    def sample(self):
        data=(ctypes.c_ubyte*256)();n=self.fn(data,len(data))
        if not 0<n<=len(data):return {}
        doc=json.loads(bytes(data[:n]))
        result={k:v for k,v in doc.items() if k in ('cpu','memory','disk') and type(v)==int and 0<=v<=100}
        if doc.get('pc_activity') in ('active','idle','unknown'): result['pc_activity']=doc['pc_activity']
        return result


    def process_name(self,pid):
        """Read only an already-discovered visible window's basename."""
        if self.process_fn is None or type(pid) is not int or not 1<=pid<=0xffffffff:
            return None
        data=(ctypes.c_ubyte*1024)()
        n=self.process_fn(pid,data,len(data))
        if not 0<n<=len(data):
            return None
        try:
            name=bytes(data[:n]).decode("utf-8")
        except UnicodeError:
            return None
        if not name or any(c in name for c in ("/","\\",":","\0")):
            return None
        return name
