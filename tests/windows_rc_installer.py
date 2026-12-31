"""Smoke the actual Start-menu launch and close gesture from installed RC files."""
from pathlib import Path
from hashlib import file_digest
import ctypes as C
from ctypes import wintypes as W
import os
import psutil
import sys
import time

root = Path(sys.argv[1]).resolve(strict=True)
shortcut = Path(sys.argv[2]).resolve(strict=True)
program = root / "BOER-AI.exe"
for line in (root / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
    digest, name = line.split("  ", 1)
    with (root / name).open("rb") as source:
        assert file_digest(source, "sha256").hexdigest() == digest, name

u = C.windll.user32
u.GetWindowThreadProcessId.argtypes = (W.HWND, C.POINTER(W.DWORD))
u.GetWindowThreadProcessId.restype = W.DWORD
u.IsWindowVisible.argtypes = (W.HWND,)
u.IsWindowVisible.restype = W.BOOL
u.GetWindowRect.argtypes = (W.HWND, C.POINTER(W.RECT))
u.GetWindowRect.restype = W.BOOL
u.GetClientRect.argtypes = (W.HWND, C.POINTER(W.RECT))
u.GetClientRect.restype = W.BOOL
u.ClientToScreen.argtypes = (W.HWND, C.POINTER(W.POINT))
u.ClientToScreen.restype = W.BOOL
u.SetForegroundWindow.argtypes = (W.HWND,)
u.SetForegroundWindow.restype = W.BOOL
u.SetCursorPos.argtypes = (C.c_int, C.c_int)
u.SetCursorPos.restype = W.BOOL
u.GetCursorPos.argtypes = (C.POINTER(W.POINT),)
u.GetCursorPos.restype = W.BOOL
u.PostMessageW.argtypes = (W.HWND, W.UINT, W.WPARAM, W.LPARAM)
u.PostMessageW.restype = W.BOOL
u.SendMessageW.argtypes = (W.HWND, W.UINT, W.WPARAM, W.LPARAM)
u.SendMessageW.restype = W.LPARAM
callback_type = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
u.EnumWindows.argtypes = (callback_type, W.LPARAM)
u.EnumWindows.restype = W.BOOL

def candidate_processes():
    result = {}
    for p in psutil.process_iter(["exe"]):
        try:
            if p.info["exe"] and os.path.samefile(p.info["exe"], program):
                result[p.pid] = p
        except (OSError, psutil.Error):
            pass
    return result

assert not candidate_processes(), "Candidate already running"
handles = []
launched = {}
@callback_type
def visit(hwnd, param):
    pid = W.DWORD()
    u.GetWindowThreadProcessId(hwnd, C.byref(pid))
    if pid.value in launched and u.IsWindowVisible(hwnd):
        handles.append((hwnd, pid.value))
    return True

def lp(x, y): return (y & 0xffff) << 16 | (x & 0xffff)

try:
    # Use the actual installed Start-menu shortcut, not the package build folder.
    os.startfile(shortcut)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        launched.update(candidate_processes())
        handles.clear()
        u.EnumWindows(visit, 0)
        if handles: break
        time.sleep(.2)
    assert handles, "Installed candidate did not open from Start menu"
    hwnd, pid = handles[0]
    proc = launched[pid]
    rect = W.RECT()
    assert u.GetClientRect(hwnd, C.byref(rect))
    assert (rect.right, rect.bottom) == (800, 480), rect
    origin = W.POINT(0, 0)
    assert u.ClientToScreen(hwnd, C.byref(origin))
    assert u.SendMessageW(hwnd, 0x84, 0, lp(origin.x+100, origin.y+28)) == 2, "Header drag target"
    assert u.SendMessageW(hwnd, 0x84, 0, lp(origin.x+340, origin.y+28)) == 1, "Close target"
    u.SetForegroundWindow(hwnd)
    assert u.SetCursorPos(origin.x+340, origin.y+28)
    pos = W.POINT()
    assert u.GetCursorPos(C.byref(pos)) and (pos.x,pos.y)==(origin.x+340,origin.y+28)
    assert u.PostMessageW(hwnd,0x0201,1,lp(340,28))
    time.sleep(.15)
    assert u.PostMessageW(hwnd,0x0202,0,lp(340,28))
    proc.wait(timeout=20)
    print("PASS: installed Start-menu shortcut opened exact candidate; native 800×480 and close control verified")
finally:
    # Kill only this test's exact installed candidate executable on failure.
    for p in candidate_processes().values():
        p.kill()
        p.wait(timeout=15)
