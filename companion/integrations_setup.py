"""One local BOER Buddy PC Manager. All setup credentials stay on this PC."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import queue
import socket
import subprocess
import sys
import threading
import time
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
import webbrowser

from integration_store import ProtectedStore
from spotify_player import connect, REDIRECT, SpotifyError, SpotifyVolume
from obs_control import OBSControl, OBSError
from deck_layout import ACTIONS, COLORS, DeckLayout, DeckError, default_tiles
from ai_providers import ProviderError
from update_view import UpdateView

TITLE = "BOER Buddy PC Manager"
LOCAL_PORT = 8768
DASHBOARD = "https://developer.spotify.com/dashboard"
SPOTIFY_SETUP = "https://developer.spotify.com/personal/documentation/web-api/concepts/access-tiers"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def save_obs(port, password, store=None):
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Enter a valid OBS WebSocket port")
    if not isinstance(password, str) or not 0 < len(password) <= 1024:
        raise ValueError("Enter the password shown in OBS WebSocket Server Settings")
    config = {"port": port, "password": password}
    class Unsaved:
        def load(self):
            return config
    # A read-only request; never start or stop a stream when testing.
    result = OBSControl(Unsaved()).request("obs_test")
    (store or ProtectedStore("obs")).save(config)
    return result


def probe_helper():
    """Look for Buddy's loopback-only service, without polling media or recording."""
    try:
        with build_opener(ProxyHandler({}), NoRedirect).open(Request(
                f"http://127.0.0.1:{LOCAL_PORT}/pc/status"), timeout=.7) as reply:
            data = json.loads(reply.read(8193))
        if isinstance(data, dict) and data.get("protocol") == 4:
            return data
    except Exception:
        pass
    return None


