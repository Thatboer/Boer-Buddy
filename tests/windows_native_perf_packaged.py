"""Actual Windows packaged BOER-PC entry point; no connected hardware/account/actions."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, ProxyHandler, build_opener
import psutil

assert sys.platform == "win32"
exe=Path(sys.argv[1]).resolve(strict=True)
with tempfile.TemporaryDirectory() as profile:
    env=dict(os.environ,LOCALAPPDATA=profile,XDG_CONFIG_HOME=profile)
    for flag, marker in (("--native-core-self-test","native core: PASS"),
                         ("--native-usb-self-test","native USB: PASS")):
        out=subprocess.run([str(exe),flag],env=env,capture_output=True,timeout=60,check=True)
        assert marker.lower().encode() in out.stdout.lower(),flag
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        port=s.getsockname()[1]
    url=f"http://127.0.0.1:{port}"
    opener=build_opener(ProxyHandler({}))
    start=time.perf_counter()
    child=subprocess.Popen([str(exe),"--usb-port","off","--port",str(port),
                            "--parent-pid",str(os.getpid())],
                           env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        def request(path,body=None):
            req=Request(url+path,None if body is None else json.dumps(body).encode(),
                        headers={"Content-Type":"application/json"})
            with opener.open(req,timeout=10) as response:
                return json.load(response)
        end=time.monotonic()+35
        while time.monotonic()<end:
            try: status=request("/pc/status");break
            except OSError:
                assert child.poll() is None,"Packaged helper exited"
                time.sleep(.05)
        else: raise TimeoutError("Packaged helper did not become ready")
        assert status["native_core"]["metrics"] is True and status["native_core"]["abi"]==1
        assert status["usb_connected"] is False and status["usb_status"]=="USB disabled"
        ready=(time.perf_counter()-start)*1000
        status=request("/status")
        for key in ("cpu","memory","disk"):
            assert type(status[key]) is int and 0<=status[key]<=100
        result=request("/pc/awareness",{"intent":"system"})
        assert all(x in result["answer"] for x in ("CPU:","RAM:","disk used:"))
        print(json.dumps({"packaged_helper_ready_ms":round(ready,3),
                          "native_metrics":True,"usb_disabled":True,
                          "native_self_tests":"PASS","real_packaged_awareness":"PASS"}))
    finally:
        try: descendants=psutil.Process(child.pid).children(recursive=True)
        except psutil.Error: descendants=[]
        for proc in reversed(descendants):
            try:proc.terminate()
            except psutil.Error:pass
        child.terminate()
        try:child.wait(timeout=5)
        except subprocess.TimeoutExpired:child.kill();child.wait()
        _,alive=psutil.wait_procs(descendants,timeout=5)
        for proc in alive:
            try:proc.kill()
            except psutil.Error:pass
