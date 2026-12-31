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

INTENTS = frozenset(("media", "apps", "background", "game", "foreground", "system", "overview", "displays"))
GAMES = {
    "minecraft.windows.exe": "Minecraft Bedrock",
    "fortniteclient-win64-shipping.exe": "Fortnite",
    "valorant-win64-shipping.exe": "VALORANT",
    "cs2.exe": "Counter-Strike 2",
    "r5apex.exe": "Apex Legends",
    "cod.exe": "Call of Duty",
    "cod22.exe": "Call of Duty",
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
    "overwatch2.exe": "Overwatch 2",
    "csgo.exe": "Counter-Strike",
    "rdr2.exe": "Red Dead Redemption 2",
    "forzahorizon5.exe": "Forza Horizon 5",
    "forzahorizon4.exe": "Forza Horizon 4",
    "seaofthieves.exe": "Sea of Thieves",
    "rainbowsix.exe": "Rainbow Six Siege",
    "rainbowsix_vulkan.exe": "Rainbow Six Siege",
    "tslgame.exe": "PUBG: Battlegrounds",
    "deadbydaylight-win64-shipping.exe": "Dead by Daylight",
    "dota2.exe": "Dota 2",
    "bf2042.exe": "Battlefield 2042",
    "halo infinite.exe": "Halo Infinite",
    "haloinfinite.exe": "Halo Infinite",
    "thefinals.exe": "THE FINALS",
    "geometrydash.exe": "Geometry Dash",
    "among us.exe": "Among Us",
    "lethal company.exe": "Lethal Company",
    "skyrimse.exe": "Skyrim Special Edition",
    "cyberpunk2077.exe": "Cyberpunk 2077",
    "balatro.exe": "Balatro",
    "hades.exe": "Hades",
    "hades2.exe": "Hades II",
}
APPS = {
    "boer-ai.exe": "BOER Buddy", "boer-pc.exe": "BOER Buddy",
    "boer-integrations.exe": "BOER Integrations", "boer-chatgpt.exe": "BOER ChatGPT",
    "chrome.exe": "Google Chrome", "msedge.exe": "Microsoft Edge",
    "firefox.exe": "Firefox", "brave.exe": "Brave", "explorer.exe": "File Explorer",
    "spotify.exe": "Spotify", "discord.exe": "Discord", "steam.exe": "Steam",
    "obs64.exe": "OBS Studio", "code.exe": "Visual Studio Code",
    "notepad.exe": "Notepad", "windowsterminal.exe": "Windows Terminal",
    "ms-teams.exe": "Microsoft Teams", "teams.exe": "Microsoft Teams",
    "excel.exe": "Microsoft Excel", "winword.exe": "Microsoft Word",
    "powerpnt.exe": "Microsoft PowerPoint", "outlook.exe": "Microsoft Outlook",
    "olk.exe": "Microsoft Outlook", "vlc.exe": "VLC media player",
    "devenv.exe": "Visual Studio", "obs32.exe": "OBS Studio",
    "xboxpcapp.exe": "Xbox app", "minecraftlauncher.exe": "Minecraft Launcher",
    "applicationframehost.exe": "Windows app",
    "chatgpt.exe": "ChatGPT", "claude.exe": "Claude", "notepad++.exe": "Notepad++",
    "signal.exe": "Signal", "telegram.exe": "Telegram", "whatsapp.exe": "WhatsApp",
    "opera.exe": "Opera", "vivaldi.exe": "Vivaldi", "arc.exe": "Arc",
    "microsoft.media.player.exe": "Media Player",
    "snippingtool.exe": "Snipping Tool", "calculatorapp.exe": "Calculator",
    "systemsettings.exe": "Windows Settings", "photos.exe": "Microsoft Photos",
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

class _DisplayInfo(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                ("work", wintypes.RECT), ("flags", wintypes.DWORD),
                ("device", wintypes.WCHAR * 32)]


def _monitor_api(user):
    user.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user.MonitorFromWindow.restype = wintypes.HANDLE
    user.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_DisplayInfo)]
    user.GetMonitorInfoW.restype = wintypes.BOOL


def _monitor_info(user, monitor):
    info = _DisplayInfo()
    info.size = ctypes.sizeof(info)
    if not monitor or not user.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    import re
    match = re.search(r"DISPLAY(\d+)$", info.device, re.I)
    return {"number": int(match.group(1)) if match else 0,
            "width": info.monitor.right - info.monitor.left,
            "height": info.monitor.bottom - info.monitor.top,
            "primary": bool(info.flags & 1)}