class HelperManager:
    """Reuse the simulator's PC link, or own one while the tray is open."""
    def __init__(self):
        self.process = None
        self.last_start = -100.0
        self.last_error = ""

    def status(self):
        state = probe_helper()
        if state is not None:
            if state.get("voice_protocol")!=3:
                return "Old PC helper is running. Exit older Buddy and PC Manager, then open this ZIP."
            return "PC link ready • " + str(state.get("usb_status", "USB searching"))[:100]
        if self.process is not None and self.process.poll() is None and time.monotonic() - self.last_start < 25:
            return "Starting PC link…"
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(.25)
                occupied = sock.connect_ex(("127.0.0.1", LOCAL_PORT)) == 0
        except OSError:
            occupied = True
        if occupied:
            return "PC link port busy; close any old BOER helper before retrying"
        if time.monotonic() - self.last_start < 8:
            return self.last_error or "Starting PC link…"
        self.last_start = time.monotonic()
        try:
            if getattr(sys, "frozen", False):
                executable = Path(sys.executable).with_name("BOER-PC.exe")
                argv = [str(executable)]
            else:
                executable = Path(__file__).with_name("boer_pc.py")
                argv = [sys.executable, str(executable)]
            if not executable.is_file():
                raise FileNotFoundError()
            argv += ["--port", str(LOCAL_PORT), "--windows-voice", "--deck-apps",
                     "--usb-port", "auto", "--parent-pid", str(os.getpid())]
            self.process = subprocess.Popen(argv, cwd=str(executable.parent), shell=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.last_error = ""
            return "Starting PC link…"
        except OSError:
            self.last_error = "PC helper unavailable. Extract the full BOER Buddy ZIP."
            return self.last_error


class Manager:
    def __init__(self, root, *, initial="", test=False, wake_event=None, wake_updates=None):
        import tkinter as tk
        from tkinter import ttk
        self.root, self.tk, self.ttk = root, tk, ttk
        self.test = test
        self.wake_event = wake_event
        self.wake_updates = wake_updates
        self.events = queue.Queue()
        self.jobs = set()
        self.cancel_spotify = threading.Event()
        self.tray = None
        self.tray_ready = False
        self.closing = False
        self.deck = DeckLayout()
        self.spotify = SpotifyVolume()
        self.helper = HelperManager()
        self.status = tk.StringVar(value="PC link will start automatically.")
        root.title(TITLE)
        # Signature website design tokens. Keep native controls and all command
        # callbacks; only their presentation and desktop navigation change.
        # Use the visible work area instead of assuming 720 px of desktop height.
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        left, top = 0, 0
        if os.name == "nt":
            try:
                import ctypes
                from ctypes import wintypes
                area = wintypes.RECT()
                if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0):
                    left, top = area.left, area.top
                    screen_w, screen_h = area.right-area.left, area.bottom-area.top
            except (OSError, AttributeError):
                pass
        width, height = min(980, max(1,screen_w-24)), min(720, max(1,screen_h-56))
        root.geometry(f"{width}x{height}+{left+max(0,(screen_w-width-16)//2)}+{top+max(0,(screen_h-height-40)//2)}")
        root.minsize(min(650,width), min(440,height))
        root.configure(bg="#101016")
        root.protocol("WM_DELETE_WINDOW", self.hide)
        style = ttk.Style(root)
        try: style.theme_use("clam")
        except tk.TclError: pass
        style.configure("TFrame", background="#17171f")
        style.configure("Header.TFrame", background="#101016")
        style.configure("TLabel", foreground="#f4f3f8", background="#17171f", font=("Segoe UI",10))
        style.configure("Title.TLabel", font=("Segoe UI",21,"bold"), foreground="#f4f3f8")
        style.configure("Muted.TLabel", foreground="#acacbb")
        style.configure("Header.TLabel", background="#101016", foreground="#f4f3f8", font=("Segoe UI",19,"bold"))
        style.configure("HeaderMuted.TLabel", background="#101016", foreground="#acacbb")
        style.configure("Eyebrow.TLabel", foreground="#c9b0ff", font=("Segoe UI",9,"bold"))
        style.configure("TButton", font=("Segoe UI",10,"bold"), padding=(13,8),
                        background="#1c1c26", foreground="#f4f3f8", bordercolor="#33333e",
                        lightcolor="#33333e", darkcolor="#33333e", borderwidth=1, focuscolor="#c9b0ff")
        style.map("TButton",background=[("pressed","#333043"),("active","#282533")],
                  foreground=[("disabled","#777784")],bordercolor=[("focus","#c9b0ff")])
        style.configure("Primary.TButton",background="#7741d0",bordercolor="#8a4ff0",
                        lightcolor="#8a4ff0",darkcolor="#8a4ff0",foreground="#ffffff")
        style.map("Primary.TButton",background=[("pressed","#6330b9"),("active","#8853e3")],
                  foreground=[("disabled","#777784")])
        style.configure("TEntry",fieldbackground="#101016",foreground="#f4f3f8",insertcolor="#f4f3f8",
                        bordercolor="#33333e",lightcolor="#33333e",darkcolor="#33333e",padding=7)
        style.configure("TCombobox",fieldbackground="#101016",foreground="#f4f3f8",background="#1c1c26",
                        bordercolor="#33333e",arrowcolor="#c9b0ff",padding=6)
        style.map("TCombobox",fieldbackground=[("readonly","#101016")],foreground=[("readonly","#f4f3f8")])
        root.option_add("*TCombobox*Listbox.background","#101016")
        root.option_add("*TCombobox*Listbox.foreground","#f4f3f8")
        root.option_add("*TCombobox*Listbox.selectBackground","#7741d0")
        root.option_add("*TCombobox*Listbox.selectForeground","#ffffff")
        style.configure("TCheckbutton",background="#17171f",foreground="#f4f3f8",indicatorcolor="#101016")
        style.map("TCheckbutton",background=[("active","#17171f")],indicatorcolor=[("selected","#8a4ff0")])
        for orientation in ("Vertical","Horizontal"):
            name=orientation+".TScrollbar"
            style.configure(name,background="#33333e",troughcolor="#17171f",bordercolor="#33333e",
                            lightcolor="#33333e",darkcolor="#33333e",arrowcolor="#acacbb",arrowsize=12)
            style.map(name,background=[("active","#55466a"),("pressed","#7741d0")])
        style.configure("TNotebook",background="#101016",bordercolor="#33333e",lightcolor="#33333e",darkcolor="#33333e",borderwidth=1)
        style.configure("TSeparator", background="#33333e")
        style.configure("TNotebook.Tab",padding=(10,8),font=("Segoe UI",10,"bold"),
                        background="#17171f",foreground="#acacbb",bordercolor="#33333e",
                        lightcolor="#33333e", darkcolor="#33333e")
        style.map("TNotebook.Tab",background=[("selected","#282133"),("active","#1c1c26")],
                  foreground=[("selected","#c9b0ff")])
        style.configure("Horizontal.TProgressbar",troughcolor="#101016",background="#8a4ff0",
                        bordercolor="#33333e",lightcolor="#8a4ff0",darkcolor="#8a4ff0")
        header = ttk.Frame(root,style="Header.TFrame",padding=(24,17))
        header.pack(fill="x")
        # Same minimal robot brand mark used by the official site, rendered as
        # native vector shapes; no external assets or fonts fetched at runtime.
        mark=tk.Canvas(header,width=51,height=47,bg="#101016",highlightthickness=0)
        mark.pack(side="left",padx=(0,13))
        mark.create_polygon(7,13,44,13,46,17,46,40,42,44,8,44,4,40,4,17,smooth=True,fill="#252034",outline="#c9b0ff",width=2)
        mark.create_line(25,6,25,14,fill="#c9b0ff",width=2)
        mark.create_oval(22,2,28,8,fill="#c9b0ff",outline="")
        for x in (14,31): mark.create_rectangle(x,24,x+7,31,fill="#c9b0ff",outline="")
        brand=ttk.Frame(header,style="Header.TFrame");brand.pack(side="left",fill="x",expand=True)
        ttk.Label(brand,text="BOER Buddy",style="Header.TLabel",font=("Segoe UI",19,"bold")).pack(anchor="w")
        ttk.Label(brand,text="DESKTOP WORKSPACE  /  PC MANAGER",style="HeaderMuted.TLabel").pack(anchor="w",pady=(1,0))
        ttk.Label(header,textvariable=self.status,style="HeaderMuted.TLabel",wraplength=320,justify="right").pack(side="right")
        ttk.Separator(root,orient="horizontal").pack(fill="x")
        self.tabs=ttk.Notebook(root)
        self.tabs.pack(fill="both",expand=True,padx=24,pady=(17,24))
        self.pages = {}
        self.page_content = {}
        self.page_scroll = {}
        for key, title in (("home","Overview"), ("spotify","Spotify"),
                           ("obs","OBS Studio"), ("ai","AI"), ("screen","Screen"), ("voice","Voice"), ("updates","Updates")):
            f = ttk.Frame(self.tabs)
            self.tabs.add(f, text=title)
            self.pages[key] = f
            self.page_content[key] = self.scroll_page(f,key)
        root.bind("<FocusIn>",self.reveal_focused,add="+")
        root.bind("<MouseWheel>",self.scroll_wheel,add="+")
        self.build_home()
        self.build_spotify()
        self.build_obs()
        self.build_ai()
        self.build_screen()
        self.build_voice()
        self.updates = UpdateView(self, self.page_content["updates"])
        self.tabs.select(self.pages.get(initial, self.pages["home"]))
        if not test:
            root.after(100, self.events_tick)
            root.after(150, self.helper_tick)
            self.start_tray()

    def text(self, frame, string, **kwargs):
        label = self.ttk.Label(frame, text=string, wraplength=700, justify="left", **kwargs)
        label.pack(anchor="w", fill="x", pady=(2, 8))
        return label

    def title(self, frame, string):
        self.text(frame, string, style="Title.TLabel",font=("Segoe UI",21,"bold"))

    def status_line(self, frame, value):
        variable = self.tk.StringVar(value=value)
        self.ttk.Label(frame, textvariable=variable, wraplength=700, justify="left",
                       style="Muted.TLabel").pack(anchor="w", fill="x", pady=9)
        return variable

    def btn(self, frame, name, action):
        w = self.ttk.Button(frame, text=name, command=action)
        w.pack(side="left", padx=(0, 8), pady=4)
        return w

    def row(self, frame):
        row = self.ttk.Frame(frame)
        row.pack(fill="x", pady=3)
        return row

    def task(self, key, initial, function, status, done=None):
        if key in self.jobs:
            return
        self.jobs.add(key)
        status.set(initial)
        def run():
            try:
                value = function()
                self.events.put(("result", key, status, str(value), done, True))
            except (SpotifyError, OBSError, DeckError, ProviderError, ValueError) as exc:
                self.events.put(("result", key, status, str(exc), done, False))
            except Exception:
                self.events.put(("result", key, status, "Unable to complete setup. Check your PC settings.", done, False))
        threading.Thread(target=run, daemon=True).start()

    def events_tick(self):
        if self.closing:
            return
        if self.wake_event:
            import ctypes
            if ctypes.windll.kernel32.WaitForSingleObject(ctypes.c_void_p(self.wake_event), 0) == 0:
                self.show()
            if self.wake_updates and ctypes.windll.kernel32.WaitForSingleObject(ctypes.c_void_p(self.wake_updates), 0) == 0:
                self.tabs.select(self.pages["updates"])
                self.show()
        while True:
            try: event = self.events.get_nowait()
            except queue.Empty: break
            if event[0] == "result":
                _, key, status, result, done, ok = event
                self.jobs.discard(key)
                status.set(result)
                if done: done(ok)
            elif event[0] == "helper":
                self.status.set(event[1])
                self.jobs.discard("helper")
            elif event[0] == "show":
                self.show()
            elif event[0] == "quit":
                self.quit()
                return
            elif event[0] == "tray":
                self.tray_ready = event[1]
                if not self.tray_ready:
                    self.root.deiconify()
        self.root.after(100, self.events_tick)

    def helper_tick(self):
        if self.closing:
            return
        if "helper" not in self.jobs:
            self.jobs.add("helper")
            def run():
                try: message = self.helper.status()
                except Exception: message = "PC link unavailable. Close older helpers and retry."
                self.events.put(("helper", message))
            threading.Thread(target=run, daemon=True).start()
        self.root.after(3000, self.helper_tick)

    def start_tray(self):
        try:
            import pystray
            from PIL import Image, ImageDraw
        except ImportError:
            self.tray_ready = False
            return
        icon = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        draw = ImageDraw.Draw(icon)
        draw.rounded_rectangle((3, 3, 61, 61), 15, fill="#8a4ff0")
        draw.rounded_rectangle((12, 13, 52, 49), 10, fill="#252034")
        draw.ellipse((20, 22, 28, 30), fill="#c9b0ff")
        draw.ellipse((36, 22, 44, 30), fill="#c9b0ff")
        draw.arc((25, 27, 39, 38), 0, 180, fill="#c9b0ff", width=2)
        self.tray = pystray.Icon("boer-buddy", icon, TITLE, menu=pystray.Menu(
            pystray.MenuItem("Open BOER Buddy", lambda *_: self.events.put(("show",)), default=True),
            pystray.MenuItem("Exit manager", lambda *_: self.events.put(("quit",)))))
        def setup(tray):
            tray.visible = True
            self.events.put(("tray", True))
        def run():
            try: self.tray.run(setup=setup)
            except Exception: self.events.put(("tray", False))
        threading.Thread(target=run, daemon=True).start()

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide(self):
        if self.tray_ready:
            self.root.withdraw()
        else:
            self.quit()

    def quit(self):
        self.closing = True
        self.cancel_spotify.set()
        self.updates.close()
        if self.tray:
            try: self.tray.stop()
            except Exception: pass
        self.root.destroy()

    def copy(self, value, status, text):
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        status.set(text)

    def forget(self, key, status, name, callback=None):
        from tkinter import messagebox
        if key in self.jobs:
            return
        if not messagebox.askyesno(TITLE, f"Forget {name} on this computer?", parent=self.root):
            return
        try:
            ProtectedStore(key).clear()
            status.set(f"{name} disconnected.")
            if callback: callback()
        except Exception:
            status.set("Unable to remove local settings.")

    def scroll_page(self, page, key):
        """All existing controls stay in their original tab and can scroll into view."""
        tk,ttk=self.tk,self.ttk
        canvas=tk.Canvas(page,bg="#17171f",highlightthickness=0)
        vertical=ttk.Scrollbar(page,orient="vertical",command=canvas.yview)
        horizontal=ttk.Scrollbar(page,orient="horizontal",command=canvas.xview)
        canvas.configure(yscrollcommand=vertical.set,xscrollcommand=horizontal.set)
        canvas.grid(row=0,column=0,sticky="nsew");vertical.grid(row=0,column=1,sticky="ns")
        horizontal.grid(row=1,column=0,sticky="ew")
        page.grid_rowconfigure(0,weight=1);page.grid_columnconfigure(0,weight=1)
        content=ttk.Frame(canvas,padding=20)
        item=canvas.create_window(0,0,anchor="nw",window=content)
        def layout(_=None):
            natural_w,natural_h=content.winfo_reqwidth(),content.winfo_reqheight()
            w,h=canvas.winfo_width(),canvas.winfo_height()
            if w<=1 or h<=1:return
            target_w,target_h=max(w,natural_w),max(h,natural_h)
            if int(float(canvas.itemcget(item,"width")))!=target_w:canvas.itemconfigure(item,width=target_w)
            if int(float(canvas.itemcget(item,"height")))!=target_h:canvas.itemconfigure(item,height=target_h)
            canvas.configure(scrollregion=(0,0,target_w,target_h))
            if target_h>h:vertical.grid()
            else:vertical.grid_remove()
            if target_w>w:horizontal.grid()
            else:horizontal.grid_remove()
        canvas.bind("<Configure>",layout)
        content.bind("<Configure>",layout,add="+")
        def wheel(event):
            if canvas.yview()!=(0.0,1.0):
                canvas.yview_scroll(-1 if event.delta>0 else 1,"units");return "break"
        canvas.bind("<MouseWheel>",wheel);content.bind("<MouseWheel>",wheel,add="+")
        self.page_scroll[key]=(canvas,content)
        return content

    def scroll_wheel(self,event):
        widget=event.widget
        # Let native fields, drop-downs and the Screen review canvas keep their
        # own scroll semantics instead of unexpectedly moving the whole page.
        if widget.winfo_class() in ("TCombobox","Listbox","Text","Canvas","Entry","TEntry"):return
        for canvas,content in self.page_scroll.values():
            ancestor=widget
            while ancestor is not None and ancestor!=content:ancestor=getattr(ancestor,"master",None)
            if ancestor==content and canvas.winfo_ismapped() and canvas.yview()!=(0.0,1.0):
                canvas.yview_scroll(-1 if event.delta>0 else 1,"units");return "break"

    def reveal_focused(self,event):
        # Keyboard traversal remains usable even when a compact display hides a control.
        widget=event.widget
        for canvas,content in self.page_scroll.values():
            ancestor=widget
            while ancestor is not None and ancestor!=content:ancestor=getattr(ancestor,"master",None)
            if ancestor!=content or not canvas.winfo_ismapped():continue
            def reveal(w=widget,c=canvas):
                if not w.winfo_exists() or not c.winfo_exists():return
                rx=w.winfo_rootx()-c.winfo_rootx()+c.canvasx(0)
                ry=w.winfo_rooty()-c.winfo_rooty()+c.canvasy(0)
                region=c.cget("scrollregion").split()
                if len(region)!=4:return
                rw,rh=float(region[2]),float(region[3])
                xx,yy=c.canvasx(0),c.canvasy(0)
                if rw:
                    if rx<xx:c.xview_moveto(max(0,rx-6)/rw)
                    elif rx+w.winfo_width()>xx+c.winfo_width():c.xview_moveto(max(0,rx+w.winfo_width()-c.winfo_width()+6)/rw)
                if rh:
                    if ry<yy:c.yview_moveto(max(0,ry-6)/rh)
                    elif ry+w.winfo_height()>yy+c.winfo_height():c.yview_moveto(max(0,ry+w.winfo_height()-c.winfo_height()+6)/rh)
            self.root.after_idle(reveal)
            return

    def build_home(self):
        f=self.page_content["home"]
        self.text(f,"BOER STUDIO  /  YOUR WORKSPACE",style="Eyebrow.TLabel")
        self.title(f,"Everything in one place.")
        self.text(f,"Your PC link, media, integrations and local AI settings. Optional tools remain entirely under your control.",style="Muted.TLabel")
        r=self.ttk.Frame(f)
        r.pack(side="bottom", fill="x", pady=(3,6))
        self.btn(r,"Minimize to tray",self.hide)
        self.btn(r,"Exit manager",self.quit)
        self.ttk.Label(r,text="Local settings and private credentials stay on this PC.",style="Muted.TLabel").pack(side="right")
        grid=self.tk.Frame(f,bg="#17171f");grid.pack(fill="both",expand=True,pady=(5,10))
        items=(
            ("spotify","Music & Spotify","Connect only for native Spotify volume."),
            ("obs","OBS Studio","Configure and test your connection."),
            ("ai","AI providers","Choose optional accounts and local models."),
            ("screen","Screen awareness","Review and approve local captures."),
            ("voice","Voice","Whisper and natural offline speech."),
            ("updates","Updates","Check and verify official releases."),
        )
        for i,(tab,title,description) in enumerate(items):
            card=self.tk.Frame(grid,bg="#1c1c26",highlightbackground="#33333e",highlightthickness=1,padx=12,pady=8)
            card.grid(row=i//3,column=i%3,sticky="nsew",padx=5,pady=6)
            self.ttk.Button(card,text=title+"  >",style="Primary.TButton" if tab=="updates" else "TButton",command=lambda tab=tab:self.tabs.select(self.pages[tab])).pack(fill="x")
            self.tk.Label(card,text=description,bg="#1c1c26",fg="#acacbb",font=("Segoe UI",9),
                          anchor="w",justify="left",wraplength=205).pack(fill="x",pady=(7,1))
        for col in range(3):grid.grid_columnconfigure(col,weight=1,uniform="overview")

    def build_spotify(self):
        f = self.page_content["spotify"]
        self.title(f, "Spotify")
        self.text(f, "Free play/pause, next/previous and track information work through Windows without Spotify setup. Direct Spotify volume is a Spotify Premium feature, not a BOER subscription. Buddy never changes Spotify through the Windows mixer.")
        self.text(f, "1. Create or open your own Personal Web API app in the Spotify Developer Dashboard. Sign in as the app owner (Premium), or add your Spotify login under User Management.")
        r = self.row(f)
        self.btn(r, "Open developer dashboard", lambda: webbrowser.open(DASHBOARD))
        self.btn(r, "Personal app guide", lambda: webbrowser.open(SPOTIFY_SETUP))
        self.text(f, "2. In Spotify app settings, add the exact redirect URI, select Web API, and copy the Client ID. Do not share your Client Secret.")
        self.ttk.Label(f, text=REDIRECT).pack(anchor="w")
        r = self.row(f)
        self.btn(r, "Copy redirect URI", lambda: self.copy(REDIRECT, self.spotify_status, "Redirect copied. Paste it into the Spotify app settings."))
        r = self.row(f)
        self.ttk.Label(r, text="Client ID").pack(side="left", padx=(0,8))
        self.client = self.tk.StringVar()
        try:
            saved = ProtectedStore("spotify").load().get("client_id")
            if isinstance(saved,str): self.client.set(saved)
        except Exception: pass
        self.ttk.Entry(r, textvariable=self.client, width=42).pack(side="left")
        self.text(f, "3. Approve in the browser and start a track on your intended Spotify device. The test reads the native volume without changing it.")
        self.spotify_status = self.status_line(f, "Saved authorization available; test the active device." if ProtectedStore("spotify").path.exists() else "Free media controls ready.")
        r = self.row(f)
        self.btn(r, "Connect Spotify", self.connect_spotify)
        self.btn(r, "Test connection", self.test_spotify)
        self.btn(r, "Cancel connection", self.cancel_spotify.set)
        self.btn(r, "Forget Spotify", lambda: self.forget("spotify", self.spotify_status, "Spotify"))

    def spotify_report(self):
        result = self.spotify.diagnostic()
        if result.get("device"):
            return result["status"] + " • " + result["device"]
        return result["status"]

    def connect_spotify(self):
        if "spotify" in self.jobs:
            return
        client = self.client.get().strip()
        self.cancel_spotify.clear()
        def run():
            connect(client, cancel=self.cancel_spotify)
            return "Spotify authorized. " + self.spotify_report()
        self.task("spotify", "Approve Spotify in your browser. You can cancel here.", run, self.spotify_status)

    def test_spotify(self):
        self.task("spotify", "Checking your current Spotify playback device…", self.spotify_report, self.spotify_status)

    def build_obs(self):
        f = self.page_content["obs"]
        self.title(f, "OBS Studio")
        self.text(f, "In OBS Studio, open Tools → WebSocket Server Settings. Enable the WebSocket server and keep password authentication enabled.")
        self.text(f, "Buddy only connects to OBS on this PC. Testing the connection does not begin recording or streaming.")
        self.obs_port = self.tk.StringVar(value="4455")
        self.obs_password = self.tk.StringVar()
        try:
            old = ProtectedStore("obs").load()
            if old.get("port"):
                self.obs_port.set(str(old["port"]))
        except Exception: pass
        for label,var,secret in (("WebSocket port",self.obs_port,False),("OBS password",self.obs_password,True)):
            r=self.row(f)
            self.ttk.Label(r,text=label,width=19).pack(side="left")
            self.ttk.Entry(r,textvariable=var,width=32,show="*" if secret else "").pack(side="left")
        self.obs_status = self.status_line(f, "Saved OBS settings available; test the connection." if ProtectedStore("obs").path.exists() else "OBS connection is optional.")
        r=self.row(f)
        def save():
            if "obs" in self.jobs: return
            try: port=int(self.obs_port.get())
            except ValueError:
                self.obs_status.set("Enter a valid numeric port.")
                return
            password=self.obs_password.get()
            self.obs_password.set("")
            self.task("obs","Checking and saving OBS connection…",lambda: save_obs(port,password),self.obs_status)
        self.btn(r,"Connect and save",save)
        self.btn(r,"Test connection",lambda:self.task("obs","Checking OBS…",lambda:OBSControl().request("obs_test"),self.obs_status))
        self.btn(r,"Forget OBS",lambda:self.forget("obs",self.obs_status,"OBS"))
        self.text(f, "The local OBS connection can be tested here. Recording or streaming is never started automatically.",style="Muted.TLabel")

    def build_deck(self):
        f = self.page_content["deck"]
        self.title(f, "Quick Deck")
        self.text(f, "Select actions, names, colors and local apps for all eight tiles. Save once and your connected Buddy uses this PC-owned layout.")
        try: tiles = self.deck.load() or default_tiles()
        except Exception: tiles = default_tiles()
        grid = self.ttk.Frame(f); grid.pack(fill="both", expand=True)
        for col, label in enumerate(("Tile","Action","Name (optional)","Color","Local app")):
            self.ttk.Label(grid,text=label).grid(row=0,column=col,sticky="w",padx=4)
        self.deck_rows=[]
        from tkinter import filedialog
        for i, tile in enumerate(tiles):
            action=self.tk.StringVar(value=ACTIONS[tile["action"]])
            label=self.tk.StringVar(value=tile["label"])
            color=self.tk.StringVar(value=COLORS[tile["color"]])
            app=self.tk.StringVar(value=tile["app"])
            self.deck_rows.append((action,label,color,app))
            self.ttk.Label(grid,text=str(i+1)).grid(row=i+1,column=0,padx=4,sticky="w")
            self.ttk.Combobox(grid,textvariable=action,values=ACTIONS,state="readonly",width=21).grid(row=i+1,column=1,sticky="ew",padx=4,pady=4)
            self.ttk.Entry(grid,textvariable=label,width=20).grid(row=i+1,column=2,sticky="ew",padx=4,pady=4)
            self.ttk.Combobox(grid,textvariable=color,values=COLORS,state="readonly",width=11).grid(row=i+1,column=3,padx=4,pady=4)
            button=self.ttk.Button(grid,text=(Path(tile["app"]).name[:18] if tile["app"] else "Choose EXE"))
            def choose(action=action,app=app,button=button,label=label):
                path=filedialog.askopenfilename(parent=self.root,title="Choose a local Windows application",filetypes=[("Windows application","*.exe")])
                if path:
                    app.set(path);action.set(ACTIONS[12]);button.configure(text=Path(path).name[:18])
                    if not label.get(): label.set(Path(path).stem.encode("utf-8")[:24].decode("utf-8",errors="ignore"))
            button.configure(command=choose)
            button.grid(row=i+1,column=4,padx=4,pady=4,sticky="ew")
        grid.columnconfigure(1,weight=2);grid.columnconfigure(2,weight=2)
        self.deck_status=self.status_line(f,"PC-managed deck ready." if ProtectedStore("deck").path.exists() else "Using on-device deck until you save.")
        def save():
            try:
                self.deck.save([{"action":ACTIONS.index(a.get()),"label":l.get().strip(),
                                 "color":COLORS.index(c.get()),"app":p.get()} for a,l,c,p in self.deck_rows])
                self.deck_status.set("Deck saved. Buddy updates automatically when connected.")
            except Exception as exc:
                self.deck_status.set(str(exc) if isinstance(exc, DeckError) else "Unable to save deck.")
        r=self.row(f)
        self.btn(r,"Save quick deck",save)
        self.btn(r,"Return control to Buddy",lambda:self.forget("deck",self.deck_status,"PC deck layout"))

    def build_ai(self):
        f = self.page_content["ai"]
        self.title(f, "AI providers")
        self.text(f, "Optional provider keys stay encrypted on this PC. BOER Buddy does not require a subscription; provider quotas and fees are separate.")
        from ai_providers import AIProviderBridge
        bridge=AIProviderBridge()
        for provider, name in (("gemini","Google Gemini"),("claude","Anthropic Claude")):
            self.text(f,name)
            key=self.tk.StringVar()
            r=self.row(f)
            self.ttk.Entry(r,textvariable=key,show="*",width=42).pack(side="left",padx=(0,8))
            initial=bridge.status(provider)
            status=self.status_line(f, str(initial.get("status","Not configured")))
            def save(provider=provider,key=key,status=status):
                if provider in self.jobs:return
                secret=key.get().strip()
                key.set("")
                if not secret:
                    status.set("Paste your provider API key.")
                    return
                def configure():
                    return str(bridge.configure(provider,secret).get("status","Configured"))
                self.task(provider,"Checking provider and saving key…",configure,status)
            self.btn(r,"Connect",save)
            self.btn(r,"Forget",lambda provider=provider,status=status:self.forget(provider,status,provider.title()))

    def build_screen(self):
        f = self.page_content["screen"]
        self.title(f, "Screen awareness")
        self.text(f, "Off by default. Explicit captures require review and approval in Buddy. Local vision needs a configured model. Offline text reading uses Windows itself, with no model or account.")
        from screen_awareness import load_config, save_config, local_vision_status
        try: cfg=load_config()
        except Exception: cfg={}
        enabled=self.tk.BooleanVar(value=bool(cfg.get("enabled",False)))
        base=self.tk.StringVar(value=cfg.get("base","http://127.0.0.1:1234/v1"))
        model=self.tk.StringVar(value=cfg.get("model",""))
        self.ttk.Checkbutton(f,text="Allow reviewed screen captures",variable=enabled).pack(anchor="w",pady=8)
        for label,var in (("Local API base",base),("Vision model",model)):
            r=self.row(f);self.ttk.Label(r,text=label,width=18).pack(side="left")
            self.ttk.Entry(r,textvariable=var,width=48).pack(side="left")
        status=self.status_line(f,"Screen awareness configured; test local model below." if enabled.get() else "Screen awareness disabled.")
        def save():
            try:
                save_config(enabled.get(),base.get().strip(),model.get().strip())
                status.set("Settings saved. Test your model below; capture still requires review." if enabled.get() else "Screen awareness disabled.")
            except ValueError as exc: status.set(str(exc))
            except Exception: status.set("Could not save screen settings.")
        r=self.row(f);self.btn(r,"Save screen settings",save)
        def test():
            endpoint,model_id=base.get().strip(),model.get().strip()
            self.task("screen-check","Checking local model list (no screenshot)…",
                      lambda: local_vision_status(endpoint,model_id),status)
        self.btn(r,"Test local model",test)
        self.text(f,"In Buddy, ask a screen question or open Chat > Screen. Choose Primary, Active (focused window's monitor), or All; capture and review before sending.")
        self.text(f,"The panel's small review sends only its preview pixels. For fine text, review the exact higher-detail image locally here.")
        target=self.tk.StringVar(value="Primary")
        row=self.row(f)
        self.ttk.Combobox(row,textvariable=target,values=("Primary","Active","All"),state="readonly",width=12).pack(side="left")
        self.btn(row,"Detailed review (3-sec capture)",lambda:self.detailed_screen_review(target.get().lower(),status))
        self.btn(row,"Read text offline",lambda:self.detailed_screen_review(target.get().lower(),status,text_only=True))

    def detailed_screen_review(self,target,status,text_only=False):
        """Explicit, one-time reviewed desktop capture; no temporary files."""
        from screen_awareness import DetailedReview, LocalTextReview, ScreenError, EXPIRES_IN, load_config
        from io import BytesIO
        from PIL import Image, ImageTk
        if "screen-detail" in self.jobs or "screen-detail-answer" in self.jobs:
            return
        if not text_only and not load_config()["enabled"]:
            status.set("Enable and save Screen awareness before capturing.")
            return
        if target not in ("primary","active","all"):
            return
        self.jobs.add("screen-detail")
        review=LocalTextReview() if text_only else DetailedReview()
        status.set("Capturing the selected display in 3 seconds. Switch to the app you want to review.")
        self.root.withdraw()
        def begin():
            if self.closing:
                self.jobs.discard("screen-detail")
                review.clear()
                return
            try:
                review.capture(target)
                with Image.open(BytesIO(review.preview())) as source:
                    source.load()
                    image=source.copy()
            except ScreenError as exc:
                self.jobs.discard("screen-detail");review.clear();self.root.deiconify();status.set(str(exc));return
            except Exception:
                self.jobs.discard("screen-detail");review.clear();self.root.deiconify();status.set("Detailed capture failed. Check the Windows desktop.");return
            self.root.deiconify()
            window=self.tk.Toplevel(self.root)
            window.title("Review exact screen image • local only")
            window.geometry(f"{min(1050,max(1,window.winfo_screenwidth()-42))}x{min(720,max(1,window.winfo_screenheight()-64))}")
            window.minsize(580,410)
            window.transient(self.root)
            self.text(window,"Selected display: "+target.capitalize()+". Scroll to review the exact image at native size. Nothing is sent until you approve; expires in 60 seconds.")
            frame=self.ttk.Frame(window);frame.pack(fill="both",expand=True)
            canvas=self.tk.Canvas(frame,background="#151021")
            sx=self.ttk.Scrollbar(frame,orient="horizontal",command=canvas.xview)
            sy=self.ttk.Scrollbar(frame,orient="vertical",command=canvas.yview)
            canvas.configure(xscrollcommand=sx.set,yscrollcommand=sy.set)
            canvas.grid(row=0,column=0,sticky="nsew");sy.grid(row=0,column=1,sticky="ns");sx.grid(row=1,column=0,sticky="ew")
            frame.columnconfigure(0,weight=1);frame.rowconfigure(0,weight=1)
            photo=ImageTk.PhotoImage(image,master=window)
            canvas.photo=photo
            canvas.create_image(0,0,image=photo,anchor="nw")
            canvas.configure(scrollregion=(0,0,image.width,image.height))
            image.close()
            question=self.tk.StringVar(value="What is on my screen? Help me understand it.")
            entry=self.ttk.Entry(window,textvariable=question)
            if not text_only: entry.pack(fill="x",padx=10,pady=6)
            confirmed=self.tk.BooleanVar(value=False)
            self.ttk.Checkbutton(window,text=("I reviewed this image and approve local text recognition; no network or clipboard" if text_only else "I reviewed this exact image and approve sending it to my local model"),variable=confirmed).pack(anchor="w",padx=10,pady=4)
            result=self.tk.StringVar(value="Preview ready. No image sent.")
            self.ttk.Label(window,textvariable=result,wraplength=950).pack(fill="x",padx=10,pady=4)
            # Keep text in the ephemeral review window; never put it in the
            # assistant transcript, desktop status, clipboard or history.
            if text_only:
                text_view=self.tk.Text(frame,wrap="word",state="disabled",height=16)
                text_scroll=self.ttk.Scrollbar(frame,orient="vertical",command=text_view.yview)
                text_view.configure(yscrollcommand=text_scroll.set)
                def show_text():
                    if not active["value"]: return
                    canvas.grid_remove();sx.grid_remove();sy.grid_remove()
                    text_view.grid(row=0,column=0,sticky="nsew")
                    text_scroll.grid(row=0,column=1,sticky="ns")
                    text_view.configure(state="normal")
                    text_view.delete("1.0","end")
                    text_view.insert("1.0",result.get())
                    text_view.configure(state="disabled")
                    result.set("Local text recognition complete. Close to discard the result.")
            active={"value":True,"sent":False}
            def close():
                if active["value"]:
                    active["value"]=False
                    self.jobs.discard("screen-detail")
                    review.clear()
                    canvas.delete("all")
                    canvas.photo=None
                    result.set("")
                    window.destroy()
            def expire():
                if active["value"] and not active["sent"]:
                    close()
                    status.set("Detailed preview expired; capture again.")
            def send():
                if active["sent"]:
                    return
                q=question.get().strip()
                if not q or len(q)>1500 or not confirmed.get():
                    result.set("Explicitly approve the reviewed image." if text_only else "Enter a question and explicitly approve the reviewed image.")
                    return
                active["sent"]=True
                # Remove the preview from the GUI immediately. DetailedReview
                # consumes the JPEG before its one local model request.
                canvas.delete("all");canvas.photo=None
                entry.configure(state="disabled")
                result.set("Reading text on this PC…" if text_only else "Asking your local model…")
                status.set("Reading reviewed text using Windows locally." if text_only else "Reviewed image submitted to the configured local model.")
                def task():
                    try:
                        return review.ask(q,True)
                    except ScreenError as exc:
                        return str(exc)
                    finally:
                        review.clear()
                def finished(_ok):
                    if not active["value"]:
                        result.set("")
                        return
                    if text_only: show_text()
                    status.set("Detailed request finished; the preview was discarded.")
                self.task("screen-detail-answer","Reading text on this PC…" if text_only else "Asking your local model…",task,result,finished)
            controls=self.ttk.Frame(window);controls.pack(fill="x",padx=10,pady=6)
            self.btn(controls,"Read reviewed text" if text_only else "Send reviewed image",send)
            self.btn(controls,"Discard / close",close)
            window.protocol("WM_DELETE_WINDOW",close)
            window.after(EXPIRES_IN*1000,expire)
            window.lift()
            status.set("Local text preview opened. Nothing has been recognized or sent." if text_only else "Detailed review opened. The local model has not received an image.")
        self.root.after(3000,begin)


    def build_voice(self):
        from local_voice import STT, TTS, LocalSpeech, load_selection, save_selection, install, estimated_download, tts_available
        from audio import AudioError
        from tkinter import messagebox
        f=self.page_content["voice"]
        self.title(f,"Natural local voice")
        self.text(f,"Whisper improves speech recognition, including short requests. Whisper and all seven Pocket voices are included with this Windows package. Alba is recommended and is the fresh-profile default; Kokoro and Piper remain optional. They run on this PC without a cloud account or GPU. Nothing downloads to use included voices. Other voice packs or repairs require an explicit Install & use.")
        selected=load_selection()
        stt=self.tk.StringVar(value=STT[selected["stt"]])
        tts=self.tk.StringVar(value=TTS[selected["tts"]])
        selectors=[]
        for label,choice,values in (("Recognition",stt,STT),("Spoken replies",tts,TTS)):
            row=self.row(f)
            self.ttk.Label(row,text=label,width=18).pack(side="left")
            combo=self.ttk.Combobox(row,textvariable=choice,values=list(values.values()),state="readonly",width=41)
            combo.pack(side="left");selectors.append(combo)
        status=self.status_line(f,"")
        def keys():
            return next(k for k,v in STT.items() if v==stt.get()),next(k for k,v in TTS.items() if v==tts.get())
        def readiness():
            current=LocalSpeech().backend_status()
            recognizer,voice=keys()
            speech_mb=estimated_download(recognizer,"windows")/1_000_000
            voice_mb=estimated_download("windows",voice)/1_000_000
            status.set("Active: "+current["stt_engine"]+" • "+current["tts_engine"]+
                       (". "+current["voice_pack_error"] if current["voice_pack_error"] else "")+
                       f"\nRecognition: {speech_mb:.0f} MB · Replies: {voice_mb:.0f} MB pending download. Close this window to leave the PC link running.")
        def settings_save():
            if "voice" in self.jobs:return
            try:
                save_selection(*keys())
                readiness()
            except ValueError as e: status.set(str(e))
            except Exception: status.set("Could not save local voice settings.")
        def setup():
            if "voice" in self.jobs:return
            recognizer,voice=keys();count=estimated_download(recognizer,voice)
            if count and not messagebox.askyesno(TITLE,f"Download {count/1_000_000:.0f} MB of verified local voice files? Audio is never uploaded by these engines.",parent=self.root):return
            def task():
                try:install(recognizer,voice)
                except ValueError:raise
                except Exception:raise ValueError("Voice pack could not download. Check internet and disk space; retry.") from None
                return "Local voice ready. No model is kept loaded between requests."
            self.task("voice","Downloading and verifying selected voice packs…",task,status,lambda ok:readiness() if ok else None)
        def preview():
            if "voice" in self.jobs:return
            # Preview an installed selection without altering the active configuration.
            recognizer,voice=keys()
            if voice!="windows" and not tts_available(voice):
                status.set("Install the selected voice first; preview never downloads a model.");return
            def task():
                speech=LocalSpeech(selection_override={"stt":recognizer,"tts":voice})
                try:speech.play_audio(speech.synthesize("Hey! Yeah, I get what you mean. Let's figure this out together. What do you want to tackle first?"))
                except Exception:raise ValueError("Could not play voice preview; check Windows sound output.") from None
                return speech.last_error or "Played the selected voice. Saved voice is unchanged."
            self.task("voice","Preparing voice preview…",task,status)
        row=self.row(f)
        self.btn(row,"Install & use",setup);self.btn(row,"Use selected installed packs",settings_save)
        row=self.row(f)
        self.btn(row,"Preview selected voice",preview);self.btn(row,"Check status",readiness)
        self.text(f,"Windows speech remains available. Included Whisper/Pocket assets stay beside Buddy; optional packs and settings use the current Windows user's AppData. Models run only when needed. All seven Pocket presets share the included model; Kokoro voices share an optional pack. Preview a voice before changing your active selection.",style="Muted.TLabel")
        for combo in selectors:combo.bind("<<ComboboxSelected>>",lambda *_:readiness())
        readiness()


def single_instance(updates=False):
    """A second launch signals the existing manager to reveal its window."""
    import ctypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    kernel.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
    handle = kernel.CreateMutexW(None, False, "Local\\BOERBuddyPCManager")
    existed = ctypes.get_last_error() == 183
    if not handle:
        raise RuntimeError("Unable to initialize the PC Manager")
    kernel.CreateEventW.restype = ctypes.c_void_p
    kernel.CreateEventW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_wchar_p)
    wake_event = kernel.CreateEventW(None, False, False, "Local\\BOERBuddyPCShow")
    if not wake_event:
        kernel.CloseHandle(ctypes.c_void_p(handle))
        raise RuntimeError("Unable to initialize the PC Manager window")
    wake_updates = kernel.CreateEventW(None, False, False, "Local\\BOERBuddyPCUpdates")
    if not wake_updates:
        kernel.CloseHandle(ctypes.c_void_p(wake_event))
        kernel.CloseHandle(ctypes.c_void_p(handle))
        raise RuntimeError("Unable to initialize the update window")
    if existed:
        kernel.SetEvent(ctypes.c_void_p(wake_updates if updates else wake_event))
        user32 = ctypes.windll.user32
        user32.FindWindowW.restype = ctypes.c_void_p
        user32.FindWindowW.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p)
        hwnd = user32.FindWindowW(None, TITLE)
        if hwnd:
            user32.ShowWindow(ctypes.c_void_p(hwnd), 9)
            user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
        kernel.CloseHandle(ctypes.c_void_p(wake_updates))
        kernel.CloseHandle(ctypes.c_void_p(wake_event))
        kernel.CloseHandle(ctypes.c_void_p(handle))
        return None
    return handle, wake_event, wake_updates


