"""Verify the packaged Windows apps against actual OS media sessions.
No music files or third-party credentials required. Runs on Windows only.
"""
import ctypes
from ctypes import wintypes
import concurrent.futures
import json
import pathlib
import queue
import subprocess
import struct
import sys
import time
import tkinter as tk
from urllib.request import Request, urlopen

import winrt.windows.foundation
import winrt.windows.foundation.collections
import winrt.windows.storage.streams
from winrt.runtime import init_apartment, ApartmentType
from winrt.windows.media import MediaPlaybackStatus, MediaPlaybackType, SystemMediaTransportControlsButton
from winrt.windows.media.interop import get_for_window

init_apartment(ApartmentType.SINGLE_THREADED)
root = tk.Tk()
root.title("BOER automated media fixture")
root.geometry("320x180")
root.update()
user32 = ctypes.windll.user32
user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
user32.GetAncestor.restype = wintypes.HWND
user32.FindWindowW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
user32.FindWindowW.restype = wintypes.HWND
user32.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
hwnd = user32.GetAncestor(root.winfo_id(), 2)
smtc = get_for_window(hwnd)
smtc.is_enabled = True
smtc.is_play_enabled = True
smtc.is_pause_enabled = True
smtc.is_next_enabled = True
smtc.is_previous_enabled = True
events = queue.Queue()
token = smtc.add_button_pressed(lambda sender, args: events.put(args.button))
index = 1
playing = True

def publish():
    updater = smtc.display_updater
    updater.type = MediaPlaybackType.MUSIC
    updater.music_properties.title = f"BOER Test Track {index}"
    updater.music_properties.artist = "BOER test artist"
    updater.update()
    smtc.playback_status = MediaPlaybackStatus.PLAYING if playing else MediaPlaybackStatus.PAUSED

def pump():
    global index, playing
    root.update()
    while not events.empty():
        button = events.get_nowait()
        print("OS media event:", button, flush=True)
        if button == SystemMediaTransportControlsButton.NEXT:
            index += 1
        elif button == SystemMediaTransportControlsButton.PREVIOUS:
            index -= 1
        elif button == SystemMediaTransportControlsButton.PLAY:
            playing = True
        elif button == SystemMediaTransportControlsButton.PAUSE:
            playing = False
        publish()

def wait_for(condition, timeout=25, message="Timed out"):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        pump()
        answer = condition()
        if answer:
            return answer
        time.sleep(.04)
    raise AssertionError(message)

def request(path, body=None):
    req = Request("http://127.0.0.1:8767" + path,
                  data=None if body is None else b"{}",
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=18) as response:
        return json.load(response)

def call(path, body=None):
    future = executor.submit(request, path, body)
    wait_for(future.done, 20, "HTTP request timed out")
    return future.result()

def find_track(track, expected):
    deadline = time.monotonic() + 40
    last = None
    while time.monotonic() < deadline:
        try:
            last = call("/media/status")
            print("Status:", last, flush=True)
            if last.get("track") == f"BOER Test Track {track}" and last.get("playing") == expected:
                assert last["media_ready"] and last["artist"] == "BOER test artist"
                return last
            if last.get("sources", 0) > 1 and not str(last.get("track", "")).startswith("BOER Test Track"):
                call("/media/source", {})
        except OSError as e:
            print("Waiting:", e, flush=True)
        until = time.monotonic() + .5
        while time.monotonic() < until:
            pump()
            time.sleep(.02)
    raise AssertionError(f"Expected track {track} playing={expected}. Last: {last}")

def settle(seconds=3.5):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        pump()
        time.sleep(.03)

