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
    canvas=page.locator("#room")
    def point(x,y):
     canvas.scroll_into_view_if_needed()
     b=canvas.bounding_box()
     return b["x"]+b["width"]*x/400,b["y"]+b["height"]*y/140
    # Selecting without moving does not create phantom undo entries.
    expect(page.locator("#undo")).to_be_disabled()
    page.mouse.click(*point(105,85))
    expect(page.locator("#x")).to_have_value("100")
    expect(page.locator("#undo")).to_be_disabled()
    # Starting off-center must preserve the grab offset. One history entry per drag.
    x,y=point(105,85);u,v=point(145,105)
    page.mouse.move(x,y);page.mouse.down();page.mouse.move(u,v,steps=20);page.mouse.up()
    expect(page.locator("#x")).to_have_value("140")
    expect(page.locator("#y")).to_have_value("120")
    page.locator("#undo").click();expect(page.locator("#undo")).to_be_disabled()
    page.locator("#redo").click()
    page.locator("#objects button").first.click();expect(page.locator("#x")).to_have_value("140")
    page.locator("#undo").click()
    # Catalog is a placement tool, not an automatic pile at the center.
    page.get_by_role("button",name="Plant").click()
    expect(page.locator("#placement")).to_have_attribute("data-active","true")
    expect(page.locator("#count")).to_have_text("1 / 10 objects")
    page.locator("#cancelPlace").click();expect(page.locator("#count")).to_have_text("1 / 10 objects")
    page.get_by_role("button",name="Plant").click()
    page.mouse.click(*point(200,112))
    expect(page.locator("#count")).to_have_text("2 / 10 objects")
    expect(page.locator("#x")).to_have_value("200")
    page.locator("#paint").select_option("4")
    page.locator("#x").fill("145");page.locator("#x").press("Tab")
    # Save/apply panel appears before the workspace; capture both reviewed sizes.
    if w==1280:
     page.locator(".save").scroll_into_view_if_needed()
     box=page.locator("#apply").bounding_box();self.assertLess(box["y"]+box["height"],h+1)
    import os
    if os.environ.get("ROOM_QA_SCREENSHOTS"):
     target=Path(os.environ["ROOM_QA_SCREENSHOTS"]);target.mkdir(parents=True,exist_ok=True)
     page.screenshot(path=str(target/f"room-studio-{w}.png"),full_page=True)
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
 def test_preset_cancel_undo_apply(self):
  from playwright.sync_api import sync_playwright,expect
  with sync_playwright() as p:
   browser=p.chromium.launch()
   page=browser.new_page(viewport={"width":1280,"height":800})
   page.goto(self.s["url"]);expect(page.locator("#connection")).to_have_text("PC connected")
   expect(page.locator("#count")).to_have_text("1 / 10 objects")
   page.once("dialog",lambda dialog:dialog.dismiss())
   page.locator("#usePreset").click()
   expect(page.locator("#count")).to_have_text("1 / 10 objects")
   expect(page.locator("#undo")).to_be_disabled()
   page.locator("#preset").select_option("1")
   page.once("dialog",lambda dialog:dialog.accept())
   page.locator("#usePreset").click()
   expect(page.locator("#count")).to_have_text("8 / 10 objects")
   page.locator("#undo").click();expect(page.locator("#count")).to_have_text("1 / 10 objects")
   page.locator("#redo").click();expect(page.locator("#count")).to_have_text("8 / 10 objects")
   page.locator("#objects button").first.click();page.locator("#paint").select_option("2")
   page.locator("#save").click()
   stored=page.evaluate("JSON.parse(localStorage.getItem('boer-room-studio-v1'))")
   self.assertEqual(stored["rooms"][1:],layout["rooms"][1:])
   self.assertEqual(stored["rooms"][0][2][3],2)
   import os
   if os.environ.get("ROOM_QA_SCREENSHOTS"):
    target=Path(os.environ["ROOM_QA_SCREENSHOTS"]);target.mkdir(parents=True,exist_ok=True)
    page.screenshot(path=str(target/"room-preset-city-right.png"),full_page=True)
   page.locator("#apply").click()
   expect(page.locator("#status")).to_contain_text("Sent to Buddy")
   self.assertEqual(self.b.poll({"session":self.s["session"]})["layout"],stored)
   browser.close()
 def test_weather_schema_and_downgrade(self):
  wet=dict(layout,roomSchema=2,roomWeather=[2,0,5]);self.s=self.b.start(wet);self.key=self.s["url"].split("#")[1]
  self.assertEqual(json.loads(self.req("/room/current",key=self.key)[2]),{"layout":wet,"roomWeatherSupported":True})
  self.assertEqual(self.req("/room/apply","POST",layout,self.key,LOCAL)[0],400)
  for bad in ([2,0,6],[2,0],[True,0,0],"rain"):
   self.assertEqual(self.req("/room/apply","POST",dict(wet,roomWeather=bad),self.key,LOCAL)[0],400)
  self.assertEqual(self.req("/room/apply","POST",dict(wet,roomWeather=[0,0,0]),self.key,LOCAL)[0],200)
  self.assertEqual(self.b.poll({"session":self.s["session"]})["layout"]["roomWeather"],[0,0,0])
 def test_weather_browser_and_legacy_pc(self):
  from playwright.sync_api import sync_playwright,expect
  windowed=dict(layout,rooms=[[0,0,[8,100,75,1,2]],layout["rooms"][1],layout["rooms"][2]])
  self.s=self.b.start(windowed)
  with sync_playwright() as p:
   browser=p.chromium.launch()
   page=browser.new_page(viewport={"width":1280,"height":800})
   page.goto(self.s["url"]);expect(page.locator("#connection")).to_have_text("PC connected")
   page.locator("#roomWeather").select_option("2")
   expect(page.locator("#weatherHint")).to_have_text("Weather is animated inside windows.")
   canvas=page.locator("#room")
   frame=canvas.evaluate("(canvas)=>canvas.toDataURL()")
   page.wait_for_function("(before)=>document.querySelector('#room').toDataURL()!==before",arg=frame,timeout=2500)
   page.locator("#undo").click();expect(page.locator("#roomWeather")).to_have_value("0")
   page.locator("#redo").click();expect(page.locator("#roomWeather")).to_have_value("2")
   page.locator("[data-slot='1']").click();expect(page.locator("#roomWeather")).to_have_value("0")
   page.locator("[data-slot='0']").click();expect(page.locator("#roomWeather")).to_have_value("2")
   page.evaluate("localStorage.setItem('boer-room-studio-v1',JSON.stringify("+json.dumps(windowed)+"))")
   page.locator("#save").click()
   self.assertEqual(page.evaluate("JSON.parse(localStorage.getItem('boer-room-studio-v1'))"),windowed)
   self.assertEqual(page.evaluate("JSON.parse(localStorage.getItem('boer-room-studio-v2')).roomWeather"),[2,0,0])
   import os
   if os.environ.get("ROOM_QA_SCREENSHOTS"):
    target=Path(os.environ["ROOM_QA_SCREENSHOTS"]);target.mkdir(parents=True,exist_ok=True)
    page.screenshot(path=str(target/"room-weather-snow.png"),full_page=True)
   page.locator("#apply").click()
   expect(page.locator("#status")).to_contain_text("Sent to Buddy")
   result=self.b.poll({"session":self.s["session"]})["layout"]
   self.assertEqual(result["rooms"],windowed["rooms"])
   self.assertEqual(result["roomWeather"],[2,0,0])
   page.close()
   # Simulate RC7/RC4 bridge's exact response surface (no capability flag).
   self.s=self.b.start(windowed)
   current=self.b.current_layout
   self.b.current_layout=lambda key:{"layout":current(key)["layout"]}
   page=browser.new_page(viewport={"width":1280,"height":800})
   page.goto(self.s["url"]);expect(page.locator("#connection")).to_have_text("PC connected")
   expect(page.locator("#roomWeather")).to_be_disabled()
   expect(page.locator("#weatherHint")).to_contain_text("static rooms only")
   page.locator("#wall").select_option("3");page.locator("#apply").click()
   expect(page.locator("#status")).to_contain_text("Sent to Buddy")
   self.assertEqual(self.b.poll({"session":self.s["session"]})["layout"]["roomSchema"],1)
   browser.close()
 def test_weather_draft_pairing_protection(self):
  from playwright.sync_api import sync_playwright,expect
  with sync_playwright() as p:
   browser=p.chromium.launch()
   for keep in (True,False):
    self.s=self.b.start(layout)
    page=browser.new_page(viewport={"width":1280,"height":800})
    page.goto(LOCAL+"/")
    page.locator("#roomWeather").select_option("2")
    page.locator("#wall").select_option("5")
    page.locator("[data-slot='1']").click();page.locator("#floor").select_option("4")
    page.locator("[data-slot='0']").click()
    page.locator("#save").click()
    draft=page.evaluate("JSON.parse(localStorage.getItem('boer-room-studio-v2'))")
    page.locator("#connect").click()
    page.locator("#token").fill(self.s["url"].split("#")[1])
    page.once("dialog",lambda dlg:dlg.dismiss() if keep else dlg.accept())
    page.locator("#pairNow").click()
    expect(page.locator("#connection")).to_have_text("PC connected")
    if keep:
     expect(page.locator("#status")).to_contain_text("Browser draft kept")
     expect(page.locator("#roomWeather")).to_have_value("2")
     expect(page.locator("#undo")).to_be_enabled()
     page.locator("#undo").click();expect(page.locator("[data-slot='1']")).to_have_attribute("aria-pressed","true")
     page.locator("#redo").click()
     page.locator("#apply").click()
     expect(page.locator("#status")).to_contain_text("Sent to Buddy")
     self.assertEqual(self.b.poll({"session":self.s["session"]})["layout"],draft)
    else:
     expect(page.locator("#roomWeather")).to_have_value("0")
     expect(page.locator("#undo")).to_be_disabled()
     expect(page.locator("#redo")).to_be_disabled()
     page.locator("#apply").click()
     expect(page.locator("#status")).to_contain_text("Sent to Buddy")
     self.assertEqual(self.b.poll({"session":self.s["session"]})["layout"],layout)
    page.close()
   browser.close()
 def test_layer_selection_scroll(self):
  from playwright.sync_api import sync_playwright,expect
  rich={"roomSchema":1,"customRoom":True,"roomSlot":0,"rooms":[[0,0]+[[4,x,112,2,0] for x in (40,85,130,175,220,265,310,355)],[1,2],[3,4]]}
  self.s=self.b.start(rich)
  with sync_playwright() as p:
   browser=p.chromium.launch()
   page=browser.new_page(viewport={"width":1280,"height":800})
   page.goto(self.s["url"]);expect(page.locator("#connection")).to_have_text("PC connected")
   canvas=page.locator("#room");canvas.scroll_into_view_if_needed()
   before=canvas.bounding_box()
   page.mouse.click(before["x"]+before["width"]*355/400,before["y"]+before["height"]*100/140)
   selected=page.locator("#objects button").nth(7)
   expect(selected).to_have_attribute("aria-pressed","true")
   pane=page.locator("#objects").bounding_box();row=selected.bounding_box()
   self.assertGreaterEqual(row["y"],pane["y"]-1)
   self.assertLessEqual(row["y"]+row["height"],pane["y"]+pane["height"]+1)
   self.assertAlmostEqual(canvas.bounding_box()["y"],before["y"],delta=1)
   browser.close()
if __name__=="__main__":unittest.main()
