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
        root.geometry("980x720+10+10");root.deiconify();root.update()
        out=Path("windows-visuals");out.mkdir(exist_ok=True)
        for key in ("home","screen","updates"):
            manager.tabs.select(manager.pages[key]);root.update_idletasks();root.update();time.sleep(.4)
            assert manager.tabs.select()==str(manager.pages[key])
            x,y=root.winfo_rootx(),root.winfo_rooty()
            w,h=root.winfo_width(),root.winfo_height()
            image=ImageGrab.grab(bbox=(x,y,x+w,y+h))
            assert image.size==(w,h) and len(image.getcolors(w*h))>100
            image.save(out/("RC5-PC-Manager-"+key+".png"))
            image.close()
        manager.updates.close()
    finally:root.destroy()
print("PASS PC Manager actual Overview, Screen, Updates views and rendered screenshots")
