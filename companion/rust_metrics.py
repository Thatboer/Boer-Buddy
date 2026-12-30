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
        self.sample()  # warm the CPU delta without blocking the next UI request
    def sample(self):
        data=(ctypes.c_ubyte*256)();n=self.fn(data,len(data))
        if not 0<n<=len(data):return {}
        doc=json.loads(bytes(data[:n]))
        result={k:v for k,v in doc.items() if k in ('cpu','memory','disk') and type(v)==int and 0<=v<=100}
        if doc.get('pc_activity') in ('active','idle','unknown'): result['pc_activity']=doc['pc_activity']
        return result
