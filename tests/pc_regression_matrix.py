"""Build 35 independent PC companion regression suite.

All Spotify/OBS/AI device responses are fixtures. No live account, media,
microphone, subprocess or stream side effect. Uses real Media/Service,
Handler.dispatch, ProtocolSession, config validation and store APIs.
Set BOER_QA_REPO to the checked-out source when running out of tree.
"""
import collections
import copy
import hashlib
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import time
import unittest
from email.message import Message
from itertools import product
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

ROOT=Path(os.getenv("BOER_QA_REPO",Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(ROOT/"companion"))
import boer_pc as pc
import spotify_player as spotify
import usb_link as usb
import ai_providers as ai
import deck_layout as deck
import integration_store as stores
import obs_control as obs
import local_voice as lv
from audio import Audio, AudioError, normalize_wake_phrase
from buddy_identity import APP_IDENTITY, VOICE_STYLE, instructions_for_voice

class Matrix(unittest.TestCase):
    pass

counts=collections.Counter()
def add(family, name, function, *args):
    # Every parameterized case gets a unique unittest test ID and independent result.
    index=counts[family]
    counts[family]+=1
    case_id=f"test_{family}_{index:03d}_{name}"
    assert not hasattr(Matrix,case_id)
    def test(self):
        function(self,*args)
    test.__doc__=None
    setattr(Matrix,case_id,test)

def device(value=37, **updates):
    d={"id":"local-speaker&+","volume_percent":value,"supports_volume":True,
       "is_restricted":False,"name":"Fixture"}
    d.update(updates)
    return {"device":d}
def volume_adapter():
    adapter=spotify.SpotifyVolume()
    adapter.data={"access_token":"test-token","expires_at":time.time()+3600}
    adapter.configured=Mock(return_value=True)
    return adapter

def check_write(t, call, expected, device_id):
    t.assertEqual(call.kwargs["method"],"PUT")
    t.assertEqual(call.kwargs["access_token"],"test-token")
    uri=urlsplit(call.args[0])
    t.assertEqual((uri.scheme,uri.netloc,uri.path),("https","api.spotify.com","/v1/me/player/volume"))
    t.assertEqual(parse_qs(uri.query),{"volume_percent":[str(expected)],"device_id":[device_id]})

def native_absolute(t,value,source):
    media=pc.Media()
    media.spotify=volume_adapter()
    media.windows_media=Mock(return_value={"source":source,"media_ready":True,"result":""})
    with patch("boer_pc.sys.platform","win32"), patch("spotify_player.request",side_effect=[device(),{}]) as req,patch("app_volume.windows_app_volume",side_effect=AssertionError("Windows mixer forbidden")) as mixer:
        result=media.status("volume",source,value)
    t.assertEqual((result["volume_kind"],result["app_volume"]),("spotify",value))
    t.assertEqual(req.call_count,2)
    t.assertEqual(req.call_args_list[0].args,(spotify.PLAYER,))
    check_write(t,req.call_args_list[1],value,"local-speaker&+")
    media.windows_media.assert_called_once_with("")
    mixer.assert_not_called()
for volume,source in product(range(101),("Spotify","Spotify.exe","SpotifyAB.SpotifyMusic_abcd!Spotify")):
    add("spotify_absolute",f"v{volume}",native_absolute,volume,source)

def relative(t,current,command):
    media=pc.Media();media.spotify=volume_adapter()
    source=r"C:\Program Files\Spotify\Spotify.exe"
    media.windows_media=Mock(return_value={"source":source,"media_ready":True,"result":""})
    expected=max(0,min(100,current+(5 if command=="louder" else -5)))
    with patch("boer_pc.sys.platform","win32"),patch("spotify_player.request",side_effect=[device(current),{}]) as req:
        result=media.status(command,source)
        t.assertEqual(media.spotify.volume(),(expected,"")) # cache tracks confirmed command
    t.assertEqual(result["app_volume"],expected)
    t.assertEqual(req.call_count,2);check_write(t,req.call_args_list[1],expected,"local-speaker&+")
for current,cmd in product(range(101),("louder","quieter")):
    add("spotify_relative",f"{cmd}_{current}",relative,current,cmd)

def spotify_guard(t, source, cmd, scenario):
    media=pc.Media();media.spotify=Mock();media.spotify.configured.return_value=scenario!="unset"
    media.spotify.volume.return_value=(41,"")
    expected="unrelated.exe" if scenario=="mismatch" else source
    media.windows_media=Mock(return_value={"source":source,"media_ready":scenario!="notready","result":""})
    with patch("boer_pc.sys.platform","win32"),patch("app_volume.windows_app_volume",side_effect=AssertionError("Mixer")) as mixer:
        result=media.status(cmd,expected,34 if cmd=="volume" else None)
    mixer.assert_not_called()
    is_spotify=source.lower().startswith("spotify")
    if not is_spotify or scenario in ("unset","notready"):
        media.spotify.volume.assert_not_called()
        t.assertIsNone(result["app_volume"])
    elif scenario=="mismatch":
        media.spotify.volume.assert_called_once_with(0)
        t.assertEqual(result["result"],"Player changed; try again")
for source,cmd,scenario in product(("Spotify.exe","SpotifyAB.SpotifyMusic_xyz!Spotify","chrome.exe","msedge.exe","vlc.exe","other.exe"),("louder","quieter","volume"),("unset","notready","mismatch")):
    add("spotify_guard",f"{cmd}_{scenario}",spotify_guard,source,cmd,scenario)

def invalid_device(t,bad):
    adapter=volume_adapter()
    with patch("spotify_player.request",return_value=bad) as req:
        value,error=adapter.volume(absolute=50)
    t.assertIsNone(value);t.assertTrue(error);req.assert_called_once()
for bad in ({}, {"device":None},{"device":[]},device(id=None),device(id=""),device(-1),device(101),device(True),device("50"),device(None),device(supports_volume=False),device(supports_volume=None),device(is_restricted=True), device(id=True), device(id=17), device(id={"target":"fake"}), device(id=["fake"]),device(id=" "),device(id="a\n"),device(id="x"*513)):
    add("spotify_failure","device",invalid_device,bad)

class MemoryStore:
    def __init__(self,doc=None):self.doc=doc or {};self.writes=0
    def load(self):return copy.deepcopy(self.doc)
    def save(self,doc):self.doc=copy.deepcopy(doc);self.writes+=1

def deck_case(t,action,color):
    tiles=deck.default_tiles()
    index=(action+color)%8
    tiles[index]={"action":action,"color":color,"label":f"Tile {action}:{color}","app":r"C:\Approved Apps\fixture.exe"}
    store=MemoryStore(); layout=deck.DeckLayout(store)
    # Path existence simulated; never launch an executable.
    with patch("deck_layout.sys.platform","linux"):
        layout.save(tiles)
    result=layout.public()
    t.assertEqual(store.writes,1)
    t.assertTrue(result["configured"])
    t.assertEqual(result["tiles"][index],{"action":action,"color":color,"label":tiles[index]["label"],"managed_app":action==12})
    t.assertNotIn("Approved Apps",json.dumps(result))
    t.assertEqual(len(result["revision"]),64)
    t.assertEqual(result["revision"],layout.public()["revision"])
for action,color in product(range(18),range(13)):
    add("deck_persistence",f"a{action}_c{color}",deck_case,action,color)

def deck_invalid(t,key,value,slot):
    tiles=deck.default_tiles()
    tiles[slot][key]=value
    if key=="app":tiles[slot]["action"]=12
    store=MemoryStore();layout=deck.DeckLayout(store)
    with t.assertRaises((deck.DeckError,UnicodeError)):
        layout.save(tiles)
    t.assertEqual(store.writes,0)
for key,values in (
    ("action",[-1,18,True,None,"3",1.0,{},[]]),
    ("color",[-1,13,True,None,"2",1.0,{},[]]),
    ("label",["a"*25,"é"*13,"control\n",None,42,["a"],"\x00"]),
    ("app",["rel.exe",r"\\server\share\fixture.exe",r"C:\folder\..\foo.exe",r"C:\foo.bat",r"C:\foo.txt:bar.exe","",None]),
):
    for value,slot in product(values,(0,7)):
        add("deck_validation",key,deck_invalid,key,value,slot)

TAG="1234567890abcdef"*2
def valid_chat(provider,turns,limit,voice,model):
    messages=[{"role":"user" if i%2==0 else "assistant","content":"Hello à 你好 " + str(i)} for i in range(turns)]
    return {"model":model,"messages":messages,"stream":True,"max_tokens":limit,
            "boer_connection_id":TAG,"boer_voice_mode":voice}

def ai_valid(t,provider,turns,limit,voice,model):
    body=valid_chat(provider,turns,limit,voice,model)
    actual=ai._validate_chat(provider,body)
    t.assertEqual(actual,(model,body["messages"],min(limit,ai.MAX_OUTPUT_TOKENS),TAG))
    identity=instructions_for_voice(APP_IDENTITY,body)
    t.assertEqual(identity,APP_IDENTITY+(VOICE_STYLE if voice else ""))
for provider,turns,limit,voice,variant in product(("gemini","claude"),(1,3,7,11),(1,ai.MAX_OUTPUT_TOKENS,ai.MAX_OUTPUT_TOKENS+1),(True,False),(0,1,2)):
    model=("",provider+"-fixture",provider+"-X.2_test")[variant]
    add("ai_valid",f"{provider}_t{turns}_l{limit}_voice{int(voice)}",ai_valid,provider,turns,limit,voice,model)

def ai_invalid(t,provider,key,value):
    body=valid_chat(provider,1,100,False,"")
    body[key]=value
    with t.assertRaises(ai.ProviderError) as e:
        ai._validate_chat(provider,body)
    t.assertIn(e.exception.status,(400,409,413))
for provider in ("gemini","claude"):
    for key,values in (
        ("tools",[[],{},None]),("temperature",[0,1]),("stream",[False,1,0,"true",None]),
        ("model",[42,True,None,"model/name"," model","model ","x"*128,"💜","-bad"]),
        ("max_tokens",[0,-1,None,True,1.0,"80",{}]),
        ("boer_connection_id",[None,"",TAG.upper(),TAG[:-1],TAG+"a",4]),
        ("boer_voice_mode",[None,"true",1,0,[],{}]),
        ("messages",[None,[],{},"text",[{}],[{"role":"system","content":"x"}],[{"role":"assistant","content":"x"}],[{"role":"user","content":[]}],[{"role":"user","content":" "}],[{"role":"user","content":"x","name":"foo"}],[{"role":"user","content":"x"*(ai.MAX_INPUT_BYTES+1)}],[{"role":"user","content":"界"*(ai.MAX_INPUT_BYTES//3+1)}],[{"role":"user","content":"x"}]*12])
    ):
        for value in values:add("ai_validation",f"{provider}_{key}",ai_invalid,provider,key,value)

class FakePort:
    def __init__(self,fragment):
        self.incoming=bytearray();self.out=bytearray();self.fragment=fragment
    @property
    def in_waiting(self):return len(self.incoming)
    def read(self,n):
        n=min(n,self.fragment);data=bytes(self.incoming[:n]);del self.incoming[:n];return data
    def write(self,data):self.out.extend(data);return len(data)
class FakeService:
    def __init__(self):self.calls=[]
    def handle(self,method,path,body):
        self.calls.append((method,path,copy.deepcopy(body)));return {"route":path}

NONCE=b"0123456789abcdef"
def read_head(raw):
    m=re.search(rb"^BUSB1 HEAD [0-9a-f]{16} \d+ (\d+)\n",raw)
    if not m:raise AssertionError(repr(raw[:100]))
    return int(m.group(1))
def protocol(t,method,path,scenario):
    port=FakePort(3 if scenario=="valid_fragment" else 41)
    service=FakeService(); reader=usb.Reader(port,threading.Event())
    session=usb.ProtocolSession(service,port,reader)
    t.assertTrue(session.process(b"BUSB1 HELLO CROW5 "+NONCE))
    port.out.clear()
    actual=method
    raw=b"" if method=="GET" else b'{"fixture":"value"}'
    nonce=NONCE
    if scenario=="wrong_method":
        actual="POST" if method=="GET" else "GET"
        raw=b"{}" if actual=="POST" else b""
    elif scenario=="malformed_body":raw=b"[]" if method=="POST" else b"{}"
    elif scenario=="wrong_nonce":nonce=b"1111111111111111"
    elif scenario=="suffix":path+="/evil"
    port.incoming.extend(raw)
    wire=b"BUSB1 REQ "+nonce+f" 1 {'G' if actual=='GET' else 'P'} {path} {len(raw)}".encode()
    handled=session.process(wire)
    if scenario=="wrong_nonce":
        t.assertFalse(handled);t.assertFalse(service.calls);t.assertFalse(port.out);return
    t.assertTrue(handled)
    status=read_head(bytes(port.out))
    expected=400 if scenario=="malformed_body" else (404 if scenario=="suffix" or (scenario=="wrong_method" and path not in ("/voice/preferences","/voice/wake")) else 200)
    t.assertEqual(status,expected)
    if status==200:
        t.assertEqual(len(service.calls),1)
        t.assertEqual(service.calls[0][:2],(actual,path))
    else:t.assertFalse(service.calls)
routes=sorted((method,path) for method,paths in (("GET",usb.GET_ROUTES),("POST",usb.POST_ROUTES)) for path in paths)
for method,path in routes:
    for scenario in ("valid_fragment","wrong_method","malformed_body","wrong_nonce","suffix"):
        add("usb_dispatch",f"{method}_{scenario}",protocol,method,path,scenario)

def usb_sequence(t,last,current,expected):
    port=FakePort(7);service=FakeService()
    session=usb.ProtocolSession(service,port,usb.Reader(port,threading.Event()))
    session.process(b"BUSB1 HELLO CROW5 "+NONCE);port.out.clear()
    session.process(b"BUSB1 REQ "+NONCE+f" {last} G /status 0".encode())
    t.assertEqual(read_head(bytes(port.out)),200);port.out.clear()
    handled=session.process(b"BUSB1 REQ "+NONCE+f" {current} G /status 0".encode())
    if current==0:
        t.assertFalse(handled);t.assertFalse(port.out);t.assertEqual(len(service.calls),1)
    else:
        t.assertTrue(handled);t.assertEqual(read_head(bytes(port.out)),expected)
        t.assertEqual(len(service.calls),2 if expected==200 else 1)
for last,dist in product((1,2,0x7fffffff,0x80000000,0xfffffffe,0xffffffff),(0,1,2,0x7fffffff,0x80000000,0x80000001,0xffffffff)):
    current=(last+dist)&0xffffffff
    add("usb_sequence","wrap",usb_sequence,last,current,200 if 0<dist<0x80000000 else 409)

def http_guard(t,method,path,variant):
    handler=object.__new__(pc.Handler);handler.client_address=("127.0.0.1",12345)
    handler.command=method;handler.path=path;handler.headers=Message();handler.connection=Mock()
    service=Mock();service.bridge=None;service.ai_providers.routes=set();service.screen.handle.return_value=None
    service.handle.return_value={"ok":True}
    handler.server=SimpleNamespace(allowed={"127.0.0.1"},panel_key=TAG,service=service)
    handler.answer=Mock()
    raw=b"{}" if method=="POST" else b""
    if raw:handler.headers["Content-Type"]="application/json";handler.headers["Content-Length"]=str(len(raw))
    handler.rfile=io.BytesIO(raw)
    if variant=="missing":status=401
    elif variant=="wrong":
        handler.headers["X-Boer-Panel-Key"]="0"*32;status=401
    elif variant=="upper":
        # Actual pairing key is hex lower; uppercase variant must fail.
        handler.server.panel_key="abcdef"*5+"ab";handler.headers["X-Boer-Panel-Key"]=handler.server.panel_key.upper();status=401
    elif variant=="origin":
        handler.headers["X-Boer-Panel-Key"]=TAG;handler.headers["Origin"]="https://example.invalid";status=403
    elif variant=="other_address":
        handler.headers["X-Boer-Panel-Key"]=TAG;handler.client_address=("10.10.0.9",123);status=403
    else:
        handler.headers["X-Boer-Panel-Key"]=TAG;status=200
    handler.dispatch()
    t.assertEqual(handler.answer.call_args.args[0],status)
    if status==200:service.handle.assert_called_once_with(method,path,{})
    else:service.handle.assert_not_called()
for method,path in routes:
    for variant in ("valid","missing","wrong","upper","origin","other_address"):
        add("http_pairing",f"{method}_{variant}",http_guard,method,path,variant)

def clock_activity(t,now,elapsed):
    last=(now-elapsed)&0xffffffff
    expected="active" if elapsed<60000 else "idle" if elapsed<=0x7fffffff else "unknown"
    t.assertEqual(pc.classify_pc_activity(now,last),expected)
for now,elapsed in product((0,1,1000,59999,60000,0x7fffffff,0x80000000,0xfffffffe,0xffffffff),
    (0,1,2,100,999,1000,30000,59997,59998,59999,60000,60001,60002,600000,86400000,0x7ffffffe,0x7fffffff,0x80000000,0x80000001,0xffffffff)):
    add("pc_activity","tick",clock_activity,now,elapsed)

def lan(t,value,expected):
    t.assertEqual(pc.private_lan(ipaddress.IPv4Address(value)),expected)
for first,second,third,last in product((9,10,11,172,192),(0,15,16,31,32,168),(0,255),(0,255)):
    value=f"{first}.{second}.{third}.{last}"
    expect=first==10 or (first==172 and 16<=second<=31) or (first==192 and second==168)
    add("lan_boundary","ipv4",lan,value,expect)

class OBSFixture:
    def __init__(self,scenario):
        self.scenario=scenario;self.sent=[];self.closed=False
    def send(self,value):self.sent.append(json.loads(value))
    def recv(self,timeout=None):
        if not self.sent:
            if self.scenario=="timeout":raise TimeoutError
            if self.scenario=="no_auth":return json.dumps({"op":0,"d":{}})
            if self.scenario=="bad_op":return json.dumps({"op":6,"d":{}})
            return json.dumps({"op":0,"d":{"authentication":{"salt":"test-salt","challenge":"test-challenge"}}})
        if len(self.sent)==1:return json.dumps({"op":1 if self.scenario=="reject_auth" else 2,"d":{}})
        q=self.sent[-1]["d"]
        return json.dumps({"op":7,"d":{"requestType":"wrong" if self.scenario=="wrong_type" else q["requestType"],"requestId":"wrong" if self.scenario=="wrong_id" else q["requestId"],"requestStatus":{"result":self.scenario!="declined"}}})
    def close(self):self.closed=True
def obs_case(t,action,scenario):
    store=MemoryStore({"port":4455,"password":"never-logged-test-password"})
    ws=OBSFixture(scenario); connector=Mock(return_value=ws)
    ctrl=obs.OBSControl(store,connect=connector)
    if scenario=="success":
        t.assertTrue(ctrl.request(action).startswith("OBS"))
        t.assertEqual(len(ws.sent),2)
        expected=obs.COMMANDS.get(action,("GetVersion",None))[0]
        t.assertEqual(ws.sent[-1]["d"]["requestType"],expected)
    else:
        with t.assertRaises(obs.OBSError):ctrl.request(action)
        if scenario in ("timeout","no_auth","bad_op","reject_auth"):
            t.assertLess(len(ws.sent),2)
    connector.assert_called_once()
    t.assertEqual(connector.call_args.args,("ws://127.0.0.1:4455",))
    t.assertTrue(ws.closed)
    t.assertNotIn("never-logged-test-password",json.dumps(ws.sent))
for action,scenario in product(sorted(set(obs.COMMANDS)|{"obs_test"}),("success","timeout","no_auth","bad_op","reject_auth","wrong_type","wrong_id","declined")):
    add("obs_protocol",f"{action}_{scenario}",obs_case,action,scenario)

def voice_select(t,voice,action,state):
    speech=lv.LocalSpeech(selection_override={"stt":"windows","tts":"windows"})
    audio=object.__new__(Audio)
    audio.server=speech;audio.lock=threading.RLock();audio.record=None;audio.playing=state=="busy"
    service=pc.Service(pc.Media(),audio=audio,audio_backend="windows")
    with patch("local_voice.tts_available",return_value=state!="unavailable"),patch("local_voice.save_selection") as save,patch.object(lv.LocalSpeech,"synthesize",autospec=True,return_value=b"fixture") as synth,patch.object(lv.LocalSpeech,"play_audio",autospec=True) as play:
        if state in ("unavailable","busy"):
            with t.assertRaises(AudioError):service.handle("POST","/voice/preferences",{"action":action,"voice":voice})
            save.assert_not_called();synth.assert_not_called();play.assert_not_called()
        elif action=="select":
            outcome=service.handle("POST","/voice/preferences",{"action":action,"voice":voice})
            save.assert_called_once_with("windows",voice,speech.root)
            t.assertTrue(outcome["supported"]);synth.assert_not_called();play.assert_not_called()
        else:
            outcome=service.handle("POST","/voice/preferences",{"action":action,"voice":voice})
            save.assert_not_called();synth.assert_called_once();play.assert_called_once()
            t.assertEqual(outcome["previewed"],voice)
            t.assertEqual(synth.call_args.args[0].selection()["tts"],voice)
            t.assertFalse(audio.playing)
for voice,action,state in product(lv.POCKET_VOICES,("select","preview"),("ready","unavailable","busy")):
    add("voice_preferences",f"{voice}_{action}_{state}",voice_select,voice,action,state)

def voice_config(t,stt,tts):
    with tempfile.TemporaryDirectory() as where,patch("local_voice.whisper_available",return_value=True),patch("local_voice.tts_available",return_value=True):
        expected={"stt":stt,"tts":tts}
        t.assertEqual(lv.save_selection(stt,tts,where),expected)
        t.assertEqual(lv.load_selection(where),expected)
        raw=Path(where,"selection.json").read_text()
        t.assertEqual(json.loads(raw),expected)
for stt,tts in product(lv.STT,lv.TTS):
    add("voice_persistence",f"{stt}_{tts}",voice_config,stt,tts)

def protected(t,name,data):
    with tempfile.TemporaryDirectory() as where,patch("integration_store.dpapi",side_effect=lambda raw,decrypt=False:raw[::-1]) as crypto:
        store=stores.ProtectedStore(name,where)
        store.save(data);t.assertEqual(store.load(),data)
        t.assertEqual(crypto.call_count,2)
        t.assertNotEqual(store.path.read_bytes(),json.dumps(data,separators=(",",":")).encode())
        store.clear();t.assertEqual(store.load(),{})
for name,data in product(("spotify","obs","deck","gemini","claude","screen"),({"a":"unicode-é"}, {"a":[1,2,3]}, {"secret":"another-test-credential"}, {"a":{"b":True}}, {"a":""}, {"number":4455}, {"a":None}, {"a":"💜"})):
    add("protected_store",name,protected,name,data)

def bad_http_payload(t,length,content):
    handler=object.__new__(pc.Handler)
    handler.client_address=("127.0.0.1",1);handler.command="POST";handler.path="/media/volume"
    handler.headers=Message();handler.headers["Content-Type"]="application/json";handler.headers["Content-Length"]=length
    handler.headers["X-Boer-Panel-Key"]=TAG
    handler.connection=Mock();handler.rfile=io.BytesIO(content);handler.answer=Mock()
    service=Mock();service.bridge=None;service.ai_providers.routes=set();service.screen.handle.return_value=None
    handler.server=SimpleNamespace(allowed={"127.0.0.1"},panel_key=TAG,service=service)
    handler.dispatch()
    service.handle.assert_not_called()
    t.assertEqual(handler.answer.call_args.args[0],400)
for length,body in (("x",b"{}"),("2",b"{?"),("1",b"\xff"),("8",b"{}"),("2",b"["),("1",b""),("3",b"{}"),("65537",b"{}"),("-1",b"{}"),("2",b"[]"),("4",b"null")):
    add("http_bad_payload","malformed",bad_http_payload,length,body)

def clock_sync(t,epoch,offset):
    dt=Mock();dt.fromtimestamp.return_value.astimezone.return_value.utcoffset.return_value=SimpleNamespace(total_seconds=lambda:offset*60)
    with patch("boer_pc.time.time",return_value=epoch),patch("boer_pc.datetime",dt):
        result=pc.clock_status()
    if 1600000000<=int(epoch)<=2145916800 and -720<=offset<=840:
        t.assertEqual(result,{"clock_epoch":int(epoch),"clock_offset_minutes":offset})
    else:t.assertEqual(result,{})
for epoch,offset in product((1599999999,1600000000,1798000000.5,2145916800,2145916801),(-721,-720,-420,-210,0,330,345,765,840,841)):
    add("clock_sync","boundary",clock_sync,epoch,offset)

if __name__=="__main__":
    print("CASE FAMILIES "+json.dumps(dict(sorted(counts.items()))),flush=True)
    print("TOTAL UNIQUE TEST IDS",sum(counts.values()),flush=True)
    unittest.main(verbosity=2)
