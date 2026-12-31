"""Windows runner: native app enumeration and real local synthetic display capture.

The generated test window contains only fixture pixels. No user desktop,
account, screenshot file, microphone, or remote model is accessed.
"""
import ctypes
from ctypes import wintypes
import os
import sys
from pathlib import Path
import time
import tkinter as tk

import psutil

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"companion"))
from pc_awareness import visible_windows, connected_displays, app_name
from screen_awareness import capture_display, active_display_bounds, encode_frame, WIDTH, HEIGHT

assert sys.platform=="win32"
user=ctypes.WinDLL("user32")
try:
    context=user.SetThreadDpiAwarenessContext
    context.argtypes=[ctypes.c_void_p];context.restype=ctypes.c_void_p
    context(ctypes.c_void_p(-4))
except AttributeError:
    pass
user.GetForegroundWindow.restype=wintypes.HWND
user.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
user.GetWindowThreadProcessId.restype=wintypes.DWORD

root=tk.Tk()
root.title("BOER synthetic awareness fixture - not a real document")
root.geometry("400x240+100+100")
root.configure(bg="#02f43b")
root.attributes("-topmost",True)
try:
    root.update();root.lift();root.focus_force();root.update()
    deadline=time.monotonic()+5
    while time.monotonic()<deadline:
        root.update()
        foreground=user.GetForegroundWindow()
        pid=wintypes.DWORD()
        user.GetWindowThreadProcessId(foreground,ctypes.byref(pid))
        if pid.value==os.getpid():break
        root.focus_force();time.sleep(.1)
    assert pid.value==os.getpid(),"Windows test window could not obtain foreground"
    name=app_name(psutil.Process(os.getpid()).name())[0]
    rows=visible_windows()
    assert rows and any(r["name"]==name and r["foreground"] for r in rows),rows
    assert "BOER synthetic awareness fixture" not in str(rows),"window title leaked"
    displays=connected_displays()
    assert displays and any(r["primary"] for r in displays),displays

    # A real ImageGrab call, check only our generated window's color.
    # Don't print or save screenshots or inspect unrelated fixture desktop pixels.
    point=(root.winfo_rootx()+100,root.winfo_rooty()+100)
    bounds=active_display_bounds()
    active=capture_display("active")
    try:
        x,y=point[0]-bounds[0],point[1]-bounds[1]
        assert 0<=x<active.width and 0<=y<active.height,(active.size,bounds)
        with active.convert("RGB") as rgb:
            r,g,b=rgb.getpixel((x,y))
        assert g>200 and r<70 and b<100,(r,g,b)
        preview,jpg=encode_frame(active)
        assert len(preview)==WIDTH*HEIGHT*2 and len(jpg)>0
    finally:active.close()
    primary=capture_display("primary");primary.close()
    combined=capture_display("all");combined.close()

    root.iconify();root.update();time.sleep(.3);root.update()
    rows=visible_windows()
    assert any(r["name"]==name and r["minimized"] for r in rows),"minimized app not discovered"
    print("PASS actual Windows foreground, privacy-safe metadata, display enumeration, active/primary/all capture and minimized-window state")
finally:
    root.destroy()
