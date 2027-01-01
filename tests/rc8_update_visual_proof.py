"""Exercise the real Buddy UI in a disposable Windows runner, with no network or installer."""
from windows_room_persistence_e2e import launch,click,wait_for,settings,temporary,state,remove_fixture
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json,sys,threading,tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"companion"))
from app_updates import CURRENT_VERSION
import time
import ctypes
from ctypes import wintypes
from PIL import ImageGrab
def screenshot(hwnd,name):
    time.sleep(.5)
    user=ctypes.WinDLL("user32")
    user.GetClientRect.argtypes=(wintypes.HWND,ctypes.POINTER(wintypes.RECT))
    user.ClientToScreen.argtypes=(wintypes.HWND,ctypes.POINTER(wintypes.POINT))
    r=wintypes.RECT();assert user.GetClientRect(hwnd,ctypes.byref(r))
    origin=wintypes.POINT(0,0);assert user.ClientToScreen(hwnd,ctypes.byref(origin))
    out=Path("visual-proof");out.mkdir(exist_ok=True)
    with ImageGrab.grab(bbox=(origin.x,origin.y,origin.x+r.right,origin.y+r.bottom)) as image:
        assert image.width>400 and image.height>200 and len(image.getcolors(image.width*image.height))>100
        image.save(out/(name+".png"))
calls=[]
delay_status=False
status=dict(current=CURRENT_VERSION,latest="",channel="stable",phase="idle",message="Choose Check for updates",notes="",progress=0,busy=False,verify=False,install=False)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def reply(self,value):
        raw=json.dumps(value).encode()
        self.send_response(200);self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        if self.path=="/updates/status":
            calls.append(("status",""))
            if delay_status:time.sleep(1.2)
            self.reply(status)
        else:self.reply(dict(protocol=4,voice_protocol=3))
    def do_POST(self):
        data=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path=="/updates/action":
            calls.append((data["action"],data["channel"]))
            if data["action"]=="check":
                status.update(channel=data["channel"],phase="available",latest="0.40.0",notes="Fixture notes",message="New version available",verify=True)
            elif data["action"]=="verify":
                status.update(phase="blocked",progress=100,verify=False,message="Installation blocked. Unsigned")
            elif data["action"]=="cancel":status.update(phase="cancelled",busy=False,message="Cancelled")
            else:raise AssertionError("Unexpected update action")
        self.reply(status)
if __name__=="__main__":
    exe=Path(sys.argv[1]).resolve(strict=True)
    with tempfile.TemporaryDirectory(dir=state.parent) as root,ThreadingHTTPServer(("127.0.0.1",8768),Handler) as http:
        root=Path(root)
        for path in (settings,temporary):
            if path.exists():path.rename(root/path.name)
        th=threading.Thread(target=http.serve_forever,daemon=True);th.start()
        try:
            settings.write_text(json.dumps(dict(demo=False,voice=False,saver=0)))
            with launch(exe) as hwnd:
                click(hwnd,754,28)
                click(hwnd,374,91)
                wait_for(lambda:("status","") in calls,"Updates not opened in Buddy",15)
                click(hwnd,394,198)
                wait_for(lambda:("check","stable") in calls,"Stable check missing")
                wait_for(lambda: calls.count(("status",""))>=2,"No update status polling")
                screenshot(hwnd,"RC8-Embedded-Updates-Available-Fixture")
                click(hwnd,200,383)
                wait_for(lambda:("verify","stable") in calls,"Verify button didn't work")
                wait_for(lambda: calls.count(("status",""))>=3,"No blocked status polling")
                screenshot(hwnd,"RC8-Embedded-Updates-Blocked-Fixture")
                click(hwnd,586,383)
                assert not any(c[0]=="install" for c in calls)
                click(hwnd,142,198)
                click(hwnd,394,198)
                wait_for(lambda:("check","rc") in calls,"Explicit preview opt-in missing")
                # Busy status request in flight: Cancel must be queued rather than silently lost.
                status.update(busy=True,phase="checking",message="Checking")
                count=calls.count(("status",""))
                wait_for(lambda:calls.count(("status",""))>count,"No busy status poll")
                time.sleep(.4)
                count=calls.count(("status",""));delay_status=True
                wait_for(lambda:calls.count(("status",""))>count,"No delayed status poll")
                click(hwnd,650,198)
                wait_for(lambda:("cancel","rc") in calls,"Cancel lost during status")
                delay_status=False
                count=calls.count(("status",""))
                status["current"]="0.1.0"
                wait_for(lambda:calls.count(("status",""))>count,"No mismatch poll")
                time.sleep(.4)
                previous=list(calls)
                click(hwnd,394,198);click(hwnd,200,383)
                assert [c for c in calls[len(previous):] if c[0]!="status"]==[],"Stale helper allowed action"
                # No second Buddy window was needed; all actions used the original hwnd.
            print("PASS actual Buddy Windows UI: Stable check, verify unsigned block, preview opt-in")
        finally:
            http.shutdown()
            for path in (settings,temporary):
                remove_fixture(path)
                if (root/path.name).exists():(root/path.name).rename(path)
