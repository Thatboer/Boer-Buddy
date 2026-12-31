"""Smoke the actual Start-menu launch and close gesture from installed RC files."""
from pathlib import Path
from hashlib import file_digest
import ctypes as C
from ctypes import wintypes as W
import os
import psutil
import sys
import time
import struct
import json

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
    def size():
        r=W.RECT();assert u.GetClientRect(hwnd,C.byref(r));return r.right,r.bottom
    def wait_size(expected):
        until=time.monotonic()+10
        while time.monotonic()<until:
            if size()==expected:return
            time.sleep(.1)
        raise AssertionError((size(),expected))
    def click(x,y):
        origin=W.POINT(0,0);assert u.ClientToScreen(hwnd,C.byref(origin))
        u.SetForegroundWindow(hwnd)
        assert u.SetCursorPos(origin.x+x,origin.y+y)
        assert u.PostMessageW(hwnd,0x0201,1,lp(x,y))
        time.sleep(.15)
        assert u.PostMessageW(hwnd,0x0202,0,lp(x,y))
        time.sleep(.35)
    def capture(name):
        w,h=size();gdi=C.windll.gdi32
        gdi.CreateCompatibleDC.argtypes=(W.HDC,);gdi.CreateCompatibleDC.restype=W.HDC
        gdi.CreateDIBSection.argtypes=(W.HDC,C.c_void_p,W.UINT,C.POINTER(C.c_void_p),W.HANDLE,W.DWORD)
        gdi.CreateDIBSection.restype=W.HBITMAP
        gdi.SelectObject.argtypes=(W.HDC,W.HANDLE);gdi.SelectObject.restype=W.HANDLE
        gdi.DeleteObject.argtypes=(W.HANDLE,);gdi.DeleteDC.argtypes=(W.HDC,)
        u.PrintWindow.argtypes=(W.HWND,W.HDC,W.UINT);u.PrintWindow.restype=W.BOOL
        info=struct.pack("<IiiHHIIiiII",40,w,-h,1,32,0,w*h*4,0,0,0,0)
        buf=C.create_string_buffer(info);ptr=C.c_void_p();dc=gdi.CreateCompatibleDC(None)
        assert dc
        bmp=gdi.CreateDIBSection(dc,buf,0,C.byref(ptr),None,0);assert bmp and ptr.value
        old=gdi.SelectObject(dc,bmp)
        try:
            assert u.PrintWindow(hwnd,dc,1),"Actual Win32 client render failed"
            raw=C.string_at(ptr,w*h*4)
            out=Path("windows-visuals");out.mkdir(exist_ok=True)
            (out/(name+".bmp")).write_bytes(struct.pack("<2sIHHI",b"BM",54+len(raw),0,0,54)+info+raw)
            return raw,w,h
        finally:
            gdi.SelectObject(dc,old);gdi.DeleteObject(bmp);gdi.DeleteDC(dc)
    assert size() in ((800,480),(1000,628)),size()
    if size()==(800,480):assert u.PostMessageW(hwnd,0x0100,0x7a,0) # F11
    wait_size((1000,628))
    time.sleep(.5)
    raw,w,h=capture("RC6-Desktop-Workspace")
    def rgb(x,y):
        p=(y*w+x)*4;return tuple(raw[p:p+3][::-1])
    assert rgb(3,3)==(16,16,22),rgb(3,3)
    assert rgb(w-5,3)==(16,16,22),"Right edge must be fully rendered, not clipped"
    assert len(set(raw[0::32]))>15,"Native panel and chrome must contain actual content"
    origin=W.POINT(0,0);assert u.ClientToScreen(hwnd,C.byref(origin))
    assert u.SendMessageW(hwnd,0x84,0,lp(origin.x+100,origin.y+28))==2,"Window header drag target"
    assert u.SendMessageW(hwnd,0x84,0,lp(origin.x+960,origin.y+28))==1,"Outer close hit"
    click(910,245) # actual Room creator shortcut, then ensure pixel content changed
    room,_,_=capture("RC6-Desktop-Room-Creator")
    assert room!=raw,"Room creator shortcut redraws the real underlying panel"
    click(910,190) # Desk
    # User-accessible F10 sizes exercise the actual Windows scaled input surface.
    assert u.PostMessageW(hwnd,0x0100,0x79,0) # F10
    wait_size((850,533))
    scaled,w,h=capture("RC6-Scaled-Workspace")
    assert tuple(scaled[((w-5)+3*w)*4:((w-5)+3*w)*4+3][::-1])==(16,16,22)
    def scaled_click(x,y):click(x*w//1000,y*h//628)
    scaled_click(910,245)
    scaled_room,_,_=capture("RC6-Scaled-Room-Creator")
    assert scaled_room!=scaled
    # Native Add target is in panel-local coordinates, shifted by chrome offset.
    scaled_click(20+685,94+219)
    cfg=Path(os.environ["LOCALAPPDATA"])/"BOER-AI"/"settings.json"
    state=json.loads(cfg.read_text())
    assert len(state["rooms"][state["roomSlot"]])==3,"Scaled Add must persist an actual furniture item"
    # Reset to normal size using the same keyboard user path.
    assert u.PostMessageW(hwnd,0x0100,0x79,0)
    wait_size((700,439))
    assert u.PostMessageW(hwnd,0x0100,0x79,0)
    wait_size((1000,628))
    click(910,190)
    click(910,421) # Compact view button
    wait_size((800,480))
    capture("RC6-Compact-Panel")
    origin=W.POINT(0,0);assert u.ClientToScreen(hwnd,C.byref(origin))
    assert u.SendMessageW(hwnd,0x84,0,lp(origin.x+100,origin.y+28))==2,"Compact header drag target"
    assert u.SendMessageW(hwnd,0x84,0,lp(origin.x+340,origin.y+28))==1,"Compact close target"
    click(340,28)
    proc.wait(timeout=20)
    print("PASS: installed Start-menu shortcut opened exact candidate; desktop website-style workspace, actual native 800×480 compact switch, Room creator and close control verified")
finally:
    # Kill only this test's exact installed candidate executable on failure.
    for p in candidate_processes().values():
        p.kill()
        p.wait(timeout=15)
