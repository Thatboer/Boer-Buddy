"""Verify the installed MSIX launches as one Windows Start menu app, not an unpacked EXE."""
import ctypes
from ctypes import wintypes
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler
import json

family, expected_full_name = sys.argv[1:3]
user = ctypes.WinDLL("user32", use_last_error=True)
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
user.FindWindowW.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR)
user.FindWindowW.restype = wintypes.HWND
user.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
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
    assert not style & (0x00040000 | 0x00010000), "Window can resize or maximize"
    print("PASS actual Start menu activation, package identity, and fixed 800x480 client")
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
    assert voices["selected"] == "pocket_alba" and len(voices["voices"]) == 7
    assert all(v["ready"] for v in voices["voices"])
    print("PASS installed app launches its PC companion and detects all bundled voices")
finally:
    user.PostMessageW(hwnd, 0x10, 0, 0)
    wait_for(lambda: not user.FindWindowW("BoerPanel", "BOER Buddy"), 20)
