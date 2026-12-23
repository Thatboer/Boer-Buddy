const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
  const browser=await chromium.launch({headless:true});
  const page=await browser.newPage({viewport:{width:1100,height:850}});
  const errors=[];const external=[];
  page.on('pageerror',e=>{errors.push(String(e));console.error('BROWSER PAGE ERROR',e.stack||String(e));});
  page.on('console',m=>console.log('BROWSER',m.type(),m.text().slice(0,600)));
  page.on('requestfailed',r=>console.error('REQUEST FAILED',r.url(),r.failure()));
  page.on('response',r=>{if(r.status()>=400)console.error('HTTP',r.status(),r.url());});
  page.on('request',r=>{if(!r.url().startsWith('http://127.0.0.1:8764/')&&!r.url().startsWith('data:'))external.push(r.url());});
  try{
    await page.goto('http://127.0.0.1:8764/',{waitUntil:'domcontentloaded'});console.log('NAVIGATED',page.url());
    await page.locator('#buddy-canvas[data-ready=true]').waitFor({timeout:25000});
    const canvas=page.locator('#buddy-canvas');
    await page.setViewportSize({width:1440,height:1000});
    await page.screenshot({path:'web-test-product-home-desktop.png',fullPage:true});
    const home=await page.locator('#hero-title').innerText();
    assert(home.includes('alive.'),'homepage product headline');
    assert.equal(await page.locator('main h1').count(),1);
    assert(await page.locator('#demo .native-demo').isVisible(),'real simulator in hero');
    assert(await page.locator('#download .trust-note').isVisible(),'signing disclosure');
    assert.equal(await page.locator('.guide-entry').count(),10);
    for(const width of [390,768,1100,1440]) {
      await page.setViewportSize({width,height:900});
      await page.waitForTimeout(150);
      const dimensions=await page.evaluate(()=>({w:document.documentElement.scrollWidth,v:innerWidth}));
      assert(dimensions.w<=dimensions.v,'homepage horizontal overflow '+JSON.stringify(dimensions));
      if(width===390) await page.screenshot({path:'web-test-product-home-mobile.png',fullPage:true});
      if(width===768) await page.screenshot({path:'web-test-product-home-tablet.png'});
    }
    await page.setViewportSize({width:1100,height:850});

    await page.locator('.hero-actions a[href="#demo"]').click();
    await canvas.scrollIntoViewIfNeeded();
    await page.waitForTimeout(700);
    assert(await page.locator('#devlog').count(),'development journal exists');
    assert.equal(await page.locator('a[href*="github.com"]').count(),0,'no repo links');
    for(const id of ['windows-setup','flash-guide','usb-guide','integrations-guide','ai-guide','verification']) assert(await page.locator('#'+id).count(),'guide '+id+' exists');
    for(const file of ['windows.html','BOER-Buddy-CrowPanel-35.zip','SHA256SUMS.txt']) {const r=await page.request.head('http://127.0.0.1:8764/downloads/'+file);assert(r.ok(),'direct download '+file);}
    const windowsRoute=await page.request.get('http://127.0.0.1:8764/downloads/windows.html');
    assert(windowsRoute.ok(),'same-site full Windows download page');
    const windowsDoc=await windowsRoute.text();
    assert(windowsDoc.includes('Build #35')&&windowsDoc.includes('https://github.com/Thatboer/Boer-Buddy/releases/download/buddy-build-35/BOER-Buddy-Setup-35.exe'),'exact direct asset route');
    assert(windowsDoc.includes('Whisper')&&windowsDoc.includes('all seven Pocket voices'),'included voices visible');
    assert.equal(await page.locator('a[data-build="windows"]').getAttribute('href'),'downloads/windows.html?download=1','homepage stays on same site for download');
    await page.locator('a[href="guides/getting-started.html"]').first().click();
    await page.waitForURL('**/guides/getting-started.html');
    assert(await page.locator('h1').innerText()==='Windows installation and controls');
    assert.equal(await page.locator('a[href*="github.com"]').count(),0);
    await page.screenshot({path:'web-test-product-guide.png'});
    const guideLayout=await page.evaluate(()=>({w:document.documentElement.scrollWidth,v:innerWidth}));
    assert(guideLayout.w<=guideLayout.v,'guide overflows');
    const guideStyle=await page.locator('body').evaluate(e=>getComputedStyle(e).backgroundColor);
    assert.equal(guideStyle,'rgb(16, 16, 22)','shared guide palette');

    for(const slug of ["getting-started","hardware","usb","wifi","integrations","ai","screen-awareness","pc-companion","verification","local-voice"]) {
      const g=await page.request.get('http://127.0.0.1:8764/guides/'+slug+'.html');assert(g.ok(),slug);
      const html=await g.text();assert(!/href="[^"]*github\.com/i.test(html),slug+' repo link');
      assert(html.includes('Build #35'),slug+' revision label');
      if(slug==='ai'||slug==='getting-started') assert(html.includes('Jesse Bohmer'),slug+' correct creator');
      if(slug==='local-voice') assert(['Pocket','Alba','Anna','Mary','Vera','Charles','Michael','George','Included in the Windows installer','No separate model install','Kokoro','156 MB'].every(x=>html.includes(x)),slug+' shared voices and size');
    }
    await page.goto('http://127.0.0.1:8764/');
    await page.locator('#buddy-canvas[data-ready=true]').waitFor({timeout:25000});
    await page.locator('.hero-actions a[href="#demo"]').click();await canvas.scrollIntoViewIfNeeded();await page.waitForTimeout(700);
    const point=async(x,y)=>{const b=await canvas.boundingBox();return {x:b.x+x*b.width/800,y:b.y+y*b.height/480};};
    const click=async(x,y)=>{const p=await point(x,y);await page.mouse.move(p.x,p.y);await page.mouse.down();await page.waitForTimeout(95);await page.mouse.up();await page.waitForTimeout(150);};
    const checkPage=async(name)=>{try{await page.waitForFunction(n=>document.getElementById('buddy-canvas').dataset.page===n,name,{timeout:5000});}catch(e){console.error('Expected page',name,'actual',await canvas.getAttribute('data-page'));throw e;}};
    const hash=()=>canvas.evaluate(c=>{const a=c.getContext('2d').getImageData(0,0,800,480).data;let h=0;const colors=new Set();for(let i=0;i<a.length;i+=64){h=(h*31+a[i]+a[i+1]*256+a[i+2]*65536)|0;colors.add(a[i]+a[i+1]*256+a[i+2]*65536);}return {h,n:colors.size};});
    await checkPage('Desk');const initial=await hash();assert(initial.n>20,'canvas first frame must not be blank');await page.screenshot({path:'web-test-desk.png'});
    // Focus changes the native desk presence, not merely the timer page.
    const focusMark=()=>canvas.evaluate(c=>{const a=c.getContext('2d').getImageData(492,80,26,38).data;let n=0;for(let i=0;i<a.length;i+=4)if(a[i]===189&&a[i+1]===158&&a[i+2]===239)n++;return n;});
    await click(330,447);await checkPage('Focus');await click(284,275);await click(72,445);await checkPage('Desk');
    await page.waitForFunction(()=>{const a=document.getElementById('buddy-canvas').getContext('2d').getImageData(492,80,26,38).data;let n=0;for(let i=0;i<a.length;i+=4)if(a[i]===189&&a[i+1]===158&&a[i+2]===239)n++;return n>=40;},{},{timeout:4000});
    assert(await focusMark()>=40,'active focus renders hourglass beside Buddy');await page.screenshot({path:'web-test-living-focus.png'});
    await click(665,85);await checkPage('Focus');await click(284,275);await click(554,275);await click(72,445);await checkPage('Desk');
    await page.waitForFunction(()=>{const a=document.getElementById('buddy-canvas').getContext('2d').getImageData(492,80,26,38).data;let n=0;for(let i=0;i<a.length;i+=4)if(a[i]===189&&a[i+1]===158&&a[i+2]===239)n++;return n<40;},{},{timeout:4000});
    await click(754,28);await checkPage('Settings');await click(190,259);await checkPage('Companion');await click(665,90);await checkPage('Voices');await click(300,180);await click(166,369);await click(520,369);await page.screenshot({path:'web-test-voices.png'});await click(40,90);await checkPage('Companion');await click(400,375);await page.waitForTimeout(300);await page.screenshot({path:'web-test-voice-settings.png'});await click(40,90);await checkPage('Settings');await click(600,166);await checkPage('Characters');
    await click(300,207);await click(590,375);await checkPage('Desk');assert.notEqual((await hash()).h,initial.h,'Duck changes renderer output');
    await click(754,28);await checkPage('Settings');await click(635,92);await checkPage('Theme');
    await click(495,255);await page.waitForFunction(()=>JSON.parse(localStorage.getItem('boer-native-web-settings-v1')).theme===6);
    await page.screenshot({path:'web-test-cyan-theme.png'});
    await click(114,348);await page.waitForFunction(()=>JSON.parse(localStorage.getItem('boer-native-web-settings-v1')).theme===0);
    await click(40,90);await checkPage('Settings');await click(600,166);await checkPage('Characters');
    await click(680,208);await checkPage('Skin preview');
    const png=await page.evaluate(()=>{const c=document.createElement('canvas');c.width=c.height=64;const x=c.getContext('2d');x.fillStyle='#743e8e';x.fillRect(0,0,64,64);x.fillStyle='#d5b088';x.fillRect(8,8,8,8);x.fillStyle='#6f4e30';x.fillRect(16,8,8,8);x.fillStyle='#253050';x.fillRect(9,11,2,1);x.fillRect(13,11,2,1);return c.toDataURL('image/png').split(',')[1];});
    const beforeSkin=await hash();
    const [chooser]=await Promise.all([page.waitForEvent('filechooser'),click(550,151)]);await chooser.setFiles({name:'boer-test-skin.png',mimeType:'image/png',buffer:Buffer.from(png,'base64')});
    await page.waitForTimeout(700);assert.notEqual((await hash()).h,beforeSkin.h,'new skin preview renders');
    await click(677,372);await checkPage('Characters');await click(590,375);await checkPage('Desk');
    assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('boer-native-web-settings-v1')).character),3);
    await page.screenshot({path:'web-test-imported-skin.png'});
    await click(330,447);await checkPage('Focus');const first=await hash();
    await click(685,275);const second=await hash();assert.notEqual(second.h,first.h,'focus duration changes actual view');
    let from=await point(190,359),to=await point(244,359);await page.mouse.move(from.x,from.y);await page.mouse.down();await page.mouse.move(to.x,to.y,{steps:12});await page.waitForTimeout(80);await page.mouse.up();await page.waitForTimeout(150);
    assert.notEqual((await hash()).h,second.h,'whole dial drag changes actual view');await page.screenshot({path:'web-test-focus.png'});await page.waitForFunction(()=>JSON.parse(localStorage.getItem('boer-native-web-settings-v1')).focusSeconds[0]>1500);const savedFocus=await page.evaluate(()=>JSON.parse(localStorage.getItem('boer-native-web-settings-v1')).focusSeconds);assert.equal(savedFocus[1],300,'break duration untouched');
    await click(682,30);await checkPage('Saver');await click(402,240);await checkPage('Focus');
    await click(466,447);await checkPage('Music');await click(730,447);await checkPage('Deck');await click(196,447);await checkPage('Chat');
    const emptyChat=await hash();await click(215,375);await checkPage('Editor');await page.keyboard.type('Who made you?',{delay:30});await page.keyboard.press('Enter');await checkPage('Chat');await page.waitForTimeout(400);assert.notEqual((await hash()).h,emptyChat.h,'identity chat produces a rendered answer');await page.screenshot({path:'web-test-identity.png'});
    await page.reload();await page.locator('#buddy-canvas[data-ready=true]').waitFor({timeout:25000});await checkPage('Desk');assert.deepEqual(await page.evaluate(()=>JSON.parse(localStorage.getItem('boer-native-web-settings-v1')).focusSeconds),savedFocus,'focus presets survive reload');
    assert.equal(errors.length,0,errors.join('\n'));assert.equal(external.length,0,'simulation must not contact remote services');
    await page.setViewportSize({width:390,height:844});await canvas.scrollIntoViewIfNeeded(); await page.waitForTimeout(500); const mobile=await canvas.boundingBox();assert(mobile.width<=390&&mobile.height>0);const overflow=await page.evaluate(()=>({w:document.documentElement.scrollWidth,v:innerWidth,els:[...document.querySelectorAll('*')].filter(e=>e.getBoundingClientRect().right>innerWidth+2&&e.getBoundingClientRect().width>0).map(e=>[e.tagName,e.id,e.className,String(Math.round(e.getBoundingClientRect().right))]).slice(0,15)}));assert(overflow.w<=overflow.v,JSON.stringify(overflow));await page.screenshot({path:'web-test-mobile.png'});
    console.log('PASS: real native LVGL canvas, navigation, character, focus drag, saver, reload, mobile, offline network boundary');
  }catch(e){console.error('Page errors:',errors);console.error('URL:',page.url());await page.screenshot({path:'web-test-failure.png',timeout:3000}).catch(e=>console.error('Screenshot unavailable:',String(e)));throw e;}finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1);});