def capture(name):
    # Capture the actual packaged simulator through its Windows client drawing path.
    rect = wintypes.RECT()
    assert user32.GetClientRect(panel, ctypes.byref(rect))
    w, h = rect.right, rect.bottom
    gdi = ctypes.windll.gdi32
    gdi.CreateCompatibleDC.argtypes = (wintypes.HDC,)
    gdi.CreateCompatibleDC.restype = wintypes.HDC
    gdi.CreateDIBSection.argtypes = (wintypes.HDC, ctypes.c_void_p, wintypes.UINT,
                                     ctypes.POINTER(ctypes.c_void_p), wintypes.HANDLE, wintypes.DWORD)
    gdi.CreateDIBSection.restype = wintypes.HBITMAP
    gdi.SelectObject.argtypes = (wintypes.HDC, wintypes.HANDLE)
    gdi.SelectObject.restype = wintypes.HANDLE
    gdi.DeleteObject.argtypes = (wintypes.HANDLE,)
    gdi.DeleteDC.argtypes = (wintypes.HDC,)
    user32.PrintWindow.argtypes = (wintypes.HWND, wintypes.HDC, wintypes.UINT)
    info = struct.pack("<IiiHHIIiiII", 40, w, -h, 1, 32, 0, w*h*4, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(info)
    data_ptr = ctypes.c_void_p()
    dc = gdi.CreateCompatibleDC(None)
    assert dc
    bmp = gdi.CreateDIBSection(dc, buf, 0, ctypes.byref(data_ptr), None, 0)
    assert bmp and data_ptr.value
    old = gdi.SelectObject(dc, bmp)
    try:
        assert user32.PrintWindow(panel, dc, 1), "client capture failed"
        raw = ctypes.string_at(data_ptr, w*h*4)
        assert len(set(raw[0::32])) > 12, "blank or invalid screenshot"
        out = pathlib.Path("windows-visuals")
        out.mkdir(exist_ok=True)
        (out / (name + ".bmp")).write_bytes(struct.pack("<2sIHHI", b"BM", 54+len(raw), 0, 0, 54) + info + raw)
        print("Captured:", name, w, h, flush=True)
    finally:
        gdi.SelectObject(dc, old)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(dc)

def click(x, y):
    rect = wintypes.RECT()
    assert user32.GetClientRect(panel, ctypes.byref(rect))
    w, h = rect.right, rect.bottom
    scale = min(w/800, h/480)
    x = int((w-800*scale)/2+x*scale)
    y = int((h-480*scale)/2+y*scale)
    point = (y << 16) | x
    assert user32.PostMessageW(panel, 0x201, 1, point)
    time.sleep(.16)
    assert user32.PostMessageW(panel, 0x202, 0, point)
    time.sleep(.2)

publish()
executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
sim = None
try:
    sim = subprocess.Popen([str(pathlib.Path(sys.argv[1]).resolve())])
    panel = wait_for(lambda: user32.FindWindowW("BoerPanel", None), message="Simulator window missing")
    time.sleep(1)
    capture("Desk")
    click(754, 28)
    settle(.4)
    capture("Settings")
    click(600, 166)
    settle(.4)
    capture("Avatars")
    click(300, 207)
    click(590, 375)
    settle(.5)
    capture("Yellow-Duck")
    click(549, 447)  # music tab must start its packaged companion
    initial = find_track(1, True)
    print("Actual media backend:", initial["backend"], flush=True)
    # The independent API may be ready before the simulator finishes its retry/poll.
    # First verify controls from the packaged service itself, then test the real buttons.
    for command, track, state in (("next", 2, True), ("previous", 1, True), ("toggle", 1, False), ("toggle", 1, True)):
        answer = call("/media/" + command, {})
        print("Direct media control:", command, answer, flush=True)
        assert answer.get("result") == "Command accepted", answer
        find_track(track, state)
    settle()
    capture("Music-Playing")
    click(603, 285)  # next
    find_track(2, True)
    settle()
    click(435, 285)  # previous
    find_track(1, True)
    settle()
    click(520, 285)  # pause
    find_track(1, False)
    settle()
    capture("Music-Paused")
    click(520, 285)  # resume
    find_track(1, True)
    for command in ("louder", "quieter"):
        state = call("/media/" + command, {})
        assert state.get("result") == "Windows volume key sent", state
    state = call("/media/source", {})
    assert state["media_ready"] and state["sources"] >= 1, state
    updater = smtc.display_updater
    long_title = "An exceptionally long track title with multiple words for the 800 by 480 display visual test"
    updater.music_properties.title = long_title
    updater.music_properties.artist = "Artist with a very long name and additional information for the display"
    updater.update()
    wait_for(lambda: call("/media/status").get("track") == long_title, 20, "long track metadata missing")
    settle(5)
    capture("Music-Long-Track")
    print("PASS: packaged simulator auto-started PC companion, real Windows media metadata, next/previous/pause/resume, volume dispatch and source selection.", flush=True)
finally:
    if sim is not None:
        subprocess.run(["taskkill", "/PID", str(sim.pid), "/T", "/F"], capture_output=True)
    # Only this CI process/fixture uses the helper exe.
    subprocess.run(["taskkill", "/IM", "BOER-PC.exe", "/T", "/F"], capture_output=True)
    smtc.remove_button_pressed(token)
    smtc.is_enabled = False
    root.destroy()
    executor.shutdown(wait=False, cancel_futures=True)
