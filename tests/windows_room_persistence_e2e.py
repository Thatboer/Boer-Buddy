"""Actual Windows UI save/reload regression, only in a disposable CI runner.

Uses synthetic room layouts and nonexistent fixture executable paths; never
launches those programs, touches accounts, or captures anything except a small
title band of the fixture app for navigation verification. Restores the
runner's previous settings files, if present.
"""
import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager

from PIL import ImageGrab

assert sys.platform=="win32" and os.environ.get("GITHUB_ACTIONS")=="true", "Run only on a disposable Windows CI profile"

user=ctypes.WinDLL("user32")
user.FindWindowW.argtypes=(wintypes.LPCWSTR,wintypes.LPCWSTR)
user.FindWindowW.restype=wintypes.HWND
user.GetWindowThreadProcessId.argtypes=(wintypes.HWND,ctypes.POINTER(wintypes.DWORD))
user.GetWindowThreadProcessId.restype=wintypes.DWORD
user.GetClientRect.argtypes=(wintypes.HWND,ctypes.POINTER(wintypes.RECT))
user.GetClientRect.restype=wintypes.BOOL
user.ClientToScreen.argtypes=(wintypes.HWND,ctypes.POINTER(wintypes.POINT))
user.ClientToScreen.restype=wintypes.BOOL
user.SetForegroundWindow.argtypes=(wintypes.HWND,)
user.SetForegroundWindow.restype=wintypes.BOOL
user.GetForegroundWindow.restype=wintypes.HWND
user.SetCursorPos.argtypes=(ctypes.c_int,ctypes.c_int)
user.SetCursorPos.restype=wintypes.BOOL
user.PostMessageW.argtypes=(wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM)
user.PostMessageW.restype=wintypes.BOOL
shell=ctypes.WinDLL("shell32")
shell.SHGetFolderPathW.argtypes=(wintypes.HWND,ctypes.c_int,wintypes.HANDLE,wintypes.DWORD,wintypes.LPWSTR)
shell.SHGetFolderPathW.restype=ctypes.c_long
folder=ctypes.create_unicode_buffer(260)
assert shell.SHGetFolderPathW(None,0x001c|0x8000,None,0,folder)==0
state=Path(folder.value)/"BOER-AI"
assert state.parent.resolve()==Path(os.environ["LOCALAPPDATA"]).resolve()
state.mkdir(exist_ok=True)
settings=state/"settings.json"
temporary=state/"settings.json.tmp"

def remove_fixture(path):
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()

def wait_for(fn,description,timeout=8):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        try:
            value=fn()
            if value:return value
        except (OSError,ValueError):
            pass
        time.sleep(.07)
    raise AssertionError(description)

def write_settings(doc):
    data=json.dumps(doc,separators=(",",":"),ensure_ascii=False).encode("utf-8")
    settings.write_bytes(data)
    return data

def current():
    return json.loads(settings.read_text(encoding="utf-8"))

@contextmanager
def launch(exe):
    assert not user.FindWindowW("BoerPanel",None), "Unexpected other app instance in runner"
    process=subprocess.Popen([str(exe),"--panel"],cwd=exe.parent)
    try:
        def find_own_window():
            assert process.poll() is None,"Fixture app exited"
            hwnd=user.FindWindowW("BoerPanel",None)
            if not hwnd:return None
            pid=wintypes.DWORD()
            user.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
            return hwnd if pid.value==process.pid else None
        hwnd=wait_for(find_own_window,"Fixture panel did not open",20)
        time.sleep(.6)
        user.SetForegroundWindow(hwnd)
        yield hwnd
    finally:
        if process.poll() is None:
            process.terminate()
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:process.kill();process.wait()
        wait_for(lambda:not user.FindWindowW("BoerPanel",None),"Fixture window did not close")

def client_coordinate(hwnd,x,y):
    r=wintypes.RECT()
    assert user.GetClientRect(hwnd,ctypes.byref(r))
    w,h=r.right,r.bottom
    scale=min(w/800,h/480)
    return int((w-800*scale)/2+x*scale),int((h-480*scale)/2+y*scale)

def screen_coordinate(hwnd,x,y):
    pt=wintypes.POINT(*client_coordinate(hwnd,x,y))
    assert user.ClientToScreen(hwnd,ctypes.byref(pt))
    return pt

def click(hwnd,x,y):
    cx,cy=client_coordinate(hwnd,x,y)
    pt=screen_coordinate(hwnd,x,y)
    user.SetForegroundWindow(hwnd)
    assert user.SetCursorPos(pt.x,pt.y)
    time.sleep(.08)
    pos=(cy<<16)|cx
    assert user.PostMessageW(hwnd,0x201,1,pos)
    time.sleep(.16)
    assert user.PostMessageW(hwnd,0x202,0,pos)
    time.sleep(.28)

def title_band(hwnd):
    user.SetForegroundWindow(hwnd)
    assert user.GetForegroundWindow()==hwnd, "Fixture panel not foreground"
    p1=screen_coordinate(hwnd,86,74);p2=screen_coordinate(hwnd,264,106)
    # Only our own static Room creator title band. No saved screenshots.
    with ImageGrab.grab(bbox=(p1.x,p1.y,p2.x,p2.y)) as image:
        return image.tobytes()

