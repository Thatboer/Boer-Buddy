"""One-shot, read-only PC facts for explicit Buddy questions.

No screenshots, command lines, window/document titles in replies, file access,
history, cloud requests or control actions. Windows app names come from the
visible window's executable basename (and a small known-game catalogue).
"""
from __future__ import annotations

import asyncio
import ctypes
import sys
import unicodedata
from ctypes import wintypes
import psutil

INTENTS = frozenset(("media", "apps", "game", "foreground", "system", "overview"))
GAMES = {
    "minecraft.windows.exe": "Minecraft Bedrock",
    "fortniteclient-win64-shipping.exe": "Fortnite",
    "valorant-win64-shipping.exe": "VALORANT",
    "cs2.exe": "Counter-Strike 2",
    "r5apex.exe": "Apex Legends",
    "cod.exe": "Call of Duty",
    "rocketleague.exe": "Rocket League",
    "robloxplayerbeta.exe": "Roblox",
    "gta5.exe": "Grand Theft Auto V",
    "gta5_enhanced.exe": "Grand Theft Auto V Enhanced",
    "overwatch.exe": "Overwatch",
    "league of legends.exe": "League of Legends",
    "destiny2.exe": "Destiny 2",
    "helldivers2.exe": "Helldivers 2",
    "eldenring.exe": "Elden Ring",
    "terraria.exe": "Terraria",
    "stardew valley.exe": "Stardew Valley",
    "palworld-win64-shipping.exe": "Palworld",
}
APPS = {
    "boer-ai.exe": "BOER Buddy", "boer-pc.exe": "BOER Buddy",
    "boer-integrations.exe": "BOER Integrations", "boer-chatgpt.exe": "BOER ChatGPT",
    "chrome.exe": "Google Chrome", "msedge.exe": "Microsoft Edge",
    "firefox.exe": "Firefox", "brave.exe": "Brave", "explorer.exe": "File Explorer",
    "spotify.exe": "Spotify", "discord.exe": "Discord", "steam.exe": "Steam",
    "obs64.exe": "OBS Studio", "code.exe": "Visual Studio Code",
    "notepad.exe": "Notepad", "windowsterminal.exe": "Windows Terminal",
}

def safe_text(value, limit=120):
    if not isinstance(value, str):
        return ""
    return " ".join("".join(c if not unicodedata.category(c).startswith("C") else " " for c in value).split())[:limit]

def app_name(executable, minecraft=False):
    name = safe_text(executable, 100)
    key = name.casefold()
    game = GAMES.get(key, "")
    if key in ("java.exe", "javaw.exe") and minecraft:
        game = "Minecraft Java"
    return game or APPS.get(key) or (name[:-4] if key.endswith(".exe") else name), game

def visible_windows():
    """Get one snapshot of the current desktop; never retain a previous window."""
    if sys.platform != "win32":
        return None
    user = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    user.EnumWindows.restype = wintypes.BOOL
    user.GetForegroundWindow.restype = wintypes.HWND
    user.IsWindowVisible.argtypes = [wintypes.HWND]
    user.IsWindowVisible.restype = wintypes.BOOL
    user.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user.GetWindow.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.GetWindowThreadProcessId.restype = wintypes.DWORD
    user.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user.GetWindowTextLengthW.restype = ctypes.c_int
    user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.GetWindowTextW.restype = ctypes.c_int
    user.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user.GetClassNameW.restype = ctypes.c_int
    try:
        dwm = ctypes.WinDLL("dwmapi")
        dwm.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        dwm.DwmGetWindowAttribute.restype = ctypes.c_long
    except OSError:
        dwm = None
    foreground = user.GetForegroundWindow()
    result = []
    inspected = 0
    excluded = {"shell_traywnd", "shell_secondarytraywnd", "progman", "workerw", "dv2controlhost"}
    @callback_type
    def visit(hwnd, _):
        nonlocal inspected
        inspected += 1
        if inspected > 1024 or len(result) >= 60:
            return False
        try:
            if not user.IsWindowVisible(hwnd) or (user.GetWindow(hwnd, 4) and hwnd != foreground):
                return True
            clazz = ctypes.create_unicode_buffer(128)
            user.GetClassNameW(hwnd, clazz, len(clazz))
            if clazz.value.casefold() in excluded or not user.GetWindowTextLengthW(hwnd):
                return True
            if dwm:
                cloaked = wintypes.DWORD()
                if dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0 and cloaked.value:
                    return True
            pid = wintypes.DWORD()
            if not user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) or not pid.value:
                return True
            executable = psutil.Process(pid.value).name()
            minecraft = False
            if executable.casefold() in ("java.exe", "javaw.exe"):
                # Check only a known game marker and discard the title immediately.
                title = ctypes.create_unicode_buffer(256)
                user.GetWindowTextW(hwnd, title, len(title))
                minecraft = "minecraft" in title.value.casefold()
            name, game = app_name(executable, minecraft)
            if name:
                result.append({"name": name, "game": game, "foreground": hwnd == foreground})
        except (psutil.Error, OSError, ValueError):
            pass
        return True
    user.EnumWindows(visit, 0)
    return result

