"""PC-owned quick deck configuration. A paired display may launch only an enrolled slot."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path, PureWindowsPath
import subprocess
import sys
from integration_store import ProtectedStore

ACTIONS = (
    "Play / pause", "Previous track", "Next track", "Spotify volume -",
    "Spotify volume +", "Focus timer", "Add 5 minutes", "Screensaver",
    "Open calculator", "Open Notepad", "Music page", "PC monitor",
    "Open my application", "Open OBS", "Start stream", "Stop stream",
    "Start recording", "Stop recording",
)
# Must match the display's theme swatch indices. 0 means default.
COLORS = ("Default", "Purple", "Blue", "Green", "Red", "Yellow", "Orange",
          "Cyan", "Rose", "Slate", "Lavender", "Lime", "Copper")


class DeckError(ValueError):
    pass


def default_tiles():
    return [{"action": action, "label": "", "color": 0, "app": ""} for action in range(8)]


def normalized_path(path):
    if not isinstance(path, str) or len(path) > 1024 or any(ord(c) < 32 for c in path):
        raise DeckError("Choose a local Windows application (.exe)")
    candidate = PureWindowsPath(path)
    if not candidate.is_absolute() or len(candidate.drive) != 2 or candidate.drive[-1] != ":" or candidate.suffix.lower() != ".exe" or ".." in candidate.parts or any(any(c in '<>:"|?*' for c in part) or part.endswith((" ",".")) for part in candidate.parts[1:]):
        raise DeckError("Choose a local Windows application (.exe)")
    return str(candidate)


def normalize(tiles):
    if not isinstance(tiles, list) or len(tiles) != 8:
        raise DeckError("The deck must contain eight tiles")
    result = []
    for slot in tiles:
        if not isinstance(slot, dict):
            raise DeckError("Invalid deck tile")
        action, label, color = slot.get("action"), slot.get("label", ""), slot.get("color", 0)
        if type(action) is not int or not 0 <= action < len(ACTIONS):
            raise DeckError("Invalid action")
        if not isinstance(label, str) or len(label.encode("utf-8")) > 24 or any(ord(c) < 32 for c in label):
            raise DeckError("Tile name must be 24 UTF-8 bytes or fewer")
        if type(color) is not int or not 0 <= color < len(COLORS):
            raise DeckError("Invalid tile color")
        app = normalized_path(slot.get("app", "")) if action == 12 else ""
        result.append({"action": action, "label": label, "color": color, "app": app})
    return result


class DeckLayout:
    def __init__(self, store=None):
        self.store = store or ProtectedStore("deck")

    def load(self):
        doc = self.store.load()
        return normalize(doc["tiles"]) if doc else None

    def save(self, tiles):
        tiles = normalize(tiles)
        if sys.platform == "win32":
            for tile in tiles:
                if tile["action"] == 12 and not Path(tile["app"]).is_file():
                    raise DeckError("A selected application is missing; pick it again")
        self.store.save({"tiles": tiles})

    def public(self):
        try:
            tiles = self.load()
        except Exception:
            return {"configured": False, "revision": "", "tiles": [], "error": "Deck settings cannot be read"}
        if tiles is None:
            return {"configured": False, "revision": "", "tiles": []}
        revision = hashlib.sha256(json.dumps(tiles, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        return {"configured": True, "revision": revision,
                "tiles": [{"action": tile["action"], "label": tile["label"], "color": tile["color"],
                           "managed_app": tile["action"] == 12} for tile in tiles]}

    def launch(self, slot):
        if sys.platform != "win32":
            raise DeckError("PC shortcuts require Windows")
        if type(slot) is not int or not 0 <= slot < 8:
            raise DeckError("Invalid deck slot")
        try:
            tiles = self.load()
        except Exception:
            raise DeckError("Open BOER Buddy PC Manager to configure the deck") from None
        if not tiles or tiles[slot]["action"] != 12:
            raise DeckError("This tile does not have a PC application")
        path = Path(normalized_path(tiles[slot]["app"]))
        if not path.is_file():
            raise DeckError("Application moved or missing; pick it again on the PC")
        try:
            subprocess.Popen([str(path)], cwd=str(path.parent), shell=False)
        except OSError:
            raise DeckError("Unable to open the selected application") from None
        return "Application opened"