def connected_displays():
    """Read monitor dimensions on demand, without taking a screenshot."""
    if sys.platform != "win32":
        return None
    user = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE,
                                       wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)
    user.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                         callback_type, wintypes.LPARAM]
    user.EnumDisplayMonitors.restype = wintypes.BOOL
    _monitor_api(user)
    rows = []
    @callback_type
    def visit(monitor, _dc, _rect, _data):
        row = _monitor_info(user, monitor)
        if row:
            rows.append(row)
        return len(rows) < 16
    # Thread-local DPI awareness keeps dimensions physical, not scaled
    # logical coordinates; leave the caller's DPI state untouched.
    setter=getattr(user,"SetThreadDpiAwarenessContext",None)
    old=None
    try:
        if setter:
            setter.argtypes=[ctypes.c_void_p];setter.restype=ctypes.c_void_p
            old=setter(ctypes.c_void_p(-4))
        result = user.EnumDisplayMonitors(None, None, visit, 0)
    finally:
        if setter and old: setter(old)
    return sorted(rows, key=lambda row: row["number"]) if rows or result else None


def display_answer(rows):
    if rows is None:
        return "I couldn't read the Windows display layout."
    if not rows:
        return "Windows isn't reporting connected displays."
    labels = [f'Display {r["number"] or i+1}: {r["width"]} x {r["height"]}' +
              (" (primary)" if r["primary"] else "") for i, r in enumerate(rows[:16])]
    return f"Connected displays: {len(rows)}. " + "; ".join(labels) + "."


def visible_windows(native_lookup=None):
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
    user.IsIconic.argtypes = [wintypes.HWND]
    user.IsIconic.restype = wintypes.BOOL
    user.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user.GetWindowLongW.restype = ctypes.c_long
    _monitor_api(user)
    user.EnumChildWindows.argtypes = [wintypes.HWND, callback_type, wintypes.LPARAM]
    user.EnumChildWindows.restype = wintypes.BOOL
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
    seen = set()
    names_by_pid = {}
    def process_name(pid):
        if pid in names_by_pid:
            return names_by_pid[pid]
        try:
            name = native_lookup(pid) if native_lookup is not None else None
        except Exception:
            name = None
        if not name:
            name = psutil.Process(pid).name()
        if len(names_by_pid) < 1024:
            names_by_pid[pid] = name
        return name
    excluded = {"shell_traywnd", "shell_secondarytraywnd", "progman", "workerw", "dv2controlhost"}
    @callback_type
    def visit(hwnd, _):
        nonlocal inspected
        if hwnd in seen:
            return True
        seen.add(hwnd)
        inspected += 1
        if inspected > 1024 or len(result) >= 60:
            return False
        try:
            if not user.IsWindowVisible(hwnd) or (user.GetWindow(hwnd, 4) and hwnd != foreground):
                return True
            clazz = ctypes.create_unicode_buffer(128)
            user.GetClassNameW(hwnd, clazz, len(clazz))
            # Tool palettes are not independent open applications. Keep the
            # focused one identifiable, but skip other tool windows.
            if clazz.value.casefold() in excluded or (hwnd!=foreground and user.GetWindowLongW(hwnd,-20)&0x80):
                return True
            titled = bool(user.GetWindowTextLengthW(hwnd))
            if dwm:
                cloaked = wintypes.DWORD()
                if dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0 and cloaked.value:
                    return True
            pid = wintypes.DWORD()
            if not user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) or not pid.value:
                return True
            executable = process_name(pid.value)
            # UWP windows can be hosted in ApplicationFrameHost; inspect
            # child window process names only, not titles or contents.
            if executable.casefold() == "applicationframehost.exe":
                candidates = []
                @callback_type
                def child(child_hwnd, _data):
                    try:
                        child_pid = wintypes.DWORD()
                        user.GetWindowThreadProcessId(child_hwnd, ctypes.byref(child_pid))
                        if child_pid.value and child_pid.value != pid.value and user.IsWindowVisible(child_hwnd):
                            child_name = process_name(child_pid.value)
                            if child_name and child_name.casefold() != "applicationframehost.exe":
                                candidates.append(child_name)
                    except (psutil.Error, OSError):
                        pass
                    return not candidates
                user.EnumChildWindows(hwnd, child, 0)
                if candidates:
                    executable = candidates[0]
            minecraft = False
            if executable.casefold() in ("java.exe", "javaw.exe"):
                # Check only a known game marker and discard the title immediately.
                title = ctypes.create_unicode_buffer(256)
                user.GetWindowTextW(hwnd, title, len(title))
                minecraft = "minecraft" in title.value.casefold()
            name, game = app_name(executable, minecraft)
            if name and (titled or game or hwnd == foreground):
                monitor = _monitor_info(user, user.MonitorFromWindow(hwnd, 0))
                result.append({"name": name, "game": game, "foreground": hwnd == foreground,
                               "display": monitor["number"] if monitor else 0,
                               "minimized": bool(user.IsIconic(hwnd))})
        except (psutil.Error, OSError, ValueError):
            pass
        return True
    # Always prioritize the actual foreground window even on busy desktops.
    if foreground:
        visit(foreground, 0)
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
    try:
        current = manager.get_current_session()
        if current:
            # Compare the actual app session ID, not window titles.
            key = current.source_app_user_model_id
            sessions = [current] + [s for s in sessions if s.source_app_user_model_id != key]
            sessions = sessions[:15]
    except Exception:
        pass
    async def read_session(session):
        try:
            info = session.get_playback_info()
            playing = bool(info and info.playback_status == Status.PLAYING)
            props = await asyncio.wait_for(session.try_get_media_properties_async(), 1.0)
            if props and (props.title or playing):
                return {"playing": playing, "track": safe_text(props.title), "artist": safe_text(props.artist)}
        except Exception:
            # A stale player must not hide all other sessions.
            return None
        return None
    values = await asyncio.gather(*(read_session(session) for session in sessions))
    rows = [row for row in values if row is not None]
    return rows if rows or not sessions else None


