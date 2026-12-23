"""Export only the skin explicitly saved in the BOER Buddy Windows app."""
import json
import os
import re
from pathlib import Path

MAX_PIXELS = 64*64*4
SKIN_NAME = re.compile(r"[A-Za-z0-9 _-]{1,24}\Z")

def saved_skin():
    local=os.environ.get("LOCALAPPDATA")
    if not local:
        raise KeyError("Import a skin in Windows first")
    root=Path(local)/"BOER-AI"
    try:
        with (root/"avatar.skin").open("rb") as f:
            raw=f.read(6+MAX_PIXELS)
    except OSError as error:
        raise KeyError("Import a skin in Windows first") from error
    if len(raw)<5 or raw[:4]!=b"BSK1" or raw[4] not in (32,64) or len(raw)!=5+64*raw[4]*4:
        raise KeyError("Saved skin is not valid")
    name,slim="Custom skin",False
    try:
        with (root/"settings.json").open("rb") as f:
            settings=f.read(4097)
        if len(settings)<=4096:
            prefs=json.loads(settings)
            candidate=prefs.get("skinName")
            if isinstance(candidate,str) and SKIN_NAME.fullmatch(candidate) and candidate.strip():
                name=candidate
            slim=prefs.get("skinSlim") is True
    except (OSError,ValueError,AttributeError):
        pass
    encoded=name.encode("ascii")
    # Fixed bounded wire format: magic, height, slim flag, name length,
    # name, the original 64-wide RGBA atlas. No paths or arbitrary files.
    return b"BSK2"+bytes((raw[4],int(slim),len(encoded)))+encoded+raw[5:]
