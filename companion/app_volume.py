"""Per-application audio session volume, excluding native Spotify. Never touches the endpoint/master mixer."""
from pathlib import PureWindowsPath
import re


def executable_for_source(source):
    if not isinstance(source, str) or not source or len(source) > 512:
        return None
    lower = source.lower()
    # Documented/recognisable SMTC application identities: use exact families,
    # never substring matches against unrelated executables.
    aliases = {"chrome": "chrome.exe", "msedge": "msedge.exe",
               "firefox": "firefox.exe", "spotify": "spotify.exe",
               "vlc": "vlc.exe", "brave": "brave.exe"}
    if lower in aliases:
        return aliases[lower]
    if lower.startswith("spotifyab.spotifymusic_") and "!" in lower:
        return "spotify.exe"
    if lower.startswith("microsoft.zunemusic_") and "!" in lower:
        return "music.ui.exe"
    name = PureWindowsPath(lower).name
    return name if re.fullmatch(r"[a-z0-9_. -]+\.exe", name) else None


def apply_sessions(sessions, source, delta=0):
    exe = executable_for_source(source)
    if not exe or exe == "spotify.exe":
        # Spotify volume belongs to Spotify only, never its Windows mixer.
        return None
    matches = []
    for session in sessions:
        try:
            process = session.Process
            if process is not None and process.name().lower() == exe:
                control = session.SimpleAudioVolume
                matches.append((control, float(control.GetMasterVolume())))
        except Exception:
            continue
    if not matches:
        return None
    # Multiple streams for the same executable are an application-wide mix.
    # Adjust each to the same target; never touch other executables.
    current = round(sum(v for _, v in matches) / len(matches) * 100)
    if delta:
        target = max(0, min(100, current + delta))
        for control, _ in matches:
            control.SetMasterVolume(target / 100, None)
        current = round(sum(float(c.GetMasterVolume()) for c, _ in matches) / len(matches) * 100)
    return max(0, min(100, current))


def windows_app_volume(source, delta=0):
    try:
        from comtypes import CoInitialize, CoUninitialize
        from pycaw.pycaw import AudioUtilities
        CoInitialize()
        try:
            return apply_sessions(AudioUtilities.GetAllSessions(), source, delta)
        finally:
            CoUninitialize()
    except Exception:
        return None
