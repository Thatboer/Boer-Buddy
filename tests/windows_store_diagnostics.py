"""Launch the hidden CI-only diagnostics via Windows package activation."""
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
from uuid import UUID
import sys
import time

family, report_name = sys.argv[1:]
report = Path(report_name).resolve()
assert not report.exists()
ole = c.OleDLL("ole32")
ole.CoInitializeEx(None, 2)
clsid = (c.c_ubyte * 16).from_buffer_copy(UUID("45BA127D-10A8-46EA-8AB7-56EA9078943C").bytes_le)
iid = (c.c_ubyte * 16).from_buffer_copy(UUID("2E941141-7F97-4756-BA1D-9DECDE894A3D").bytes_le)
obj = c.c_void_p()
ole.CoCreateInstance.argtypes = (c.c_void_p, c.c_void_p, w.DWORD, c.c_void_p, c.POINTER(c.c_void_p))
ole.CoCreateInstance(c.byref(clsid), None, 4, c.byref(iid), c.byref(obj))
table = c.cast(obj, c.POINTER(c.POINTER(c.c_void_p))).contents
activate = c.WINFUNCTYPE(c.HRESULT, c.c_void_p, w.LPCWSTR, w.LPCWSTR, w.DWORD, c.POINTER(w.DWORD))(table[3])
pid = w.DWORD()
hr = activate(obj, family + "!Diagnostics", '"' + str(report) + '"', 0, c.byref(pid))
if hr < 0:
    raise OSError(f"Windows package activation failed: {hr:#x}")
print(f"Activated CI-only diagnostics in PID {pid.value}", flush=True)
release = c.WINFUNCTYPE(w.ULONG, c.c_void_p)(table[2])
try:
    deadline = time.monotonic() + 560
    while time.monotonic() < deadline:
        if report.is_file():
            content = report.read_text(encoding="utf-8", errors="replace")
            if "FAIL INSTALLED DIAGNOSTICS" in content or "FAIL test host has no MSIX" in content:
                print(content, flush=True)
                raise AssertionError("Installed diagnostics failed")
            if "PASS INSTALLED DIAGNOSTICS" in content:
                print(content, flush=True)
                assert content.count("TTS -> Whisper transcript") >= 7
                break
        time.sleep(.5)
    else:
        if report.exists():
            print(report.read_text(encoding="utf-8", errors="replace"), flush=True)
        raise TimeoutError("Installed package diagnostics timed out")
finally:
    release(obj)
    ole.CoUninitialize()
