"""Actual PC Manager visual regression on an isolated Windows runner.
No real account data, helper requests or recording; test mode only.
"""
from pathlib import Path
import os
import sys
import tempfile
import time
import tkinter as tk
from PIL import ImageGrab
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"companion"))
from integrations_setup import Manager
assert sys.platform=="win32"
with tempfile.TemporaryDirectory(prefix="BOER-Manager-Visual-") as profile:
    os.environ["LOCALAPPDATA"]=profile
    root=tk.Tk();root.geometry("980x720+10+10");root.attributes("-topmost",True)
    try:
        manager=Manager(root,test=True)
        assert "deck" not in manager.pages,"Deck should not appear in native PC Manager navigation"
        root.geometry("980x720+10+10");root.deiconify();root.update()
        out=Path("windows-visuals");out.mkdir(exist_ok=True)
        for key in ("home","screen","updates"):
            manager.tabs.select(manager.pages[key]);root.update_idletasks();root.update();time.sleep(.4)
            assert manager.tabs.select()==str(manager.pages[key])
            x,y=root.winfo_rootx(),root.winfo_rooty()
            w,h=root.winfo_width(),root.winfo_height()
            image=ImageGrab.grab(bbox=(x,y,x+w,y+h))
            assert image.size==(w,h) and len(image.getcolors(w*h))>100
            image.save(out/("RC6-PC-Manager-"+key+".png"))
            image.close()
        # At laptop/windowed sizes, every integration remains reachable through
        # the actual tab page's native scrollbars and keyboard focus.
        root.geometry("800x480+10+10");manager.tabs.select(manager.pages["home"])
        root.update_idletasks();root.update();time.sleep(.3)
        canvas,body=manager.page_scroll["home"]
        assert canvas.yview()[1]<1.0,"Short workspace should scroll vertically"
        def descendants(w):
            for child in w.winfo_children():
                yield child
                yield from descendants(child)
        footer=next(w for w in descendants(body) if w.winfo_class()=="TButton" and w.cget("text")=="Exit manager")
        footer.focus_force();root.update();root.update_idletasks();time.sleep(.2);root.update()
        assert footer.winfo_rooty()+footer.winfo_height() <= canvas.winfo_rooty()+canvas.winfo_height()+2,"Keyboard focus should reveal footer control"
        canvas.yview_moveto(0)
        manager.tabs.select(manager.pages["updates"]);root.update_idletasks();root.update();time.sleep(.2)
        x,y=root.winfo_rootx(),root.winfo_rooty();w,h=root.winfo_width(),root.winfo_height()
        ImageGrab.grab(bbox=(x,y,x+w,y+h)).save(out/"RC6-PC-Manager-small.png")
        manager.updates.close()
    finally:root.destroy()
print("PASS PC Manager actual Overview, Screen, Updates views and rendered screenshots")
