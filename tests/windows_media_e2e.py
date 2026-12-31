"""Verify the packaged Windows apps against actual OS media sessions.
No music files or third-party credentials required. Runs on Windows only.
"""
import ctypes
import asyncio
import hashlib
import io
from ctypes import wintypes
import concurrent.futures
import json
import os
import pathlib
import queue
import socket
import subprocess
import struct
import sys
import time
import tkinter as tk
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import winrt.windows.foundation
import winrt.windows.foundation.collections
import winrt.windows.storage.streams
from winrt.runtime import init_apartment, ApartmentType
from winrt.windows.media import MediaPlaybackStatus, MediaPlaybackType, SystemMediaTransportControlsButton
from winrt.windows.media.interop import get_for_window
from winrt.windows.storage.streams import InMemoryRandomAccessStream, RandomAccessStreamReference
from PIL import Image, ImageDraw
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "companion"))
from artwork import panel_artwork, BYTE_COUNT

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
user32.SetWindowPos.argtypes=(wintypes.HWND,wintypes.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wintypes.UINT)
user32.SetWindowPos.restype=wintypes.BOOL
user32.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user32.PostMessageW.restype = wintypes.BOOL
user32.ClientToScreen.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.POINT))
user32.ClientToScreen.restype = wintypes.BOOL
user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
user32.SetCursorPos.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)
user32.GetCursorPos.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
user32.SetForegroundWindow.restype = wintypes.BOOL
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

# Original synthetic artwork, unlike a commercial album cover. The central pixel differs on
# each track and must actually appear on the real packaged window.
art_refs = []
art_streams = []
art_hashes = []
art_pixels = []
async def create_art():
    for color in ((255, 32, 16), (16, 64, 255)):
        img = Image.new("RGB", (220, 220), color)
        draw = ImageDraw.Draw(img)
        draw.rectangle((8, 8, 211, 211), outline=(255, 255, 255), width=4)
        draw.rectangle((25, 25, 195, 65), fill=(30, 15, 60))
        draw.text((35, 38), "BOER TEST ART", fill=(255, 255, 255))
        bio = io.BytesIO()
        img.save(bio, format="PNG")
        data = bio.getvalue()
        pixels = panel_artwork(data)
        art_pixels.append(pixels)
        art_hashes.append(hashlib.sha256(pixels).hexdigest())
        stream = InMemoryRandomAccessStream()
        assert await stream.write_async(data) == len(data)
        stream.seek(0)
        ref = RandomAccessStreamReference.create_from_stream(stream)
        art_streams.append(stream)
        art_refs.append(ref)
asyncio.run(create_art())