def room_screen(hwnd):
    # Exact real panel click sequence from Desktop > Settings > Display > Desk & clock > Room creator.
    for x,y in ((754,28),(220,350),(620,90),(200,389)):
        click(hwnd,x,y)

def obstacle_case(exe,expect_blocked):
    original={"demo":True,"voice":False,"saver":0,"roomSchema":1,
              "customRoom":False,"roomSlot":0,
              "rooms":[[0,0,[0,100,130,0,1]],[0,0],[0,0]]}
    before=write_settings(original)
    temporary.mkdir()
    try:
        with launch(exe) as hwnd:
            room_screen(hwnd)
            click(hwnd,684,219) # Add a draft item; save intentionally fails.
            title=title_band(hwnd)
            click(hwnd,722,91) # Apply & exit tries the same blocked temp path.
            assert settings.read_bytes()==before, "Blocked write changed original settings"
            stayed=title_band(hwnd)==title
            assert stayed==expect_blocked, (
                "Expected to remain in Room creator" if expect_blocked
                else "Old RC6 no longer reproduced the misleading exit")
            assert temporary.is_dir(),"Temporary-path obstacle was modified"
            temporary.rmdir()
            if expect_blocked:
                click(hwnd,722,91) # Retry same Apply; no navigation needed.
                result=wait_for(lambda:current() if current().get("customRoom") else None,
                                "Retry did not persist custom room")
                assert len(result["rooms"][0])==4,"Draft Add lost during failure"
                assert result["rooms"][0][2]==original["rooms"][0][2]
                assert result["rooms"][1:]==original["rooms"][1:]
                assert not temporary.exists(),"Temporary file left after save"
                print("PASS candidate: blocked write preserves prior bytes and room page; retry saves retained draft")
            else:
                print("REPRODUCED baseline: settings.json.tmp directory blocks save; original bytes unchanged but editor exits")
    finally:
        remove_fixture(temporary)

def full_fixture():
    paths=[]
    for i in range(8):
        prefix="C:\\" + "x\\"*110
        paths.append(prefix+chr(ord("a")+i)*(240-len(prefix)-4)+".exe")
    assert all(len(p)==240 for p in paths)
    return {"demo":True,"voice":False,"saver":0,"localVoice":False,"voiceSelectionExplicit":True,
            "roomSchema":1,"customRoom":False,"roomSlot":2,
            "rooms":[[5,5]+[[i,359,138,7,2] for i in range(10)] for _ in range(3)],
            "server":"https://example.invalid/"+"a"*165+"/v1",
            "companion":"http://example.invalid/"+"b"*169,
            "model":"x"*192,"ssid":"s"*32,"weatherCity":"w"*64,"wakeWord":"a"*32,
            "provider":"p"*32,"skinName":"M"*24,"deck":[12]*8,"deckApps":paths,
            "deckLabels":["l"*24]*8,"deckColors":[7]*8}
def full_case(exe):
    fixture=full_fixture()
    raw=write_settings(fixture)
    assert 4096<len(raw)<16*1024, f"Fixture needs >4096 bytes, got {len(raw)}"
    def verify(result):
        for k in ("roomSlot","rooms","server","companion","model","ssid","weatherCity","wakeWord",
                  "provider","skinName","deck","deckApps","deckLabels","deckColors"):
            assert result[k]==fixture[k],f"Lost fixture field {k} on save/reload"
        assert 4096<settings.stat().st_size<=16*1024
        assert not temporary.exists()
    with launch(exe) as hwnd:
        room_screen(hwnd)
        click(hwnd,722,91)
        result=wait_for(lambda:current() if current().get("customRoom") else None,
                        "Large settings document not applied")
        verify(result)
    with launch(exe) as hwnd:
        room_screen(hwnd)
        click(hwnd,591,91) # Toggle active room back to preview; save after restart.
        result=wait_for(lambda:current() if current().get("customRoom") is False else None,
                        "Large settings document not reloaded")
        verify(result)
    print(f"PASS actual Windows: {len(raw)}-byte input, {settings.stat().st_size}-byte saved document, all 30 items + 8 long executable paths and text survive restart")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--candidate",type=Path,required=True)
    parser.add_argument("--baseline",type=Path)
    args=parser.parse_args()
    candidate=args.candidate.resolve(strict=True)
    baseline=args.baseline.resolve(strict=True) if args.baseline else None
    with tempfile.TemporaryDirectory(prefix="BOER persistence fixture backup ",dir=state.parent) as backup:
        backup=Path(backup)
        for path in (settings,temporary):
            if path.exists():path.rename(backup/path.name)
        try:
            if baseline:obstacle_case(baseline,False)
            obstacle_case(candidate,True)
            full_case(candidate)
        finally:
            for path in (settings,temporary):
                remove_fixture(path)
                saved=backup/path.name
                if saved.exists():saved.rename(path)
