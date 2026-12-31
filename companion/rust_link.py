"""Opt-in Rust transport for Build 38's same Python feature service.
No application data or installed binaries are modified. The child receives a
one-run random auth key only via its environment, not in arguments or logs.
"""
from pathlib import Path
import os
import secrets
import subprocess
import threading

class RustLink:
    def __init__(self, service, executable, port='auto'):
        self.service, self.exe, self.selection = service, Path(executable).resolve(), str(port)
        self._connected = False
        self._status = 'Rust USB not started'
        self._stop = threading.Event()
        self._worker = self._server = self._proc = self._http_thread = None
    @property
    def connected(self):
        return self._connected and self._proc is not None and self._proc.poll() is None
    @property
    def status(self):
        return self._status
    def start(self):
        if self._worker or self.selection.lower()=='off': return
        if not self.exe.is_file(): raise FileNotFoundError('Rust USB executable not found')
        from boer_pc import serve
        key=secrets.token_hex(16)
        # Dedicated authenticated listener; never exposes the sidecar to LAN.
        server=serve('127.0.0.1', 0, {'127.0.0.1'}, self.service, key)
        self._server=server
        self._http_thread=threading.Thread(target=server.serve_forever, name='BoerRustInternalHTTP', daemon=True)
        self._http_thread.start()
        self._stop.clear()
        env=os.environ.copy(); env['BOER_RUST_PANEL_KEY']=key
        # The non-inheritable write end belongs to this companion; EOF on the
        # child's stdin signals even an abrupt parent exit, not just stop().
        env['BOER_RUST_PARENT_PIPE']='1'
        try:
            self._proc=subprocess.Popen([str(self.exe), '--port', self.selection, '--backend-port', str(server.server_address[1])], env=env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except BaseException:
            self.stop();raise
        finally:
            env.pop('BOER_RUST_PANEL_KEY',None)
            env.pop('BOER_RUST_PARENT_PIPE',None)
        self._status='Rust USB searching for CrowPanel'
        self._worker=threading.Thread(target=self._monitor,name='BoerRustMonitor',daemon=True);self._worker.start()
    def _monitor(self):
        proc=self._proc
        try:
            for line in proc.stderr:
                if self._stop.is_set(): break
                if line.strip()==b'LINKED': self._connected=True;self._status='Rust USB linked'
                elif line.strip()==b'UNLINKED': self._connected=False;self._status='Rust USB disconnected; retrying'
        finally:
            self._connected=False
            if not self._stop.is_set(): self._status='Rust USB exited; restart experimental companion'
    def stop(self):
        self._stop.set();self._connected=False
        proc=self._proc
        if proc:
            if proc.stdin:
                try: proc.stdin.close()
                except OSError: pass
            if proc.poll() is None:
                # Let the native watchdog exit on EOF. Older explicit lab
                # executables may not implement it, so retain the kill fallback.
                try: proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    try: proc.terminate()
                    except ProcessLookupError: pass
                    try: proc.wait(timeout=3)
                    except subprocess.TimeoutExpired: proc.kill();proc.wait(timeout=3)
            if self._worker and self._worker is not threading.current_thread(): self._worker.join(2)
            if proc.stderr: proc.stderr.close()
        self._worker=self._proc=None
        if self._server:
            if self._http_thread and self._http_thread.is_alive(): self._server.shutdown();self._http_thread.join(2)
            self._server.server_close()
        self._http_thread=self._server=None
        self._status='Rust USB stopped'