def publish():
    updater = smtc.display_updater
    updater.type = MediaPlaybackType.MUSIC
    updater.music_properties.title = f"BOER Test Track {index}"
    updater.music_properties.artist = "BOER test artist"
    updater.thumbnail = art_refs[(index-1) % len(art_refs)]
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
    req = Request("http://127.0.0.1:8768" + path,
                  data=None if body is None else json.dumps(body).encode("utf-8"),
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
        return raw, w, h
    finally:
        gdi.SelectObject(dc, old)
        gdi.DeleteObject(bmp)
        gdi.DeleteDC(dc)

def verify_artwork(track, name):
    expected = art_hashes[(track-1) % len(art_hashes)]
    wait_for(lambda: call("/media/status").get("artwork_id") == expected, 25,
             f"Track {track} missing native thumbnail")
    with urlopen("http://127.0.0.1:8768/media/artwork/" + expected, timeout=8) as response:
        data = response.read()
        assert response.headers.get_content_type() == "application/octet-stream"
        assert len(data) == BYTE_COUNT and hashlib.sha256(data).hexdigest() == expected
    settle(3)
    raw, w, h = capture(name)
    # Artwork center: cover is at (47,154) and exactly 220x220. RGB565 conversion is expected.
    px = int(156*w/800)
    py = int(255*h/480)
    b, g, r, _ = raw[(py*w+px)*4:(py*w+px)*4+4]
    assert (r > 200 and b < 50) if track == 1 else (b > 200 and r < 50), (r,g,b)
    print("Real artwork pixels verified for track", track, (r,g,b), flush=True)

def click(x, y):
    rect = wintypes.RECT()
    assert user32.GetClientRect(panel, ctypes.byref(rect))
    w, h = rect.right, rect.bottom
    scale = min(w/800, h/480)
    x = int((w-800*scale)/2+x*scale)
    y = int((h-480*scale)/2+y*scale)
    # Match the real desktop cursor to the synthetic client-coordinate event.
    # SetCapture can generate WM_MOUSEMOVE at the physical cursor during a
    # posted click; without moving it first, LVGL sees an unrelated drag/tap.
    cursor = wintypes.POINT(x, y)
    assert user32.ClientToScreen(panel, ctypes.byref(cursor))
    user32.SetForegroundWindow(panel)
    assert user32.SetCursorPos(cursor.x, cursor.y), "Unable to position CI pointer"
    time.sleep(.08)
    actual = wintypes.POINT()
    assert user32.GetCursorPos(ctypes.byref(actual))
    assert (actual.x, actual.y) == (cursor.x, cursor.y), "CI pointer moved unexpectedly"
    point = (y << 16) | x
    assert user32.PostMessageW(panel, 0x201, 1, point)
    time.sleep(.16)
    assert user32.PostMessageW(panel, 0x202, 0, point)
    time.sleep(.2)

publish()
executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
sim = None
try:
    sim = subprocess.Popen([str(pathlib.Path(sys.argv[1]).resolve()),"--panel"])
    panel = wait_for(lambda: user32.FindWindowW("BoerPanel", None), message="Simulator window missing")
    def first_frame():
        assert sim.poll() is None, "Simulator exited before rendering its first frame"
        try:
            return capture("Desk")
        except AssertionError as exc:
            if str(exc) not in ("blank or invalid screenshot", "client capture failed"):
                raise
            return None
    wait_for(first_frame, 20, "Simulator did not render a valid first frame")
    click(754, 28)
    settle(.4)
    capture("Settings")
    click(600, 166)
    settle(.4)
    capture("Avatars")
    click(300, 207)
    def duck_saved():
        try:
            saved = pathlib.Path(os.environ["LOCALAPPDATA"]) / "BOER-AI" / "settings.json"
            return json.loads(saved.read_text(encoding="utf-8")).get("character") == 1
        except (OSError, ValueError, KeyError):
            return False
    wait_for(duck_saved, 5, "Yellow Duck selection was not saved; check Windows input navigation")
    click(590, 375)
    settle(.5)
    capture("Yellow-Duck")
    click(466, 447)  # music tab must start its packaged companion
    settle(.4)
    capture("Music-Entry")
    initial = find_track(1, True)
    print("Actual media backend:", initial["backend"], flush=True)
    facts=call("/pc/awareness",{"intent":"media"})["answer"]
    assert "BOER Test Track 1" in facts and "BOER test artist" in facts, facts
    apps=call("/pc/awareness",{"intent":"apps"})["answer"]
    assert "BOER Buddy" in apps, apps
    assert "CPU:" in call("/pc/awareness",{"intent":"system"})["answer"]
    print("PASS: actual packaged PC awareness: live metadata, visible applications and resource usage",flush=True)
    click(196,447)  # Chat tab, then the actual compose field
    click(280,375)
    for char in "What am I listening to now?":
        assert user32.PostMessageW(panel,0x0102,ord(char),0)
    settle(.3)
    capture("PC-Awareness-Question")
    click(685,39)
    settle(6)
    capture("PC-Awareness-Chat")
    click(466,447)
    settle(.5)

    voice = call("/voice/status")
    assert voice["backend"]=="windows" and voice["voice_protocol"]==3 and not voice["wake_ready"], voice
    assert voice["voice_ready"] or voice.get("voice_error"), voice
    print("Packaged Windows voice readiness:",voice,flush=True)
    # Exercise the actual packaged capture route, not just the readiness GET.
    # Hosted Windows runners may have no recording device or speech language.
    # That is a supported diagnostic, not a missing/404 voice helper.
    try:
        opened=call("/voice/start",{})
    except HTTPError as error:
        assert error.code==503,error.code
        detail=json.load(error).get("error","")
        assert detail and "Unavailable route" not in detail,detail
        print("Packaged microphone unavailable on CI host:",detail,flush=True)
    else:
        assert opened.get("recording") is True,opened
        try:
            result=call("/voice/stop",{})
            assert isinstance(result.get("text"),str),result
            print("Packaged microphone capture/release succeeded",flush=True)
        except HTTPError as error:
            assert error.code==503 and json.load(error).get("error"),error.code
            print("Packaged capture released; CI speech language unavailable",flush=True)
    # The independent API may be ready before the simulator finishes its retry/poll.
    # First verify controls from the packaged service itself, then test the real buttons.
    if "--require-rust" in sys.argv:
        core = call("/pc/status").get("native_core", {})
        assert core.get("metrics") is True and core.get("media") is True, "Packaged Rust media/metrics not active"
    for command, track, state in (("next", 2, True), ("previous", 1, True), ("toggle", 1, False), ("toggle", 1, True)):
        answer = call("/media/" + command, {})
        print("Direct media control:", command, answer, flush=True)
        assert answer.get("result") == "Command accepted", answer
        find_track(track, state)
    settle()
    verify_artwork(1, "Music-Playing")
    click(620,267)  # next
    find_track(2, True)
    verify_artwork(2, "Music-Next-Artwork")
    settle()
    click(386,267)  # previous
    find_track(1, True)
    settle()
    click(522,267)  # pause
    find_track(1, False)
    assert "Nothing is reported as playing" in call("/pc/awareness",{"intent":"media"})["answer"]
    settle()
    capture("Music-Paused")
    click(522,267)  # resume
    find_track(1, True)
    for command in ("louder", "quieter"):
        before = call("/media/status")
        state = call("/media/" + command, {"source":before.get("source","")})
        assert "Windows volume key" not in state.get("result",""),state
        if before.get("app_volume") is None:
            assert state.get("app_volume") is None and state["result"]=="App volume unavailable",state
        else:
            expect=max(0,min(100,before["app_volume"]+(5 if command=="louder" else -5)))
            assert state["app_volume"]==expect,state
    # A mismatched source cannot change the selected player's volume.
    before=call("/media/status")
    state=call("/media/louder", {"source":"unrelated.exe"})
    assert state["result"]=="Player changed; try again" and state.get("app_volume")==before.get("app_volume"),state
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
    updater.clear_all()
    updater.type = MediaPlaybackType.MUSIC
    updater.music_properties.title = "No artwork track"
    updater.music_properties.artist = "BOER test artist"
    updater.update()
    wait_for(lambda: (lambda state: state.get("track") == "No artwork track" and not state.get("artwork_id"))(call("/media/status")),
             25, "stale artwork was not cleared")
    settle(4)
    raw, w, h = capture("Music-No-Artwork")
    x,y=int(156*w/800),int(255*h/480)
    b,g,r,_=raw[(y*w+x)*4:(y*w+x)*4+4]
    assert not (r > 200 and b < 50), "stale red album art still visible"
    # Repaint/resize stress: Win32 client capture validates a complete non-black frame repeatedly.
    outer=wintypes.RECT();assert user32.GetWindowRect(panel,ctypes.byref(outer))
    initial=(outer.right-outer.left,outer.bottom-outer.top)
    for width,height in ((1060,680),(670,450),(820,530),(1000,610)):
        assert user32.SetWindowPos(panel,0,0,0,width,height,0x0002|0x0004)
        settle(.15)
        raw,w,h=capture("Resize-"+str(width))
        # Most of the client must be rendered; letterbox bars are intentionally black.
        assert sum(1 for i in range(0,len(raw),128) if max(raw[i:i+3])>10)>len(raw)//128*.40
    assert user32.SetWindowPos(panel,0,0,0,*initial,0x0002|0x0004)
    settle(.4)
    print("PASS: packaged simulator auto-started PC companion, real Windows media metadata, next/previous/pause/resume, volume dispatch and source selection.", flush=True)
    click(730,447);settle(.5);capture("Quick-Deck")
    click(650,90);settle(.3);click(99,180);settle(.3);capture("Deck-Assign")
    click(390,348);settle(.3);click(650,90)
    click(330,447);settle(.4)
    click(656,281);click(535,281);click(415,281);settle(.3);capture("Focus-Additions")
    click(682,31);settle(.4);capture("Screensaver");click(400,240);settle(.3)
    click(754,28);settle(.3);click(620,90);settle(.3);capture("Theme-Choices")
    click(305,180);settle(.3);capture("Blue-Theme")
    click(100,180);settle(.3)
    click(754, 28)
    settle(.4)
    click(220, 260)
    settle(.5)
    capture("Voice-Settings")
    click(622, 27)
    settle(.4)
    capture("Windows-Network")
    click(196,445);settle(.4);click(365,91);settle(.4);capture("Screen-Preview-Consent")
    # Never capture or send the CI desktop to a model. Check the explicit review UI only.
    # Exercise the actual Windows close control, rather than injecting WM_CLOSE.
    # Its full click target is preserved despite the smaller visible glyph.
    capture("Close-Control")
    click(340, 28)
    wait_for(lambda: sim.poll() is not None, 25, "Simulator close control failed")
    def helper_gone():
        try:
            with socket.create_connection(("127.0.0.1",8768),timeout=.5):
                return False
        except OSError:
            return True
    wait_for(helper_gone, 12, "PC helper survived simulator shutdown")
    print("PASS: helper shuts down with simulator",flush=True)
    # A fresh process can start its own helper on the freed port.
    sim = subprocess.Popen([str(pathlib.Path(sys.argv[1]).resolve()),"--panel"])
    panel = wait_for(lambda: user32.FindWindowW("BoerPanel", None), message="Restarted simulator window missing")
    settle(.5)
    click(466,447)
    def restarted():
        try: return call("/voice/status").get("backend")=="windows"
        except OSError: return False
    wait_for(restarted,30,"Restarted PC helper did not connect")
    print("PASS: simulator reconnects after restart",flush=True)
finally:
    if sim is not None:
        subprocess.run(["taskkill", "/PID", str(sim.pid), "/T", "/F"], capture_output=True)
    # Only this CI process/fixture uses the helper exe.
    subprocess.run(["taskkill", "/IM", "BOER-PC.exe", "/T", "/F"], capture_output=True)
    smtc.remove_button_pressed(token)
    smtc.is_enabled = False
    root.destroy()
    executor.shutdown(wait=False, cancel_futures=True)
