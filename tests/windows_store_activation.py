"""Verify the installed MSIX launches as one Windows Start menu app, not an unpacked EXE."""
import ctypes
from ctypes import wintypes
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler, Request
import json

family, expected_full_name, expected_voice = sys.argv[1:4]
next_voice = sys.argv[4] if len(sys.argv) > 4 else None
user = ctypes.WinDLL("user32", use_last_error=True)
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
user.FindWindowW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
user.FindWindowW.restype = wintypes.HWND
user.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
user.ClientToScreen.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.POINT))
user.SendMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user.SendMessageW.restype = ctypes.c_ssize_t
user.GetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int)
user.GetWindowLongW.restype = ctypes.c_long
user.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel.OpenProcess.restype = wintypes.HANDLE
kernel.GetPackageFullName.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.UINT), wintypes.LPWSTR)
kernel.GetPackageFullName.restype = ctypes.c_long
kernel.CloseHandle.argtypes = (wintypes.HANDLE,)


def wait_for(fn, seconds=40):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = fn()
        if value:
            return value
        time.sleep(.2)
    raise AssertionError("Timed out waiting for installed app/PC helper")


def get_identity(hwnd):
    pid = wintypes.DWORD()
    assert user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    process = kernel.OpenProcess(0x1000, False, pid.value)
    assert process
    try:
        count = wintypes.UINT(0)
        assert kernel.GetPackageFullName(process, ctypes.byref(count), None) == 122
        name = ctypes.create_unicode_buffer(count.value)
        assert kernel.GetPackageFullName(process, ctypes.byref(count), name) == 0
        return name.value
    finally:
        kernel.CloseHandle(process)


subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{family}!Buddy"])
hwnd = wait_for(lambda: user.FindWindowW("BoerPanel", "BOER Buddy"))
try:
    assert get_identity(hwnd) == expected_full_name
    rect = wintypes.RECT()
    assert user.GetClientRect(hwnd, ctypes.byref(rect))
    assert (rect.right - rect.left, rect.bottom - rect.top) == (800, 480), rect
    style = user.GetWindowLongW(hwnd, -16)
    assert not style & (0x00C00000 | 0x00040000 | 0x00010000 | 0x00020000), "Window has system caption or resize/min/max"
    time.sleep(1)
    def hit(x, y):
        pt = wintypes.POINT(x, y)
        assert user.ClientToScreen(hwnd, ctypes.byref(pt))
        return user.SendMessageW(hwnd, 0x84, 0, ((pt.y & 0xffff) << 16) | (pt.x & 0xffff))
    assert hit(100, 25) == 2, "Brand header is not draggable"
    assert hit(340, 25) == 1, "Close button is not clickable"
    assert hit(754, 25) == 1, "Settings button is not clickable"
    print("PASS actual Start menu activation, package identity, frameless fixed 800x480 client and hit testing")
    # Music tab launches the sibling PC helper via the native application.
    time.sleep(1)
    point = (447 << 16) | 466
    user.PostMessageW(hwnd, 0x201, 1, point)
    time.sleep(.2)
    user.PostMessageW(hwnd, 0x202, 0, point)
    opener = build_opener(ProxyHandler({}))
    def ready():
        try:
            with opener.open("http://127.0.0.1:8768/pc/status", timeout=1) as response:
                return json.load(response).get("protocol") == 4
        except OSError:
            return False
    wait_for(ready, 60)
    with opener.open("http://127.0.0.1:8768/voice/preferences", timeout=10) as response:
        voices = json.load(response)
    assert voices["selected"] == expected_voice and len(voices["voices"]) == 7
    assert all(v["ready"] for v in voices["voices"])
    if next_voice:
        req = Request("http://127.0.0.1:8768/voice/preferences", data=json.dumps({"action":"select","voice":next_voice}).encode(), headers={"Content-Type":"application/json"})
        with opener.open(req, timeout=20) as response:
            assert json.load(response)["selected"] == next_voice
    with opener.open("http://127.0.0.1:8768/status", timeout=10) as response:
        status = json.load(response)
    assert 1600000000 <= status["clock_epoch"] <= 2145916800
    assert status["pc_activity"] in ("active", "idle", "unknown")
    from urllib.error import HTTPError
    try:
        opener.open("http://127.0.0.1:8768/avatar/skin?path=settings.json", timeout=5)
    except HTTPError as error:
        assert error.code == 404
    else:
        raise AssertionError("Unexpected arbitrary-file route")
    print(f"PASS installed app launches companion, detects all seven voices and selected {expected_voice}; panel clock and route boundary")
    # Native internal close button, not Alt+F4 or a frame control.
    point = (28 << 16) | 340
    user.PostMessageW(hwnd, 0x201, 1, point)
    time.sleep(.2)
    user.PostMessageW(hwnd, 0x202, 0, point)
    wait_for(lambda: not user.FindWindowW("BoerPanel", "BOER Buddy"), 20)
    print("PASS internal close button")
finally:
    if user.FindWindowW("BoerPanel", "BOER Buddy"):
        user.PostMessageW(hwnd, 0x10, 0, 0)
        wait_for(lambda: not user.FindWindowW("BoerPanel", "BOER Buddy"), 20)

def port_closed():
    try:
        with opener.open("http://127.0.0.1:8768/pc/status", timeout=.5):
            return False
    except OSError:
        return True
wait_for(port_closed, 20)
print("PASS helper stopped after closing Buddy")
