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
    # Real native window hit testing: the center of the draggable title
    # strip must be HTCAPTION, while the dedicated close region is HTCLIENT.
    def lparam(x,y):return (y & 0xffff)<<16 | (x & 0xffff)
    u.SendMessageW.argtypes=[W.HWND,W.UINT,W.WPARAM,W.LPARAM]
    u.SendMessageW.restype=W.LPARAM
    assert u.SendMessageW(hwnd,0x84,0,lparam(rect.left+100,rect.top+28))==2,"Header drag target"
    assert u.SendMessageW(hwnd,0x84,0,lparam(rect.left+340,rect.top+28))==1,"Close target is not a drag region"
    # Exercise the dedicated in-app close gesture on the real HWND.
    u.SendMessageW(hwnd,0x0201,1,lparam(340,28))
    time.sleep(.15)
    u.SendMessageW(hwnd,0x0202,0,lparam(340,28))
    assert proc.wait(timeout=15)==0,"In-app close did not exit cleanly"
    print("PASS exact installed package files, native frameless 800x480, draggable header and in-app close")
finally:
    if proc.poll() is None:
        if handles: u.PostMessageW(handles[0],0x10,0,0)
        try: proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
            raise
