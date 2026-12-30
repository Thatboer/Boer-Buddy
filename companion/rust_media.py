"""Opt-in native media controls. Failure never replays a transport command."""
import ctypes
import json
from pathlib import Path

COMMANDS = {"": 0, "toggle": 1, "next": 2, "previous": 3, "source": 4}
class RustMedia:
    def __init__(self, path):
        self.dll = ctypes.CDLL(str(Path(path).resolve(strict=True)))
        self.fn = self.dll.boer_media_json
        self.fn.argtypes = [ctypes.c_uint32, ctypes.c_char_p, ctypes.c_size_t,
                            ctypes.POINTER(ctypes.c_ubyte), ctypes.c_size_t]
        self.fn.restype = ctypes.c_size_t
    def request(self, command="", source=""):
        if command not in COMMANDS or not isinstance(source,str):
            raise ValueError("Invalid native media request")
        raw = source.encode("utf-8")
        if len(raw)>2048 or b"\0" in raw:
            raise ValueError("Invalid native media source")
        data=(ctypes.c_ubyte*32768)()
        n=self.fn(COMMANDS[command],raw,len(raw),data,len(data))
        if not 0<n<=len(data):
            raise RuntimeError("Native media query failed")
        state=json.loads(bytes(data[:n]))
        if type(state) is not dict or type(state.get("available")) is not bool:
            raise ValueError("Invalid native media response")
        if state["available"]:
            if type(state.get("playing")) is not bool or type(state.get("sources")) is not int or not 0<=state["sources"]<=256:
                raise ValueError("Invalid native media state")
            if any(not isinstance(state.get(k),str) for k in ("source","track","artist","result")):
                raise ValueError("Invalid native media metadata")
        return state

def control_then_refresh(native, command, selected, refresh):
    """Never replay an action, even if the native response is lost.
    Refresh uses only the original read-only state path (including artwork)."""
    try:
        result=native.request(command,selected)
    except Exception:
        result={"available":False,"result":"Native control not confirmed"}
    if result.get("available"):
        source=result.get("source","")
        if command=="source":
            selected=source
        try:
            state=refresh(selected)
        except Exception:
            state=dict(result,backend="Native Rust media")
        state["result"]=result.get("result","")
        return state,selected
    # User may deliberately try again later; never issue fallback controls here.
    try:
        state=refresh(selected)
    except Exception:
        state={"track":"Refreshing player","artist":"Native media unavailable",
               "playing":False,"source":"","sources":0,"media_ready":False}
    state["result"]="Native control not confirmed; try again"
    return state,selected
