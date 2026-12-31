"""In-app update operations. No UI, arbitrary URLs, or background checks."""
import shutil
import tempfile
import threading
from app_updates import (CURRENT_VERSION, UpdateError, Cancelled, check_release,
                         stage_installer, launch_verified, store_install, publisher_ready,
                         staging_folder, cleanup_stale_staging)

class EmbeddedUpdates:
    def __init__(self):
        self.lock=threading.RLock()
        self.cancel=threading.Event()
        self.release=self.staged=None
        self.opened=False
        self.busy=False
        self.channel="stable"
        self.phase="idle"
        self.message="Choose Check for updates. Nothing downloads automatically."
        self.progress=0
        self.closed=False
        self.worker=None
        cleanup_stale_staging()

    def _discard(self):
        if self.staged and self.staged.state=="Trusted" and not self.opened:
            shutil.rmtree(self.staged.path.parent,ignore_errors=True)
        self.staged=None
        self.opened=False

    def snapshot(self):
        with self.lock:
            managed=store_install()
            return dict(current=CURRENT_VERSION, channel=self.channel,
                        phase="store" if managed else self.phase,
                        message="Microsoft Store manages these updates." if managed else self.message,
                        latest=self.release.version if self.release else "",
                        notes=self.release.notes[:1600] if self.release else "",
                        progress=self.progress,busy=self.busy,
                        verify=bool(not managed and not self.busy and self.phase in ("available","error-download") and self.release and self.release.url and publisher_ready()),
                        install=bool(not managed and not self.busy and self.staged and self.staged.state=="Trusted" and not self.opened))

    def action(self, body):
        if set(body)!={"action","channel"} or not isinstance(body["channel"],str) or body["channel"] not in ("stable","rc"):
            raise KeyError("Invalid update request")
        action=body["action"]
        if not isinstance(action,str) or action not in ("check","verify","install","cancel"):
            raise KeyError("Invalid update action")
        with self.lock:
            if self.closed or store_install():
                return self.snapshot()
            if action=="cancel":
                if self.busy:self.cancel.set()
                elif self.staged and not self.opened:
                    self._discard();self.phase="cancelled";self.message="Update cancelled."
                return self.snapshot()
            if self.busy:return self.snapshot()
            if action=="check":
                self._discard()
                self.release=None
                self.channel=body["channel"]
                self.progress=0
                self.phase="checking"
                self.message="Checking official releases..."
            elif body["channel"]!=self.channel:
                raise KeyError("Update channel changed; check again")
            elif action=="verify" and self.snapshot()["verify"]:
                self._discard()
                self.progress=0
                self.phase="downloading"
                self.message="Downloading and verifying SHA-256 and Windows publisher..."
            elif action=="install" and self.snapshot()["install"]:
                self.phase="installing"
                self.message="Rechecking trusted installer..."
            else: return self.snapshot()
            self.busy=True
            self.cancel=threading.Event()
            self.worker=threading.Thread(target=self._work,args=(action,self.cancel),daemon=True)
            self.worker.start()
            return self.snapshot()

    def _progress(self, done, total):
        with self.lock:self.progress=int(100*done/total)

    def _work(self, action, cancel):
        staged=None
        try:
            if action=="check":
                phase,release=check_release(self.channel,cancel)
                with self.lock:
                    self.release=release
                    self.phase=phase
                    self.message={"not-published":"No final releases published in this channel yet.",
                        "up-to-date":"No newer release available.",
                        "available":("Publisher signing is not configured. No installer downloaded." if not publisher_ready() else "New version available. Verify installer before installation.") if release and release.url else "No verifiable Windows installer is available."}[phase]
            elif action=="verify":
                staged=stage_installer(self.release,staging_folder(),cancel,self._progress)
                with self.lock:
                    self.staged=staged
                    self.phase="verified" if staged.state=="Trusted" else "blocked"
                    self.message="Checksum and approved Windows publisher verified." if staged.state=="Trusted" else "Installation blocked. "+staged.state
            else:
                launch_verified(self.staged,cancel)
                with self.lock:
                    self.opened=True
                    self.phase="opened"
                    self.message="Windows installer opened. Follow its normal installation prompts."
        except (UpdateError,OSError) as exc:
            with self.lock:
                self.phase="cancelled" if isinstance(exc,Cancelled) else "error-download" if action=="verify" else "error"
                self.message=str(exc) if isinstance(exc,UpdateError) else "Update verification failed safely."
        except Exception:
            with self.lock:
                self.phase="error"
                self.message="Update operation failed safely."
        finally:
            with self.lock:
                if (cancel.is_set() or self.closed) and not self.opened:
                    self._discard()
                    self.phase="cancelled"
                    self.message="Update cancelled."
                self.busy=False

    def close(self):
        with self.lock:
            self.closed=True
            self.cancel.set()
            worker=self.worker
            if not self.busy:self._discard()
        if worker and worker is not threading.current_thread():
            worker.join(timeout=2) # bounded; stale partials swept on next startup
