"""Verify the actual installed payload and fixed-size native window."""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
from hashlib import file_digest
import subprocess, time, sys

root=Path(sys.argv[1])
for line in (root/"SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
    sha,name=line.split("  ",1)
    with (root/name).open("rb") as f:
        assert file_digest(f,"sha256").hexdigest()==sha, name

u=C.windll.user32
proc=subprocess.Popen([str(root/"BOER-AI.exe")],cwd=root)
handles=[]
callback_type=C.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
@callback_type
def visit(hwnd,param):
    pid=W.DWORD()
    u.GetWindowThreadProcessId(hwnd,C.byref(pid))
    if pid.value==proc.pid and u.IsWindowVisible(hwnd):
        handles.append(hwnd)
    return True
try:
    for i in range(150):
        handles.clear()
        u.EnumWindows(visit,0)
        if handles: break
        if proc.poll() is not None: raise AssertionError("Buddy exited before opening")
        time.sleep(.2)
    assert handles,"Buddy window missing"
    hwnd=handles[0]
    rect=W.RECT()
    assert u.GetWindowRect(hwnd,C.byref(rect))
    assert (rect.right-rect.left,rect.bottom-rect.top)==(800,480),rect
    style=u.GetWindowLongW(hwnd,-16)
    assert style & (0x00C00000 | 0x00040000 | 0x00020000 | 0x00010000)==0,hex(style)
    print("PASS exact installed package files and real frameless 800x480 window")
finally:
    if proc.poll() is None:
        if handles: u.PostMessageW(handles[0],0x10,0,0)
        try: proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
            raise