async def windows_media_facts():
    import winrt.windows.foundation
    import winrt.windows.foundation.collections
    import winrt.windows.media
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
    )
    manager = await Manager.request_async()
    sessions = list(manager.get_sessions() or [])[:15]
    rows = []
    for session in sessions:
        try:
            info = session.get_playback_info()
            playing = bool(info and info.playback_status == Status.PLAYING)
            props = await asyncio.wait_for(session.try_get_media_properties_async(), 0.6)
            if props:
                rows.append({"playing": playing, "track": safe_text(props.title), "artist": safe_text(props.artist)})
        except Exception:
            # Do not let a stale player hide metadata from the other sessions.
            continue
    return rows if rows or not sessions else None

def get_media_facts(service):
    if sys.platform == "win32":
        try:
            rows = asyncio.run(asyncio.wait_for(windows_media_facts(), 4))
            if rows is not None:
                return rows
        except Exception:
            pass
    # Non-Windows/VLC or Windows projection failure: original read-only status.
    # Nonblocking lock prevents a pending media action delaying a user question.
    if not service.media_lock.acquire(timeout=0.25):
        return None
    try:
        if sys.platform == "win32" and not service.media.port:
            native = service.media.native_media
            if native is not None:
                state = native.request("", "")
                if not state.get("available"):
                    return None
            else:
                state = service.media.windows_media("")
        else:
            state = service.media.status()
        if state.get("media_ready") is False or state.get("track") in ("No player", "Windows media keys", "Player offline"):
            return None
        if not state.get("track") or state.get("track") == "Nothing playing":
            return []
        return [state]
    except Exception:
        return None
    finally:
        service.media_lock.release()

def media_answer(rows):
    if rows is None:
        return "I couldn't read media metadata from your PC right now."
    active = [r for r in rows if r.get("playing") and r.get("track")]
    if not active:
        paused = [r for r in rows if r.get("track")]
        if not paused:
            return "Windows isn't reporting any currently playing media."
        r = paused[0]
        return "Nothing is reported as playing. The available media is " + song_name(r) + "."
    names = list(dict.fromkeys(song_name(r) for r in active))
    return "Currently playing: " + "; ".join(names[:5]) + "."

def song_name(row):
    title = safe_text(row.get("track")) or "Untitled media"
    artist = safe_text(row.get("artist"))
    return title + (" by " + artist if artist else "")

def windows_answer(rows, intent):
    if rows is None:
        return "I couldn't inspect open applications on this PC."
    names = list(dict.fromkeys(r["name"] for r in rows))
    foreground = next((r for r in rows if r["foreground"]), None)
    other = next((r for r in rows if r["name"] != "BOER Buddy" and not r["foreground"]), None)
    games = list(dict.fromkeys(r["game"] for r in rows if r["game"]))
    if intent == "apps":
        return ("Open application windows: " + ", ".join(names[:30]) + (" (more windows not listed)." if len(names) > 30 else ".")) if names else "I couldn't identify any visible application windows."
    if intent == "game":
        if foreground and foreground["game"]:
            return foreground["game"] + " is the active game."
        if games:
            return "Open game windows: " + ", ".join(games[:10]) + ". " + ("BOER Buddy is currently focused." if foreground and foreground["name"] == "BOER Buddy" else "I can't confirm which you're actively playing.")
        return "I couldn't identify an open game." + (" Active app: " + foreground["name"] + "." if foreground else "") + (" Other visible app: " + other["name"] + "." if foreground and foreground["name"] == "BOER Buddy" and other else "")
    if foreground:
        answer = foreground["name"] + " is currently focused."
        if foreground["name"] == "BOER Buddy" and other:
            answer += " Another visible app is " + other["name"] + "."
        return answer
    return "I couldn't identify the currently focused app."

def system_answer(service):
    try:
        m = service.metrics(include_activity=True)
        text = f"CPU: {m['cpu']}%, RAM: {m['memory']}%, disk used: {m['disk']}%."
        activity = m.get("pc_activity")
        if activity in ("active", "idle"):
            text += " PC input status: " + activity + "."
        try:
            battery = psutil.sensors_battery()
        except (OSError, NotImplementedError):
            battery = None
        if battery is not None:
            text += f" Battery: {round(battery.percent)}%" + (" (plugged in)." if battery.power_plugged else ".")
        return text
    except Exception:
        return "I couldn't read current PC resource usage."

def answer(service, intent):
    if intent not in INTENTS:
        raise KeyError("Invalid PC awareness request")
    if intent == "media":
        return media_answer(get_media_facts(service))
    if intent == "system":
        return system_answer(service)
    try:
        rows = visible_windows()
    except Exception:
        rows = None
    if intent != "overview":
        return windows_answer(rows, intent)
    return " ".join((windows_answer(rows, "foreground"), windows_answer(rows, "game"),
                     windows_answer(rows, "apps"), media_answer(get_media_facts(service)), system_answer(service)))
