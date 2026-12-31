"""Native USB worker regression tests, no hardware or remote account required."""
import json
import os
import queue
import subprocess
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil
from test_wire import EXE, KEY, NONCE, ROOT

COMPANION = ROOT / 'legacy' / 'companion'
PARENT = r'''
import json, os, sys, time
sys.path.insert(0, sys.argv[1])
from rust_link import RustLink
link = RustLink(object(), sys.argv[2], 'COM9999' if sys.platform == 'win32' else '/dev/boer-test-no-device')
link.start()
print(json.dumps([os.getpid(), link._proc.pid]), flush=True)
while True:
    time.sleep(10)
'''


def active(process):
    try:
        return process.is_running() and process.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


def await_exit(process, timeout):
    end = time.monotonic() + timeout
    while active(process) and time.monotonic() < end:
        time.sleep(0.05)
    return not active(process)


class LifetimeTests(unittest.TestCase):
    def test_normal_shutdown_closes_pipe_and_exits_cleanly(self):
        sys.path.insert(0, str(COMPANION))
        from rust_link import RustLink
        port = 'COM9999' if sys.platform == 'win32' else '/dev/boer-test-no-device'
        link = RustLink(object(), EXE, port)
        self.addCleanup(link.stop)
        link.start()
        child = link._proc
        self.assertIsNone(child.poll())
        self.assertIsNotNone(child.stdin)
        link.stop()
        self.assertEqual(child.returncode, 0)
        self.assertTrue(child.stdin.closed)
        self.assertTrue(child.stderr.closed)
        self.assertFalse(link.connected)
        self.assertIsNone(link._server)

    def test_worker_exits_when_real_parent_is_killed(self):
        proc = subprocess.Popen([sys.executable, '-c', PARENT, str(COMPANION), str(EXE)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        parent = worker = None
        lines = queue.Queue()
        threading.Thread(target=lambda: lines.put(proc.stdout.readline()), daemon=True).start()
        try:
            try:
                line = lines.get(timeout=15)
            except queue.Empty:
                self.fail('test parent did not publish worker PID')
            if not line:
                self.fail('test parent failed to launch worker: ' + proc.stderr.read())
            ppid, wpid = json.loads(line)
            parent, worker = psutil.Process(ppid), psutil.Process(wpid)
            self.assertEqual(worker.ppid(), parent.pid)
            self.assertTrue(active(worker), 'worker exited before parent')
            parent.kill()  # SIGKILL on Linux, TerminateProcess on Windows, not a graceful stop.
            self.assertTrue(await_exit(parent, 5), 'parent still running')
            self.assertTrue(await_exit(worker, 5), 'native worker survived parent death')
        finally:
            for process in (worker, parent):
                if process is not None and active(process):
                    try:
                        process.kill()
                    except psutil.NoSuchProcess:
                        pass
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=5)
            proc.stdout.close()
            proc.stderr.close()


class SlowReplyTests(unittest.TestCase):
    def test_46_second_local_response_survives_without_retry(self):
        calls = []
        body = b'{"ok":true}'

        class Delayed(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                calls.append((self.path, self.headers.get('X-Boer-Panel-Key'),
                              self.rfile.read(int(self.headers['Content-Length']))))
                time.sleep(46)
                try:
                    self.send_response(200)
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        with ThreadingHTTPServer(('127.0.0.1', 0), Delayed) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                request = (f'BUSB1 HELLO CROW5 {NONCE}\n'
                           f'BUSB1 REQ {NONCE} 1 P /v1/chat/completions 2\n{{}}').encode()
                # Lifetime signal must not consume the stdio-test protocol, even if inherited.
                env = dict(os.environ, BOER_RUST_PANEL_KEY=KEY, BOER_RUST_PARENT_PIPE='1')
                # Leave stdin open until receiving the complete reply; the protocol reader
                # can otherwise interpret EOF as an early disconnect after the request.
                with subprocess.Popen([str(EXE), '--port', 'stdio-test', '--backend-port',
                                       str(server.server_port)], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) as worker:
                    worker.stdin.write(request)
                    worker.stdin.flush()
                    replies = queue.Queue()
                    def read_reply():
                        try:
                            ready = worker.stdout.readline()
                            head = worker.stdout.readline()
                            if b' 200\n' not in head:
                                replies.put((ready, head, b'', b''))
                                return
                            data_header = worker.stdout.readline()
                            data = worker.stdout.read(int(data_header.split()[-1]))
                            end = worker.stdout.readline()
                            replies.put((ready, head, data, end))
                        except Exception as error:
                            replies.put(error)
                    threading.Thread(target=read_reply, daemon=True).start()
                    try:
                        result = replies.get(timeout=57)
                        if isinstance(result, Exception):
                            raise result
                        ready, head, data, end = result
                        self.assertTrue(ready.startswith(f'BUSB1 READY {NONCE} '.encode()))
                        self.assertEqual(head, f'BUSB1 HEAD {NONCE} 1 200\n'.encode())
                        self.assertEqual(data, body)
                        self.assertEqual(end, f'BUSB1 END {NONCE} 1\n'.encode())
                        self.assertEqual(calls, [('/v1/chat/completions', KEY, b'{}')])
                    finally:
                        worker.stdin.close()
                        try:
                            worker.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            worker.kill()
                            worker.wait(timeout=3)
            finally:
                server.shutdown()
                thread.join(timeout=3)


if __name__ == '__main__':
    unittest.main(verbosity=2)