def main():
    parser=argparse.ArgumentParser(description=TITLE)
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--spotify", action="store_true")
    group.add_argument("--obs", action="store_true")
    group.add_argument("--voice", action="store_true")
    group.add_argument("--updates", action="store_true")
    group.add_argument("--self-test",action="store_true",help="Check packaged UI dependencies without services or accounts")
    args=parser.parse_args()
    if sys.platform!="win32":
        return 1
    import tkinter as tk
    if args.self_test:
        import pystray
        from PIL import Image
        from deck_layout import normalize
        from ai_providers import AIProviderBridge
        from screen_awareness import ScreenAwareness, local_screen_text, encode_detailed
        from PIL import ImageDraw, ImageFont
        import os
        with Image.new("RGB",(1000,350),"white") as image:
            font=ImageFont.truetype(os.path.join(os.environ["WINDIR"],"Fonts","arial.ttf"),64)
            ImageDraw.Draw(image).text((30,80),"BOER BUDDY 2468",font=font,fill="black")
            assert "BOER BUDDY 2468" in local_screen_text(encode_detailed(image)).upper()
        assert len(normalize(default_tiles()))==8 and Image.new("RGB",(8,8)).size==(8,8)
        assert tk.TkVersion>=8.6
        root=tk.Tk()
        root.withdraw()
        try:
            manager = Manager(root,test=True, initial="updates")
            assert manager.pages["updates"] and manager.tabs.select() == str(manager.pages["updates"])
            manager.updates.close()
            root.update_idletasks()
        finally:
            root.destroy()
        return 0
    instance=single_instance(args.updates)
    if instance is None:
        return 0
    mutex, wake_event, wake_updates=instance
    root=tk.Tk()
    Manager(root,initial="spotify" if args.spotify else "obs" if args.obs else "voice" if args.voice else "updates" if args.updates else "",wake_event=wake_event,wake_updates=wake_updates)
    root.mainloop()
    import ctypes
    ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(wake_updates))
    ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(wake_event))
    ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(mutex))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
