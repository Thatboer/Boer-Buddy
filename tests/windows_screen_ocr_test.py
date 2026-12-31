"""Real Windows OCR and actual manager interaction, using synthetic pixels only."""
from io import BytesIO
import os
from pathlib import Path
import tempfile
import time
import tkinter as tk
from unittest.mock import patch
import sys
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"companion"))
import screen_awareness as screen
from integrations_setup import Manager
assert sys.platform=="win32"

def synthetic(_target):
    image=Image.new("RGB",(1100,420),"white")
    font=ImageFont.truetype(str(Path(os.environ["WINDIR"])/"Fonts"/"arial.ttf"),70)
    ImageDraw.Draw(image).text((50,100),"BOER BUDDY 2468",font=font,fill="black")
    return image

def pump(root,predicate,seconds=20):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        root.update()
        if predicate(): return
        time.sleep(.05)
    raise AssertionError("Timed out awaiting fixture UI")

def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)

with synthetic("primary") as image:
    jpg=screen.encode_detailed(image)
with patch.object(screen,"build_opener",side_effect=AssertionError("OCR cannot use HTTP")):
    assert "BOER BUDDY 2468" in screen.local_screen_text(jpg).upper()
    with tempfile.TemporaryDirectory(prefix="BOER-OCR-") as profile:
        os.environ["LOCALAPPDATA"]=profile
        root=tk.Tk()
        try:
            manager=Manager(root,test=True,initial="screen")
            manager.events_tick()
            assert not screen.load_config()["enabled"]
            with patch.object(screen,"capture_display",side_effect=synthetic) as capture:
                launch=next(w for w in descendants(manager.pages["screen"])
                    if w.winfo_class()=="TButton" and w.cget("text")=="Read text offline")
                launch.invoke()
                pump(root,lambda:any(isinstance(w,tk.Toplevel) for w in root.winfo_children()),8)
                window=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
                checkbox=next(w for w in descendants(window) if w.winfo_class()=="TCheckbutton")
                submit=next(w for w in descendants(window)
                    if w.winfo_class()=="TButton" and w.cget("text")=="Read reviewed text")
                submit.invoke()
                root.update()
                assert "screen-detail-answer" not in manager.jobs
                checkbox.invoke();submit.invoke()
                text=next(w for w in descendants(window) if w.winfo_class()=="Text")
                pump(root,lambda:"BOER BUDDY 2468" in text.get("1.0","end").upper())
                assert capture.call_count==1
                assert not screen.load_config()["enabled"]
                close=next(w for w in descendants(window)
                    if w.winfo_class()=="TButton" and w.cget("text")=="Discard / close")
                close.invoke();root.update()
                assert not window.winfo_exists()
                assert "screen-detail" not in manager.jobs
                assert not list(Path(profile).rglob("*.jpg"))
            manager.updates.close()
        finally:
            root.destroy()
print("PASS actual Windows OCR, explicit manager capture/review/approval/close, no model, no HTTP, no stored pixels")
