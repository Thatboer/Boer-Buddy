import sys, json, unittest, urllib.request, urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"companion"))
from room_bridge import RoomBridge, validate, LOCAL, PUBLIC
layout={"roomSchema":1,"customRoom":True,"roomSlot":0,"rooms":[[0,0,[1,100,100,2,1]],[1,2],[3,4]]}
class RoomTest(unittest.TestCase):
 def setUp(self):
  self.b=RoomBridge(open_browser=lambda url:False)
  self.s=self.b.start(layout);self.key=self.s["url"].split("#")[1]
 def tearDown(self):self.b.close()
 def req(self,path,method="GET",body=None,key=None,origin=None,headers=None):
  h=dict(headers or {})
  if key:h["X-Boer-Room-Key"]=key
  if origin:h["Origin"]=origin
  if body is not None:h["Content-Type"]="application/json"
  b=json.dumps(body).encode() if body is not None else None
  try:r=urllib.request.urlopen(urllib.request.Request(LOCAL+path,method=method,data=b,headers=h),timeout=3)
  except urllib.error.HTTPError as e:r=e
  with r:return r.status,r.headers,r.read()
 def test_handoff_one_shot(self):
  self.assertEqual(self.b.poll({"session":self.s["session"]}),{"pending":False})
  self.assertEqual(self.req("/room/current",key=self.key)[0],200)
  updated=json.loads(json.dumps(layout));updated["roomSlot"]=2
  self.assertEqual(self.req("/room/apply","POST",updated,self.key,LOCAL)[0],200)
  self.assertEqual(self.req("/room/apply","POST",updated,self.key,LOCAL)[0],401)
  self.assertEqual(self.b.poll({"session":self.s["session"]}),{"pending":True,"layout":updated})
  with self.assertRaises(KeyError):self.b.poll({"session":self.s["session"]})
 def test_auth_cors_scope(self):
  self.assertEqual(self.req("/room/current")[0],401)
  self.assertEqual(self.req("/room/current",key=self.s["session"])[0],401)
  self.assertEqual(self.req("/room/current",key=self.key,origin="https://bad.example")[0],403)
  self.assertEqual(self.req("/room/current",key=self.key,headers={"Host":"evil.example"})[0],403)
  status,h,_=self.req("/room/current","OPTIONS",origin=PUBLIC,headers={"Access-Control-Request-Method":"GET","Access-Control-Request-Headers":"X-Boer-Room-Key","Access-Control-Request-Private-Network":"true"})
  self.assertEqual(status,204);self.assertEqual(h["Access-Control-Allow-Origin"],PUBLIC)
  self.assertEqual(h["Access-Control-Allow-Private-Network"],"true")
  self.assertEqual(self.req("/room/apply","POST",layout,self.key)[0],403)
  self.assertEqual(self.req("/room/../credentials",key=self.key)[0],404)
 def test_schema_violations(self):
  for k,v in [("roomSchema",True),("rooms",[]),("customRoom",0),("roomSlot",3),("path","fake")]:
   d=dict(layout);d[k]=v
   with self.assertRaises(ValueError):validate(d)
   self.assertEqual(self.req("/room/apply","POST",d,self.key,LOCAL)[0],400)
  self.assertEqual(self.b.poll({"session":self.s["session"]}),{"pending":False})
 def test_abandoned_session(self):
  old=self.s
  new=self.b.start(layout)
  self.assertNotEqual(old["session"],new["session"])
  with self.assertRaises(KeyError):self.b.poll({"session":old["session"]})
  self.assertEqual(self.req("/room/current",key=self.key)[0],401)
 def test_expiry(self):
  self.b.close();self.b=RoomBridge(open_browser=lambda url:False,ttl=.1)
  s=self.b.start(layout)
  import time;time.sleep(.4)
  with self.assertRaises(KeyError):self.b.poll({"session":s["session"]})
 def test_editor_browser(self):
  from playwright.sync_api import sync_playwright, expect
  with sync_playwright() as p:
   browser=p.chromium.launch()
   for w,h in [(1280,800),(390,844)]:
    if w==390:
     self.s=self.b.start(layout)
    page=browser.new_page(viewport={"width":w,"height":h})
    errors=[];page.on("pageerror",lambda error: errors.append(str(error)))
    page.goto(self.s["url"]);expect(page.locator("#connection")).to_have_text("PC connected")
    self.assertNotIn("#",page.url)
    page.get_by_role("button",name="Plant").click()
    page.locator("#paint").select_option("4")
    page.locator("#x").fill("145");page.locator("#x").press("Tab")
    page.locator("#apply").click()
    expect(page.locator("#status")).to_contain_text("Sent to Buddy")
    result=self.b.poll({"session":self.s["session"]})
    self.assertTrue(result["pending"]);self.assertEqual(result["layout"]["rooms"][0][-1],[4,145,112,4,1])
    self.assertFalse(errors,errors)
    for selector in ("main",".workspace",".preview",".catalog",".inspector",".save"):
     box=page.locator(selector).bounding_box()
     self.assertIsNotNone(box,selector)
     self.assertLessEqual(box["x"]+box["width"],w+1,selector)
    page.close()
   browser.close()
if __name__=="__main__":unittest.main()
