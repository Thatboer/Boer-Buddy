from pathlib import Path
import json
from playwright.sync_api import sync_playwright, expect
ROOT=Path.cwd()
origin="https://thatboer.github.io"
key="0123456789abcdef"*2
with sync_playwright() as p:
 browser=p.chromium.launch()
 for repeat in range(2):
  for embedded in (True,False):
   for supported in (False,True):
    for mode in ("cancel","confirm","fresh","unchecked","static","saved"):
     incoming={"roomSchema":2 if supported else 1,"customRoom":False,"roomSlot":2,"rooms":[[5,5],[3,4],[2,3]]}
     if supported: incoming["roomWeather"]=[0,1,2]
     context=browser.new_context(viewport={"width":1440,"height":1000})
     calls=[]; applied=[]
     def route(r):
      u=r.request.url
      if u.startswith(origin+"/Boer-Buddy/"):
       from urllib.parse import urlparse
       path=urlparse(u).path.removeprefix("/Boer-Buddy/") or "index.html"
       if path.endswith("/"):path+="index.html"
       f=ROOT/path
       if f.is_file():return r.fulfill(path=f)
       return r.abort()
      if u=="http://127.0.0.1:8766/room/current":
       calls.append(r.request.headers.get("x-boer-room-key"))
       response={"layout":incoming}
       if supported:response["roomWeatherSupported"]=True
       return r.fulfill(status=200,json=response,headers={"access-control-allow-origin":origin})
      if u=="http://127.0.0.1:8766/room/apply":
       applied.append(json.loads(r.request.post_data))
       return r.fulfill(status=200,json={"queued":True},headers={"access-control-allow-origin":origin})
      return r.abort()
     context.route("**/*",route)
     page=context.new_page()
     page.goto(origin+"/Boer-Buddy/"+("" if embedded else "room-studio/"))
     if embedded:page.locator("#roomStudioFrame").scroll_into_view_if_needed()
     frame=page.frame_locator("#roomStudioFrame") if embedded else page
     expect(frame.locator("#wall")).to_have_value("0")
     assert frame.locator("#roomWeather option").count()==6
     if mode!="fresh":
      frame.locator("#wall").select_option("1")
      if mode!="static":
       frame.locator("#roomWeather").select_option("1")
       canvas=frame.locator("#room")
       before=canvas.screenshot()
       page.wait_for_timeout(400)
       after=canvas.screenshot()
       assert before!=after,"weather pixels static"
      frame.locator("#floor").select_option("3")
      frame.locator("#undo").click()
      if mode=="saved":
       frame.locator("#save").click()
       page.reload()
       if embedded:page.locator("#roomStudioFrame").scroll_into_view_if_needed()
       expect(frame.locator("#roomWeather")).to_have_value("1")
     assert not calls and not applied
     frame.locator("#connect").click()
     if embedded:
      page.evaluate("(y) => window.scrollBy(0,y-120)",page.locator("#roomStudioFrame").bounding_box()["y"])
     frame.locator("#token").fill(key)
     if mode=="unchecked":frame.locator("#readCurrent").uncheck()
     dialogs=[]
     def dialog(d):
      dialogs.append(d.message)
      if mode=="confirm":d.accept()
      else:d.dismiss()
     page.on("dialog",dialog)
     frame.locator("#pairNow").click()
     expect(frame.locator("#connection")).to_have_text("PC connected")
     assert calls==[key],calls
     if mode in ("cancel","confirm","saved","static"):
      assert len(dialogs)==1 and "all three" in dialogs[0] and "Undo and Redo" in dialogs[0]
     else:assert not dialogs,dialogs
     if supported:expect(frame.locator("#roomWeather")).to_be_enabled()
     else:expect(frame.locator("#roomWeather")).to_be_disabled()
     if mode in ("cancel","unchecked","saved","static"):
      expect(frame.locator("#wall")).to_have_value("1")
      expect(frame.locator("#floor")).to_have_value("0")
      expect(frame.locator("#status")).to_contain_text("all three")
      if mode!="saved":
       expect(frame.locator("#undo")).to_be_enabled()
       expect(frame.locator("#redo")).to_be_enabled()
       frame.locator("#redo").click()
       expect(frame.locator("#floor")).to_have_value("3")
       frame.locator("#undo").click()
       expect(frame.locator("#floor")).to_have_value("0")
      expect(frame.locator("#roomWeather")).to_have_value("0" if mode=="static" else "1")
     else:
      expect(frame.locator("#wall")).to_have_value("2")
      expect(frame.locator("#enabled")).not_to_be_checked()
      expect(frame.locator("#undo")).to_be_disabled()
      expect(frame.locator("#redo")).to_be_disabled()
     frame.locator("#apply").click()
     if not supported and mode in ("cancel","unchecked","saved"):
      expect(frame.locator("#status")).to_contain_text("does not support animated weather")
      assert not applied
      expect(frame.locator("#apply")).to_be_enabled()
     else:
      expect(frame.locator("#status")).to_contain_text("Sent to Buddy")
      assert len(applied)==1 and applied[0]["roomSchema"]==(2 if supported else 1)
      if supported:assert len(applied[0]["roomWeather"])==3
      else:assert "roomWeather" not in applied[0]
     print("PASS",repeat,embedded,supported,mode,flush=True)
     context.close()
 browser.close()
