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
u.SetWindowPos.argtypes = (W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT)
u.SetWindowPos.restype = W.BOOL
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

cfg=Path(os.environ["LOCALAPPDATA"])/"BOER-AI"/"settings.json"
prefs=cfg.with_name("desktop-view.ini")
def prefs_text():
    if not prefs.exists():return ""
    data=prefs.read_bytes()
    return data.decode("utf-16" if data.startswith(b"\xff\xfe") else "utf-8")
initial_view=prefs_text()
initial=json.loads(cfg.read_text()) if cfg.exists() else {}
initial_slot=initial.get("roomSlot",0)
initial_room=initial.get("rooms",[[0,0],[0,0],[0,0]])[initial_slot]
assert len(initial_room)<12,"Synthetic test room must have capacity"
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
    def click(x,y,physical=True):
        origin=W.POINT(0,0);assert u.ClientToScreen(hwnd,C.byref(origin))
        u.SetForegroundWindow(hwnd)
        if physical:assert u.SetCursorPos(origin.x+x,origin.y+y)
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
    if "Workspace=0" in initial_view and "Scale=85" in initial_view:
        # Second and third installed launch must really restore non-default view.
        wait_size((680,408))
        assert u.PostMessageW(hwnd,0x0100,0x78,0) # F9: restore workspace
        wait_size((850,533))
        assert u.PostMessageW(hwnd,0x0100,0x79,0);wait_size((700,439))
        assert u.PostMessageW(hwnd,0x0100,0x79,0)
    else:
        assert size() in ((800,480),(1000,628)),size()
        if size()==(800,480):assert u.PostMessageW(hwnd,0x0100,0x78,0)
    wait_size((1000,628))
    time.sleep(.5)
    raw,w,h=capture("RC7-Desktop-Workspace")
    def rgb(x,y):
        p=(y*w+x)*4;return tuple(raw[p:p+3][::-1])
    assert rgb(3,3)==(16,16,22),rgb(3,3)
    assert rgb(w-5,3)==(16,16,22),"Right edge must be fully rendered, not clipped"
    assert len(set(raw[0::32]))>15,"Native panel and chrome must contain actual content"
    # Real Windows editor keyboard + F2 and sidebar navigation. Only synthetic
    # unsent text; verify the actual framebuffer text region after each return.
    text="Keep my unsent draft"
    click(20+150,94+374)
    blank,bw,bh=capture("RC7-Draft-Blank")
    for char in text:assert u.PostMessageW(hwnd,0x0102,ord(char),0)
    time.sleep(.35)
    typed,tw,th=capture("RC7-Draft-Typed")
    def draft_region(frame,width):
        return b"".join(frame[(y*width+56)*4:(y*width+205)*4] for y in range(188,232))
    assert draft_region(typed,tw)!=draft_region(blank,bw),"Actual editor shows typed draft"
    assert u.PostMessageW(hwnd,0x0100,0x71,0) # F2
    time.sleep(.4)
    click(910,190);click(20+150,94+374)
    restored,rw,rh=capture("RC7-Draft-Restored")
    assert draft_region(restored,rw)==draft_region(typed,tw),"F2 preserves rendered unsent draft"
    click(910,190);click(20+150,94+374)
    restored,rw,rh=capture("RC7-Draft-Desk-Restored")
    assert draft_region(restored,rw)==draft_region(typed,tw),"Desk shortcut preserves rendered unsent draft"
    print("PASS: actual Windows F2 and Desk sidebar preserve synthetic unsent chat draft",flush=True)
    for char in text:assert u.PostMessageW(hwnd,0x0102,8,0)
    assert u.PostMessageW(hwnd,0x0102,27,0)
    time.sleep(.4)
    origin=W.POINT(0,0);assert u.ClientToScreen(hwnd,C.byref(origin))
    assert u.SendMessageW(hwnd,0x84,0,lp(origin.x+100,origin.y+28))==2,"Window header drag target"
    assert u.SendMessageW(hwnd,0x84,0,lp(origin.x+960,origin.y+28))==1,"Outer close hit"
    click(910,245) # actual Room creator shortcut, then ensure pixel content changed
    room,_,_=capture("RC7-Desktop-Room-Creator")
    assert room!=raw,"Room creator shortcut redraws the real underlying panel"
    click(910,190) # Desk
    # Native Display menu changes real output size, persists its local preference,
    # and re-fits safely to the monitor instead of changing Windows resolution.
    click(910,400)
    capture("RC7-Display-Settings")
    click(959,187) # 125%
    time.sleep(.4)
    assert "Scale=125" in prefs_text(),"Selected output size persisted"
    work=W.RECT();assert u.SystemParametersInfoW(0x30,0,C.byref(work),0)
    sw,sh=size();assert sw<=work.right-work.left and sh<=work.bottom-work.top
    assert sw>=1000 and sh>=628,"Larger preset should safely fit current CI work area"
    def viewport(w,h):
        vw=w;vh=w*628//1000
        if vh>h:vh=h;vw=h*1000//628
        return (w-vw)//2,(h-vh)//2,vw,vh
    def workspace_click(x,y,physical=True):
        a,b,c,d=viewport(*size())
        click(a+x*c//1000,b+y*d//628,physical)
    def verify_room_input(physical=True):
        before=json.loads(cfg.read_text()) if cfg.exists() else {}
        slot=before.get("roomSlot",0)
        layouts=before.get("rooms",[[0,0],[0,0],[0,0]])
        workspace_click(20+685,94+219,physical)
        after=json.loads(cfg.read_text())
        assert after["roomSlot"]==slot and after["rooms"][slot][:-1]==layouts[slot]
        assert len(after["rooms"][slot])==len(layouts[slot])+1,"Mapped Add must create exactly one native room object"
        # Reenter through both actual shortcuts while Undo is populated.
        assert u.PostMessageW(hwnd,0x0100,0x71,0);time.sleep(.3)
        workspace_click(910,245,physical)
        workspace_click(20+616,94+369,physical)
        assert json.loads(cfg.read_text())["rooms"]==layouts,"Mapped Undo must restore all room layouts"

    workspace_click(860,187) # return to 100%
    wait_size((1000,628))
    click(910,245) # Fit monitor
    time.sleep(.4)
    assert "Scale=0" in prefs_text()
    sw,sh=size();assert sw<=work.right-work.left and sh<=work.bottom-work.top
    assert u.PostMessageW(hwnd,0x0100,0x79,0) # Fit -> 100%
    wait_size((1000,628))
    click(910,299) # Fullscreen button through actual native Display menu
    screen=(u.GetSystemMetrics(0),u.GetSystemMetrics(1))
    wait_size(screen)
    full,fw,fh=capture("RC7-Fullscreen")
    vx,vy,vw,vh=viewport(fw,fh)
    if vx:assert full[(fh//2*fw)*4:(fh//2*fw)*4+3]==b"\0\0\0","Fullscreen left letterbox should be black"
    if vy:assert full[(fw//2)*4:(fw//2)*4+3]==b"\0\0\0","Fullscreen top letterbox should be black"
    workspace_click(910,420) # Back from display menu
    workspace_click(910,245) # real Room entry at fullscreen scale
    verify_room_input()
    capture("RC7-Fullscreen-Room")
    assert u.PostMessageW(hwnd,0x0100,0x1b,0) # Escape restores without canceling Room view
    assert u.PostMessageW(hwnd,0x0102,0x1b,0) # real TranslateMessage also sends WM_CHAR
    wait_size((1000,628))
    assert u.PostMessageW(hwnd,0x0100,0x7a,0);wait_size(screen) # F11 enters
    assert u.PostMessageW(hwnd,0x0100,0x7a,0);wait_size((1000,628)) # F11 restores
    click(910,190)
    # Windows renderer/input tests at synthetic 1080p / 1440p client surfaces.
    # No physical display mode changes; PrintWindow validates actual raster output.
    for ww,hh in ((1920,1080),(2560,1440)):
        assert u.SetWindowPos(hwnd,0,0,0,ww,hh,0x0002|0x0004)
        wait_size((ww,hh))
        large,_,_=capture(f"RC7-Desktop-{ww}x{hh}")
        a,b,c,d=viewport(ww,hh)
        pixel=(b+10)*ww+a+10
        assert tuple(large[pixel*4:pixel*4+3][::-1])==(16,16,22),"Scaled chrome retains correct letterboxed viewport"
        workspace_click(910,245,False);verify_room_input(False);workspace_click(910,190,False)
        print(f"PASS: actual {ww}x{hh} synthetic client framebuffer and mapped native shortcuts",flush=True)
    assert u.SetWindowPos(hwnd,0,0,0,1000,628,0x0002|0x0004)
    wait_size((1000,628))
    # User-accessible F10 sizes exercise the actual Windows scaled input surface.
    assert u.PostMessageW(hwnd,0x0100,0x79,0) # F10
    wait_size((850,533))
    scaled,w,h=capture("RC7-Scaled-Workspace")
    assert tuple(scaled[((w-5)+3*w)*4:((w-5)+3*w)*4+3][::-1])==(16,16,22)
    def scaled_click(x,y):click(x*w//1000,y*h//628)
    scaled_click(910,245)
    scaled_room,_,_=capture("RC7-Scaled-Room-Creator")
    assert scaled_room!=scaled
    # Native Add target is in panel-local coordinates, shifted by chrome offset.
    scaled_click(20+685,94+219)
    state=json.loads(cfg.read_text())
    room=state["rooms"][state["roomSlot"]]
    assert state["roomSlot"]==initial_slot
    assert room[:len(initial_room)]==initial_room,"Previously saved furniture must survive launch and real edit"
    assert len(room)==len(initial_room)+1,"Scaled Add must persist one actual furniture item"
    item=room[-1]
    capture("RC7-Scaled-Room-Selected")
    # Test actual drag through scaled window coordinates; the new object is a bed.
    gx=20+24+item[1]*7//5
    gy=94+122+(item[2]-15)*7//5
    dx=-56 if item[1]>300 else 56
    a,b=gx*w//1000,gy*h//628
    end=(gx+dx)*w//1000
    origin=W.POINT(0,0);assert u.ClientToScreen(hwnd,C.byref(origin))
    assert u.SetCursorPos(origin.x+a,origin.y+b)
    assert u.PostMessageW(hwnd,0x0201,1,lp(a,b));time.sleep(.15)
    for x in (a+(end-a)//2,end):
        assert u.SetCursorPos(origin.x+x,origin.y+b)
        assert u.PostMessageW(hwnd,0x0200,1,lp(x,b));time.sleep(.15)
    assert u.PostMessageW(hwnd,0x0202,0,lp(end,b));time.sleep(.4)
    moved=json.loads(cfg.read_text())["rooms"][state["roomSlot"]][-1]
    assert abs(moved[1]-item[1]-dx*5//7)<=3,"Scaled real drag preserves pointer mapping"
    assert abs(moved[2]-item[2])<=2,"Horizontal drag should not change vertical position"
    assert u.PostMessageW(hwnd,0x0100,0x71,0);time.sleep(.3)
    scaled_click(20+616,94+369)
    restored=json.loads(cfg.read_text())["rooms"][state["roomSlot"]]
    assert restored==room,"Undo restores exactly the saved pre-drag object layout"
    # Reset to normal size using the same keyboard user path.
    assert u.PostMessageW(hwnd,0x0100,0x79,0)
    wait_size((700,439))
    assert u.PostMessageW(hwnd,0x0100,0x79,0)
    wait_size((1000,628))
    click(910,190)
    click(910,442) # Compact view button
    wait_size((800,480))
    capture("RC7-Compact-Panel")
    origin=W.POINT(0,0);assert u.ClientToScreen(hwnd,C.byref(origin))
    assert u.SendMessageW(hwnd,0x84,0,lp(origin.x+100,origin.y+28))==2,"Compact header drag target"
    assert u.SendMessageW(hwnd,0x84,0,lp(origin.x+340,origin.y+28))==1,"Compact close target"
    assert u.PostMessageW(hwnd,0x0100,0x79,0) # compact 85% persists on relaunch
    wait_size((680,408))
    capture("RC7-Compact-Scaled")
    click(340*680//800,28*408//480)
    proc.wait(timeout=20)
    assert "Workspace=0" in prefs_text() and "Scale=85" in prefs_text(),"Compact and output size persist for next launch"
    print("PASS: installed Start-menu shortcut opened exact candidate; desktop website-style workspace, actual native 800×480 compact switch, Room creator and close control verified")
finally:
    # Kill only this test's exact installed candidate executable on failure.
    for p in candidate_processes().values():
        p.kill()
        p.wait(timeout=15)