def get_media_facts(service):
    rows = None
    if sys.platform == "win32":
        try:
            rows = asyncio.run(asyncio.wait_for(windows_media_facts(), 4))
            if rows and not service.media.port:
                return rows
        except Exception:
            pass
    # Also check the configured VLC player if Windows has no session. Do not
    # let an empty Windows session list suppress a valid VLC/native player.
    if not service.media_lock.acquire(timeout=0.25):
        return rows
    try:
        if sys.platform == "win32" and not service.media.port:
            native = service.media.native_media
            try:
                state = native.request("", "") if native is not None else None
            except Exception:
                state = None
            if not state or not state.get("available"):
                state = service.media.windows_media("")
        else:
            state = service.media.status()
        if state.get("media_ready") is False or state.get("track") in ("No player", "Windows media keys", "Player offline"):
            return rows
        if not state.get("track") or state.get("track") == "Nothing playing":
            return rows if rows is not None else []
        # Valid Windows and VLC results can coexist; media_answer deduplicates.
        return (rows or []) + [state]
    except Exception:
        return rows
    finally:
        service.media_lock.release()


def media_answer(rows):
    if rows is None:
        return "I couldn't read media metadata from your PC right now."
    active = [r for r in rows if r.get("playing")]
    if not active:
        paused = [r for r in rows if r.get("track")]
        if not paused:
            return "Windows isn't reporting any currently playing media."
        names = list(dict.fromkeys(song_name(r) for r in paused))
        return "Nothing is reported as playing. Available media: " + "; ".join(names[:5]) + "."
    if not any(r.get("track") for r in active):
        return "Windows reports active media, but the player has not shared its title."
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
    if intent in ("apps", "background"):
        selected = rows if intent == "apps" else [r for r in rows if not r["foreground"]]
        if intent == "background" and foreground:
            # Other windows from the same active app are not other apps.
            selected = [r for r in selected if r["name"] != foreground["name"]]
        names = list(dict.fromkeys(r["name"] for r in selected))
        prefix = "Open application windows: " if intent == "apps" else "Other open application windows: "
        if not names:
            return "I couldn't identify any other open app windows." if intent == "background" else "I couldn't identify any visible application windows."
        answer = prefix + ", ".join(names[:30]) + (" (more windows not listed)." if len(names) > 30 else ".")
        displays = sorted({r.get("display", 0) for r in selected} - {0})
        if len(displays) > 1:
            for d in displays[:4]:
                group = list(dict.fromkeys(r["name"] for r in selected if r.get("display") == d))
                answer += f" Display {d}: " + ", ".join(group[:8]) + "."
        return answer
    if intent == "game":
        if foreground and foreground["game"]:
            return foreground["game"] + " is the active game."
        if games:
            minimized = all(r.get("minimized", False) for r in rows if r["game"])
            return "Open game windows: " + ", ".join(games[:10]) + ". " + ("All detected game windows are minimized. " if minimized else "") + ("BOER Buddy is currently focused; I can't confirm active play." if foreground and foreground["name"] == "BOER Buddy" else "I can't confirm which you're actively playing.")
        return "I couldn't identify an open game." + (" Active app: " + foreground["name"] + "." if foreground else "") + (" Other visible app: " + other["name"] + "." if foreground and foreground["name"] == "BOER Buddy" and other else "")
    if foreground:
        answer = foreground["name"] + " is currently focused."
        if foreground.get("display"):
            answer += f' Display {foreground["display"]}.'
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
    if intent == "displays":
        try:
            return display_answer(connected_displays())
        except Exception:
            return display_answer(None)
    try:
        native = getattr(getattr(service, "native_metrics", None), "process_name", None)
        rows = visible_windows(native) if native is not None else visible_windows()
    except Exception:
        rows = None
    if intent != "overview":
        return windows_answer(rows, intent)
    return " ".join((windows_answer(rows, "foreground"), windows_answer(rows, "game"),
                     windows_answer(rows, "apps"), media_answer(get_media_facts(service)), system_answer(service)))
