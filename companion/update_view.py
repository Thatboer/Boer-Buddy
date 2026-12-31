"""Tk view for explicit user-controlled release checks."""
from __future__ import annotations

import queue
import shutil
import tempfile
import threading
import webbrowser

from app_updates import (CURRENT_VERSION, RELEASES, UpdateError, check_release,
                         stage_installer, launch_verified, store_install, publisher_ready, staging_folder, cleanup_stale_staging)


class UpdateView:
    def __init__(self, manager, frame):
        self.manager, self.frame = manager, frame
        self.confirm_action = ""
        self.tk, self.ttk = manager.tk, manager.ttk
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.running = False
        self.release = self.staged = None
        self.closed = False
        manager.title(frame, f"Updates • Version {CURRENT_VERSION}")
        self.managed = store_install()
        cleanup_stale_staging()
        if self.managed:
            manager.text(frame, "This installation is managed by Microsoft Store. Store handles trusted updates and version management.")
            manager.btn(manager.row(frame), "Open Microsoft Store updates",
                        lambda: webbrowser.open("ms-windows-store://downloadsandupdates"))
            return
        manager.text(frame, "Choose Stable for final versions, or explicitly opt in to release candidates and previews. No update installs automatically.")
        row = manager.row(frame)
        self.channel = self.tk.StringVar(value="Stable")
        self.choices = self.ttk.Combobox(row, textvariable=self.channel,
                                   values=("Stable", "Release candidates / previews"),
                                   state="readonly", width=30)
        self.choices.pack(side="left", padx=(0,8))
        self.choices.bind("<<ComboboxSelected>>", self.reset)
        self.check_button = manager.btn(row, "Check for updates", self.check)
        self.cancel_button = manager.btn(row, "Cancel", self.cancel.set)
        self.cancel_button.configure(state="disabled")
        self.status = manager.status_line(frame, "Not checked yet. No network request until you choose Check.")
        self.progress = self.ttk.Progressbar(frame, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(0,8))
        self.notes = self.tk.Text(frame, height=7, wrap="word", bg="#101016", fg="#f4f3f8",
                                  font=("Segoe UI",10), relief="flat", padx=8, pady=8)
        self.notes.pack(fill="both", expand=True)
        self.notes.configure(state="disabled")
        row = manager.row(frame)
        self.download_button = manager.btn(row, "Verify installer", self.download)
        self.install_button = manager.btn(row, "Install verified update", self.install)
        self.page_button = manager.btn(row, "Official release page", self.open_page)
        self.download_button.configure(state="disabled")
        self.install_button.configure(state="disabled",style="Primary.TButton")
        manager.text(frame, "Previous versions: retain your known-good installer, close Buddy before updating, and keep your data backup. Do not override Windows security warnings.", style="Muted.TLabel")
        if not manager.test:
            manager.root.after(100, self.tick)

    def reset(self, *_):
        if self.running:
            self.cancel.set()
        self.confirm_action = ""
        self.install_button.configure(text="Install verified update")
        self.page_button.configure(text="Official release page")
        self.release = None
        if self.staged and self.staged.state == "Trusted" and not getattr(self, "opened", False):
            shutil.rmtree(self.staged.path.parent, ignore_errors=True)
        self.staged = None
        self.download_button.configure(state="disabled")
        self.install_button.configure(state="disabled")
        self.progress["value"] = 0
        self.write_notes("")
        self.status.set("Select Check for updates to refresh this channel.")

    def write_notes(self, value):
        self.notes.configure(state="normal")
        self.notes.delete("1.0", "end")
        self.notes.insert("1.0", value)
        self.notes.configure(state="disabled")

    def begin(self, name, action):
        if self.running or self.closed:
            return
        self.running = True
        self.cancel = threading.Event()
        self.check_button.configure(state="disabled")
        self.choices.configure(state="disabled")
        self.cancel_button.configure(state="normal")
        self.download_button.configure(state="disabled")
        self.install_button.configure(state="disabled")
        def worker():
            try:
                self.events.put(("done", name, action()))
            except (UpdateError, OSError) as exc:
                self.events.put(("error", name, str(exc) if isinstance(exc, UpdateError)
                                 else "Could not complete update verification. Retry later."))
            except Exception:
                self.events.put(("error", name, "Update operation failed safely. Retry later."))
        threading.Thread(target=worker, daemon=True).start()

    def check(self):
        if self.running:
            return
        self.reset()
        channel = "stable" if self.channel.get() == "Stable" else "rc"
        self.status.set("Checking official BOER Buddy releases…")
        self.begin("check", lambda: check_release(channel, self.cancel))

    def download(self):
        if self.running or not self.release or not self.release.url or not publisher_ready():
            return
        release = self.release
        if self.staged and self.staged.state == "Trusted" and not getattr(self, "opened", False):
            shutil.rmtree(self.staged.path.parent, ignore_errors=True)
        self.staged = None
        self.opened = False
        self.progress["value"] = 0
        self.status.set("Downloading from GitHub and checking SHA-256…")
        self.begin("download", lambda: stage_installer(release, staging_folder(), self.cancel,
                    lambda done, total: self.events.put(("progress", done, total))))

    def install(self):
        if self.running or not self.staged or self.staged.state != "Trusted":
            return
        staged = self.staged
        if self.confirm_action != "install":
            self.confirm_action = "install"
            self.install_button.configure(text="Confirm trusted install")
            self.status.set(f"Version {staged.release.version}: keep a backup. Click Confirm to open normal Windows installer.")
            return
        self.confirm_action = ""
        self.install_button.configure(text="Install verified update")
        self.status.set("Re-checking hash and Windows signing identity…")
        self.begin("install", lambda: launch_verified(staged, self.cancel))

    def open_page(self):
        url = self.release.page if self.release else RELEASES
        if self.confirm_action != "page":
            self.confirm_action = "page"
            self.page_button.configure(text="Confirm open browser")
            self.status.set("Unsigned installers are not approved for installation.")
            return
        self.confirm_action = ""
        self.page_button.configure(text="Official release page")
        webbrowser.open(url)

    def tick(self):
        if self.closed:
            return
        while True:
            try:
                kind, name, result = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "progress":
                self.progress["value"] = min(100, 100 * name / result)
                continue
            self.running = False
            self.check_button.configure(state="normal")
            self.choices.configure(state="readonly")
            self.cancel_button.configure(state="disabled")
            if self.cancel.is_set():
                if name == "download" and kind == "done" and result.state == "Trusted":
                    shutil.rmtree(result.path.parent, ignore_errors=True)
                self.status.set("Update cancelled.")
            elif kind == "error":
                self.status.set(result)
            elif name == "check":
                status, release = result
                self.release = release
                if status == "not-published":
                    self.status.set("No final releases published in this channel yet.")
                elif status == "up-to-date":
                    self.status.set(f"No newer version available. Latest published: {release.version}.")
                else:
                    self.status.set(f"Version {release.version} available." +
                                    (" Publisher signing is not configured. No installer downloaded." if release.url and not publisher_ready() else " Official checksum available; publisher not yet verified." if release.url
                                     else " No verifiable Windows installer is available."))
                    if release.url and publisher_ready():
                        self.download_button.configure(state="normal")
                if release:
                    self.write_notes(release.notes or "No release notes supplied.")
            elif name == "download":
                self.staged = result
                if result.state == "Trusted":
                    self.status.set("SHA-256 and approved Windows publisher verified. Ready when you choose Install.")
                    self.install_button.configure(state="normal")
                else:
                    self.status.set("SHA-256 matched, but installation blocked. " + result.state)
            elif name == "install":
                self.opened = True
                self.status.set("Trusted installer opened. Complete installation in its own window.")
            if kind == "error" and name == "download" and self.release and self.release.url and publisher_ready():
                self.download_button.configure(state="normal")
            if kind == "error" and name == "install" and self.staged and self.staged.state == "Trusted":
                self.install_button.configure(state="normal")
        self.manager.root.after(100, self.tick)

    def close(self):
        self.closed = True
        self.cancel.set()
        if self.staged and self.staged.state == "Trusted":
            # Don't delete an installer that the normal Windows installer UI
            # may still be using; it lives in the user temp folder.
            if not getattr(self, "opened", False):
                shutil.rmtree(self.staged.path.parent, ignore_errors=True)
