"""Start the real frozen Windows PC helper against an isolated user profile.

Exercises the actual panel routes without hardware, credentials, downloads,
microphone capture, or playback. Voice synthesis is covered separately by the
packaged offline inference test.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import psutil
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, ProxyHandler

exe=Path(sys.argv[1]).resolve()
assert exe.is_file()
with socket.socket() as sock:
    sock.bind(("127.0.0.1",0))
    port=sock.getsockname()[1]
base=f"http://127.0.0.1:{port}"
opener=build_opener(ProxyHandler({}))
def request(path,payload=None):
    req=Request(base+path,data=None if payload is None else json.dumps(payload).encode(),
                headers={"Content-Type":"application/json"})
    with opener.open(req,timeout=20) as response:
        raw=response.read()
        return raw if response.headers.get_content_type()=="application/octet-stream" else json.loads(raw)

# Browser launch is an intentional part of this frozen test. Windows may start
# Edge outside the helper process tree, with the fixture's private LOCALAPPDATA.
# Close only newly started browser processes proven to belong to this exact
# synthetic profile; never terminate a previously running/user browser.
def close_fixture_browser(directory, before):
    root=os.path.normcase(os.path.abspath(directory))
    browser_names={"msedge.exe","msedgewebview2.exe","chrome.exe","firefox.exe","brave.exe"}
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        matches=[]
        for candidate in psutil.process_iter(["name","create_time","cmdline"]):
            try:
                if candidate.info["name"].lower() not in browser_names or (candidate.pid,candidate.info["create_time"]) in before:
                    continue
                args=candidate.info["cmdline"] or []
                env=candidate.environ()
                local=next((v for k,v in env.items() if k.lower()=="localappdata"),"")
                inherited=bool(local) and os.path.normcase(os.path.abspath(local))==root
                explicit=any(a.lower().startswith("--user-data-dir=") and os.path.normcase(os.path.abspath(a.split("=",1)[1].strip('"'))).startswith(root+os.sep) for a in args)
                if inherited or explicit:
                    matches.append(candidate)
            except (psutil.Error, OSError, AttributeError):
                continue
        if not matches:
            return
        for candidate in matches:
            try: candidate.kill()
            except psutil.Error: pass
        psutil.wait_procs(matches,timeout=3)
        time.sleep(.2)

before_browsers={(p.pid,p.info["create_time"]) for p in psutil.process_iter(["create_time"])}
with tempfile.TemporaryDirectory(prefix="BOER Panel E2E ") as directory:
    profile=Path(directory)
    state=profile/"BOER-AI"
    state.mkdir()
    pixels=bytes([140,68,193,255])*64*64
    (state/"avatar.skin").write_bytes(b"BSK1"+bytes([64])+pixels)
    (state/"settings.json").write_text(json.dumps({"skinName":"Panel Test","skinSlim":True}),encoding="utf-8")
    env=dict(os.environ,LOCALAPPDATA=directory,HF_HUB_OFFLINE="1",HTTP_PROXY="http://127.0.0.1:9",HTTPS_PROXY="http://127.0.0.1:9")
    log=profile/"helper.log"
    with log.open("wb") as output:
        proc=subprocess.Popen([str(exe),"--port",str(port),"--windows-voice","--usb-port","off","--parent-pid",str(os.getpid())],
                              stdout=output,stderr=subprocess.STDOUT,env=env,cwd=exe.parent)
        try:
            deadline=time.monotonic()+45
            while True:
                try:
                    assert request("/pc/status")["protocol"]==4
                    break
                except (URLError,OSError):
                    if proc.poll() is not None or time.monotonic()>deadline:
                        raise AssertionError("Packaged helper did not start")
                    time.sleep(.3)
            assert request("/avatar/skin")==b"BSK2"+bytes([64,1,10])+b"Panel Test"+pixels
            for bad in ("/avatar/skin?path=settings.json","/avatar/skin/settings.json"):
                try:request(bad)
                except HTTPError as error:assert error.code==404
                else:raise AssertionError("Unexpected arbitrary-file route admitted")
            if "--require-rust" in sys.argv:
                assert request("/pc/status")["native_core"]["metrics"] is True
            status=request("/status")
            assert 1600000000<=status["clock_epoch"]<=2145916800
            assert -720<=status["clock_offset_minutes"]<=840
            assert status["pc_activity"] in ("active","idle","unknown")
            for intent in ("apps","foreground","game","system","overview","media"):
                response=request("/pc/awareness",{"intent":intent})
                assert isinstance(response.get("answer"),str) and response["answer"]
            for body in ({"intent":"shell"},{"intent":"apps","path":"settings.json"}):
                try: request("/pc/awareness",body)
                except HTTPError as error: assert error.code==404
                else: raise AssertionError("PC awareness accepted arbitrary action")
            # Test the actual frozen room bridge and bundled browser assets using synthetic room data.
            layout={"roomSchema":1,"customRoom":True,"roomSlot":0,"rooms":[[0,0,[1,100,110,2,1]],[1,2],[3,4]]}
            session=request("/room/editor/start",layout)
            assert session["url"].startswith("http://127.0.0.1:8766/#") and len(session["session"])==32
            key=session["url"].split("#",1)[1]
            assert request("/room/editor/pending",{"session":session["session"]})=={"pending":False}
            local="http://127.0.0.1:8766"
            with opener.open(local+"/",timeout=5) as page:
                assert b"Room Studio" in page.read()
            with opener.open(local+"/studio.js",timeout=5) as script:
                assert script.headers.get_content_type()=="text/javascript" and len(script.read())>100
            with opener.open(local+"/room-art.js",timeout=5) as script:
                assert script.headers.get_content_type()=="text/javascript" and b"render" in script.read()
            room_headers={"X-Boer-Room-Key":key,"Origin":local,"Content-Type":"application/json"}
            with opener.open(Request(local+"/room/current",headers=room_headers),timeout=5) as reply:
                assert json.load(reply)["layout"]==layout
            layout["roomSlot"]=2
            layout["rooms"][2].append([4,150,120,3,1])
            with opener.open(Request(local+"/room/apply",data=json.dumps(layout).encode(),headers=room_headers),timeout=5) as reply:
                assert reply.status==200
            assert request("/room/editor/pending",{"session":session["session"]})=={"pending":True,"layout":layout}
            try: request("/room/editor/pending",{"session":session["session"]})
            except HTTPError as error: assert error.code==404
            else: raise AssertionError("Room session reused")
            print("PASS frozen PC room editor: bundled website assets, scoped authorized update and one-shot native handoff")
            voices=request("/voice/preferences")
            assert voices["selected"]=="pocket_alba" and voices["supported"]
            assert len(voices["voices"])==7 and all(v["ready"] for v in voices["voices"])
            selected=request("/voice/preferences",{"action":"select","voice":"pocket_anna"})
            assert selected["selected"]=="pocket_anna"
            selection=json.loads((state/"voice-packs"/"selection.json").read_text(encoding="utf-8"))
            assert selection=={"stt":"whisper","tts":"pocket_anna"}
            print("PASS frozen PC helper: avatar bytes, route boundary, clock, coarse presence, seven bundled voices and preference persistence")
        except Exception:
            output.flush()
            print(log.read_text(errors="replace")[-4000:])
            raise
        finally:
            if proc.poll() is None:
                subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True,check=False)
                proc.wait(timeout=15)
            close_fixture_browser(directory,before_browsers)
