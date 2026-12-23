'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const names = ['BOER Robot','Yellow Duck','Moon Cat','Copper Fox','Mint Frog','Honey Bear','Night Owl','Pearl Bunny','Indigo Penguin','Ember Red Panda','Ocean Turtle'];
  const rooms = ['City loft','Woodland studio','Neon arcade','Coastal study','Space observatory'];
  const weather = [[0,'Midnight'],[1,'Daytime'],[2,'Rain (auto)'],[3,'Sunset'],[4,'Follow clock'],[6,'Snow (auto)'],[7,'Rainy day'],[8,'Rainy night'],[9,'Snowy day'],[10,'Snowy night'],[11,'Fog'],[12,'Thunderstorm'],[13,'Sunrise'],[14,'Cloudy']];
  const themes = [
    ['Electric Violet','#ba93ff','#7340b8','#302047'],['Blue','#83bdff','#285aa4','#172e4b'],['Green','#90e29f','#337b46','#1c392d'],['Red','#ff929d','#a33655','#482334'],
    ['Yellow','#ffe28c','#806316','#3e3520'],['Orange','#ffb476','#a95c2a','#412a21'],['Cyan','#75e5de','#247d81','#1b393e'],['Rose','#ffa9db','#a34e81','#47283f'],
    ['Slate','#b3c5db','#4a647e','#293344'],['Lavender','#e0b9ff','#855aac','#382a50'],['Lime','#c4ed83','#567d26','#304221'],['Copper','#e7ad8f','#965837','#422d25']
  ];
  const fallback = {buddy:0,room:0,weather:4,theme:0,clock:'modern',saver:'modern',clock24:true};
  const clamp=(n,l,h)=>Math.max(l,Math.min(h,n));
  function readPrefs(){
    try{
      const v=JSON.parse(localStorage.getItem('boer-buddy-web-v1')||'{}')||{};
      return {buddy:clamp(Number.isInteger(v.buddy)?v.buddy:0,0,names.length-1),room:clamp(Number.isInteger(v.room)?v.room:0,0,rooms.length-1),
        weather:weather.some(w=>w[0]===v.weather)?v.weather:4,theme:clamp(Number.isInteger(v.theme)?v.theme:0,0,themes.length-1),
        clock:['modern','retro','minimal','hidden'].includes(v.clock)?v.clock:'modern',saver:['modern','retro','minimal'].includes(v.saver)?v.saver:'modern',clock24:typeof v.clock24==='boolean'?v.clock24:true};
    }catch{return {...fallback};}
  }
  let prefs=readPrefs(), active='desk',saverOpen=false,mood=0,moodUntil=0;
  const reduce=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function save(){try{localStorage.setItem('boer-buddy-web-v1',JSON.stringify(prefs));}catch{/* local storage may be disabled */}}
  function fillSelect(el,data){for(const [v,label] of data){const o=document.createElement('option');o.value=String(v);o.textContent=label;el.append(o);}}
  fillSelect($('roomSelect'),rooms.map((r,i)=>[i,r]));
  fillSelect($('weatherSelect'),weather);
  const buddyButtons=[],themeButtons=[];
  names.forEach((n,i)=>{
    let b=document.createElement('button');b.type='button';b.className='buddy-choice';b.setAttribute('aria-label',n);b.title=n;
    const canvas=document.createElement('canvas');canvas.width=128;canvas.height=132;canvas.setAttribute('aria-hidden','true');b.append(canvas);
    b.addEventListener('click',()=>{prefs.buddy=i;setMood(0);applyPrefs();save();});$('companions').append(b);buddyButtons.push(b);
  });
  themes.forEach(([n,c],i)=>{
    let b=document.createElement('button');b.type='button';b.className='theme-choice';b.title=n;b.style.setProperty('--swatch',c);b.setAttribute('aria-label',n+' theme');
    b.addEventListener('click',()=>{prefs.theme=i;applyPrefs();save();});$('themes').append(b);themeButtons.push(b);
  });
  function bindSetting(id,key,parse=v=>v){$(id).addEventListener('change',e=>{prefs[key]=parse(e.target.value);applyPrefs();save();});}
  bindSetting('roomSelect','room',Number);bindSetting('weatherSelect','weather',Number);bindSetting('clockSelect','clock');bindSetting('saverSelect','saver');
  $('clock24').addEventListener('change',e=>{prefs.clock24=e.target.checked;applyPrefs();save();});
  $('resetSettings').addEventListener('click',()=>{prefs={...fallback};setMood(0);applyPrefs();save();});
  function applyPrefs(){
    buddyButtons.forEach((b,i)=>b.setAttribute('aria-pressed',String(prefs.buddy===i)));
    themeButtons.forEach((b,i)=>b.setAttribute('aria-pressed',String(prefs.theme===i)));
    $('buddyCount').textContent=(prefs.buddy+1)+' / '+names.length;$('buddyName').textContent=names[prefs.buddy];$('currentBuddy').textContent=names[prefs.buddy];
    $('roomSelect').value=String(prefs.room);$('weatherSelect').value=String(prefs.weather);$('clockSelect').value=prefs.clock;$('saverSelect').value=prefs.saver;$('clock24').checked=prefs.clock24;
    $('sceneLabel').textContent=rooms[prefs.room]+' · '+weather.find(w=>w[0]===prefs.weather)[1];
    const [name,accent,dark,bg]=themes[prefs.theme];$('themeName').textContent=name;
    $('demoRoot').style.setProperty('--accent',accent);$('demoRoot').style.setProperty('--accent-dark',dark);$('demoRoot').style.setProperty('--accent-bg',bg);
    $('deskClock').className='desk-clock '+prefs.clock;$('deskClock').hidden=prefs.clock==='hidden';
    $('screenSaver').className='screen-saver '+prefs.saver;
    updateClock();
  }
  function selectTab(tab){
    if(!['desk','chat','focus','music','system','deck'].includes(tab))return;
    closeSaver();active=tab;
    document.querySelectorAll('[data-tab-panel]').forEach(el=>el.hidden=el.dataset.tabPanel!==tab);
    document.querySelectorAll('[data-tab]').forEach(el=>el.setAttribute('aria-pressed',String(el.dataset.tab===tab)));
  }
  document.querySelectorAll('[data-tab]').forEach(el=>el.addEventListener('click',()=>selectTab(el.dataset.tab)));
  let lastFocus=null;
  function closeSaver(){
    if(!saverOpen)return;saverOpen=false;$('screenSaver').hidden=true;
    if(lastFocus&&document.contains(lastFocus))lastFocus.focus();
  }
  $('saverButton').addEventListener('click',()=>{
    if(saverOpen){closeSaver();return;}lastFocus=document.activeElement;saverOpen=true;
    $('screenSaver').hidden=false;updateClock();$('exitSaver').focus();
  });
  $('exitSaver').addEventListener('click',closeSaver);
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&saverOpen)closeSaver();});
  function setMood(n,ms=0){mood=n;moodUntil=ms?Date.now()+ms:0;
    $('moodLabel').textContent=['Relaxing at the desk','Listening','Thinking','Chatting','Demo paused','Needs attention'][n];}
  function updateClock(){
    const now=new Date(),t=now.toLocaleTimeString('en-US',{hour:'2-digit',minute:'2-digit',hour12:!prefs.clock24});
    ['topTime','deskTime','saverTime'].forEach(id=>$(id).textContent=t);
    $('deskDate').textContent=now.toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric'});
    $('saverDate').textContent=now.toLocaleDateString('en-US',{weekday:'long',month:'long',day:'numeric',year:'numeric'});
  }
  function atmosphere(mode,hour){
    const day=hour>=6&&hour<18;
    switch(mode){case 0:return 0;case 1:return 1;case 2:return day?2:5;case 3:return 3;case 6:return day?4:6;case 7:return 2;case 8:return 5;case 9:return 4;case 10:return 6;case 11:return day?7:8;case 12:return day?9:10;case 13:return 11;case 14:return day?12:13;default:return hour>=5&&hour<7?11:hour>=7&&hour<17?1:hour>=17&&hour<20?3:0;}
  }
  function loadImage(url){return new Promise((resolve,reject)=>{const im=new Image();im.onload=()=>resolve(im);im.onerror=()=>reject(new Error('Could not load '+url));im.src=url;});}
  let art=null;
  const overlay=document.createElement('canvas');overlay.width=400;overlay.height=140;
  const wc=overlay.getContext('2d',{alpha:true});
  const hash=n=>{n|=0;n^=n>>>16;n=Math.imul(n,0x7feb352d);n^=n>>>15;n=Math.imul(n,0x846ca68b);return(n^(n>>>16))>>>0;};
  function weatherOverlay(room,a,t){
    wc.clearRect(0,0,400,140);wc.globalCompositeOperation='source-over';
    const rain=[2,5,9,10].includes(a),snow=[4,6].includes(a),storm=a===9||a===10;
    const mist=[3,7,8,11,12,13].includes(a),night=[5,6,8,10,13].includes(a);
    if(!rain&&!snow&&!mist)return null;
    if(rain||snow){
      let count=rain?(storm?230:174):175;
      for(let n=0;n<count;n++){
        const h=hash(n+313),speed=rain?(storm?75:42)+h%(storm?75:49):8+h%15;
        const travel=Math.floor(t*speed/1000)+(h>>>9)%135,pass=Math.floor(travel/135),d=hash(h^Math.imul(pass,0x9e3779b9));
        const y=travel%135-13;let x=d%341;
        if(rain){x=(x-Math.floor((y+13)*(2+h%(storm?7:4))/16)+341)%341;
          const len=3+(h>>>7)%(storm?12:8),alpha=.32+(h>>>17)%82/255;
          for(let j=0;j<len;j++){wc.fillStyle=night?'rgba(166,205,252,'+(alpha*(j+1)/len)+')':'rgba(235,248,255,'+(alpha*(j+1)/len)+')';wc.fillRect(x-Math.floor(j/(storm?2:3)),y+j,1,1);}
        }else{
          x=(x+Math.round(5*Math.sin(h%628*.01+t*.0008)+3*Math.sin(h%628*.017+t*.00136)) + Math.floor((y+13)/16)+341)%341;
          wc.fillStyle='rgba(245,252,255,'+(.48+(h>>>18)%110/255)+')';wc.fillRect(x,y,1,1);
          if(h%3===0){wc.fillStyle='rgba(228,241,252,.45)';wc.fillRect(x+1,y,1,1);wc.fillRect(x,y+1,1,1);}
        }
      }
      if(storm&&!reduce){const epoch=Math.floor(t/11000),h=hash(epoch+1971),phase=t%11000,at=1500+h%7000;
        if(phase>=at&&phase<at+280){wc.strokeStyle='rgba(240,243,255,'+((at+280-phase)/620)+')';wc.beginPath();let x=30+h%268,y=0;wc.moveTo(x,y);
          for(let i=0;i<8;i++){x+=hash(h+i)%31-15;y+=7+hash(h+i+37)%7;wc.lineTo(x,y);}wc.stroke();}
      }
    }else{
      const fog=a===7||a===8,warm=a===3||a===11;
      for(let n=0;n<(fog?9:6);n++){
        let h=hash(n+921),w=45+h%85,hh=(fog?7:warm?3:5)+(h>>>12)%5,y=(fog?48:6)+(h>>>7)%(fog?57:42);
        let x=(Math.floor(t/(fog?110:160))+h%480)%480-70;
        wc.save();wc.translate(x,y);wc.scale(w,hh);const grad=wc.createRadialGradient(0,0,0,0,0,1);
        grad.addColorStop(0,warm?'rgba(255,229,212,.16)':night?'rgba(155,188,201,.22)':'rgba(241,246,239,.25)');grad.addColorStop(1,'rgba(240,246,250,0)');
        wc.fillStyle=grad;wc.fillRect(-1,-1,2,2);wc.restore();
      }
    }
    wc.globalCompositeOperation='destination-in';wc.drawImage(art.mask,room*400,0,400,140,0,0,400,140);wc.globalCompositeOperation='source-over';
    return overlay;
  }
  function drawScene(canvas,room,a,buddy,displayMood,time,animated=true){
    if(!art)return;
    const ctx=canvas.getContext('2d');ctx.imageSmoothingEnabled=false;ctx.clearRect(0,0,400,140);
    ctx.drawImage(art.worlds,room*400,a*140,400,140,0,0,400,140);
    const w=weatherOverlay(room,a,animated&&!reduce?time:900);
    if(w)ctx.drawImage(w,0,0);
    const frame=animated&&!reduce?Math.floor(time/330)%4:2,row=displayMood*4+frame;
    ctx.drawImage(art.pets,buddy*128,row*132,128,132,136,2,128,132);
  }
  Promise.all([loadImage('assets/worlds.webp'),loadImage('assets/weather-mask.png'),loadImage('assets/companions.webp')]).then(([worlds,mask,pets])=>{
    art={worlds,mask,pets};
    buddyButtons.forEach((b,i)=>{let ctx=b.querySelector('canvas').getContext('2d');ctx.imageSmoothingEnabled=false;ctx.drawImage(pets,i*128,2*132,128,132,0,0,128,132);});
    drawScene($('heroCanvas'),0,0,0,0,1000,false);drawScene($('hardwareCanvas'),1,1,3,0,1000,false);
    let last=0;
    function animate(now){
      if(now-last>(reduce?500:45)){
        last=now;if(moodUntil&&Date.now()>moodUntil)setMood(0);
        if(active==='desk'&&!saverOpen)drawScene($('sceneCanvas'),prefs.room,atmosphere(prefs.weather,new Date().getHours()),prefs.buddy,mood,now);
        if(now<30000&&!reduce)drawScene($('heroCanvas'),0,0,0,0,now,true);
      }
      requestAnimationFrame(animate);
    }
    requestAnimationFrame(animate);
  }).catch(()=>{$('sceneLabel').textContent='Art unavailable — controls still work';});
  // Focus timer. Absolute deadlines avoid drift while this tab is in the background.
  let duration={focus:1500,break:300},period='focus',remaining=duration.focus,deadline=0,running=false,audio=null,completed=false;
  const fmt=s=>Math.floor(s/60).toString().padStart(2,'0')+':'+(s%60).toString().padStart(2,'0');
  function focusUI(){
    $('timerTime').textContent=fmt(remaining);
    $('timerMode').textContent=period==='focus'?'TIME TO FOCUS':'TAKE A BREATHER';
    $('timerRange').value=duration[period];$('rangeValue').textContent=Math.floor(duration[period]/60)+'m '+String(duration[period]%60).padStart(2,'0')+'s';
    $('toggleTimer').textContent=running?'Pause':remaining===0?'Start again':remaining<duration[period]?'Resume':period==='focus'?'Start focus':'Start break';
    $('timerRange').disabled=running;$('minusTime').disabled=running;$('plusTime').disabled=running;
    document.querySelectorAll('[data-period]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.period===period)));
    $('timerState').textContent=running?'Session in progress':completed?'Session complete!':remaining<duration[period]?'Paused':period==='focus'?'Ready for a productive session':'Time for a little rest';
  }
  function initAudio(){try{if(!audio)audio=new (window.AudioContext||window.webkitAudioContext)();if(audio.state==='suspended')audio.resume().catch(()=>{});}catch{/* chime optional */}}
  function chime(){
    if(!$('chimeToggle').checked||!audio||audio.state!=='running')return;
    let start=audio.currentTime;
    [523.25,659.25,783.99].forEach((f,i)=>{let o=audio.createOscillator(),g=audio.createGain(),t=start+i*.15;
      o.type='sine';o.frequency.value=f;g.gain.setValueAtTime(0,t);g.gain.linearRampToValueAtTime(.075,t+.03);g.gain.exponentialRampToValueAtTime(.001,t+.34);
      o.connect(g);g.connect(audio.destination);o.start(t);o.stop(t+.35);});
  }
  function advanceTimer(){
    if(!running)return;
    const seconds=Math.max(0,Math.ceil((deadline-Date.now())/1000));
    if(seconds===remaining)return;
    remaining=seconds;
    if(remaining===0){running=false;completed=true;chime();setMood(3,1800);}
    focusUI();
  }
  $('toggleTimer').addEventListener('click',()=>{
    if(running){advanceTimer();running=false;}else{initAudio();if(remaining===0)remaining=duration[period];completed=false;deadline=Date.now()+remaining*1000;running=true;}
    focusUI();
  });
  $('resetTimer').addEventListener('click',()=>{running=false;remaining=duration[period];completed=false;focusUI();});
  function changeDuration(v){if(running)return;duration[period]=clamp(Math.round(v/10)*10,10,7200);remaining=duration[period];completed=false;focusUI();}
  $('timerRange').addEventListener('input',e=>changeDuration(Number(e.target.value)));
  $('minusTime').addEventListener('click',()=>changeDuration(duration[period]-10));$('plusTime').addEventListener('click',()=>changeDuration(duration[period]+10));
  document.querySelectorAll('[data-period]').forEach(b=>b.addEventListener('click',()=>{period=b.dataset.period;running=false;remaining=duration[period];completed=false;focusUI();}));
  setInterval(advanceTimer,200);
  // Scripted chat only; never sends browser data to an AI service.
  const chat=$('chatLog');
  function addChat(role,message){const el=document.createElement('article');el.className='chat-message '+(role==='You'?'user':'buddy');const b=document.createElement('b'),p=document.createElement('p');b.textContent=role;p.textContent=message;el.append(b,p);chat.append(el);
    if(chat.children.length>32)chat.firstElementChild.remove();chat.scrollTop=chat.scrollHeight;}
  function reply(text){
    let lower=text.toLowerCase(),msg;
    if(/focus|timer|pomodoro|study/.test(lower))msg='Try Focus for a real browser timer. Pick a duration in ten-second steps, start it, and take a break when the chime plays.';
    else if(/spotify|music|song|audio/.test(lower))msg='The Music screen demonstrates player controls. The actual Windows app supports media sessions and authorized native Spotify volume.';
    else if(/download|install|setup|hardware/.test(lower))msg='Start with the Windows ZIP in Download, extract the entire folder, then launch BOER-AI.exe. A physical touchscreen is optional.';
    else if(/weather|avatar|skin|room|theme|custom/.test(lower))msg='Use the customization panel to switch companions, rooms, weather and themes. The Windows version also imports Minecraft skins in 3D.';
    else if(/hello|hey|hi\b/.test(lower))msg='Hey! Nice to meet you. I’m '+names[prefs.buddy]+', your browser demo companion.';
    else msg='That sounds interesting! This preview uses scripted responses, so I can only demonstrate how the chat works. Connect a supported AI provider in the installed BOER Buddy app for real conversations.';
    window.setTimeout(()=>{addChat('Buddy',msg);setMood(3,1400);},450);
  }
  function submitChat(input){const text=input.value.trim();if(!text)return;input.value='';selectTab('chat');addChat('You',text);setMood(2,1500);reply(text);}
  $('deskAsk').addEventListener('submit',e=>{e.preventDefault();submitChat($('deskInput'));});
  $('chatForm').addEventListener('submit',e=>{e.preventDefault();submitChat($('chatInput'));});
  // Explicitly simulated media transport, no provider tokens or audio tracks.
  const tracks=[['Midnight Circuit','BOER Soundscapes',192,'#453988,#be499c'],['Pixel Sunrise','BOER Soundscapes',167,'#ffad7d,#8152be'],['Coastal Signals','BOER Soundscapes',208,'#30568e,#56c8ba']];
  let track=0,position=0,playing=false,positionMark=Date.now();
  function mediaUI(){const [n,a,seconds,colors]=tracks[track];$('trackName').textContent=n;$('trackArtist').textContent=a;$('trackDuration').textContent=fmt(seconds).replace(/^0/,'');
    $('trackElapsed').textContent=fmt(Math.floor(position)).replace(/^0/,'');$('trackProgress').max=seconds;$('trackProgress').value=position;
    $('albumArt').style.background='radial-gradient(circle at 30% 25%,#fff7,transparent 20%),linear-gradient(150deg,'+colors+')';
    $('playTrack').textContent=playing?'Ⅱ Pause':'▶ Play';$('playTrack').setAttribute('aria-label',playing?'Pause demo track':'Play demo track');
  }
  function moveTrack(delta){track=(track+delta+tracks.length)%tracks.length;position=0;positionMark=Date.now();mediaUI();}
  $('prevTrack').addEventListener('click',()=>moveTrack(-1));$('nextTrack').addEventListener('click',()=>moveTrack(1));
  $('playTrack').addEventListener('click',()=>{playing=!playing;positionMark=Date.now();mediaUI();});
  $('volumeSlider').addEventListener('input',e=>$('volumeValue').textContent=e.target.value+'%');
  setInterval(()=>{if(playing){const now=Date.now();position+=(now-positionMark)/1000;positionMark=now;if(position>=tracks[track][2])moveTrack(1);mediaUI();}},500);
  const actions=[['⌂','Open app','Launch a chosen local application'],['◉','OBS record','Toggle recording'],['◎','OBS stream','Toggle streaming'],['♫','Music','Open your media player'],['☾','Sleep','Sleep screen'],['◷','Focus','Open focus timer'],['▣','Screenshot','Request a reviewed screenshot'],['⚙','PC Manager','Configure shortcuts']];
  actions.forEach(([icon,label,description],i)=>{const b=document.createElement('button');b.className='deck-tile';const s=document.createElement('span');s.setAttribute('aria-hidden','true');s.textContent=icon;b.append(s,document.createTextNode(label));b.addEventListener('click',()=>{
    $('deckGrid').querySelectorAll('button').forEach(t=>t.classList.remove('active'));b.classList.add('active');$('deckStatus').textContent='Demo action: '+description+'. No command was sent to your PC.';
    if(i===5)selectTab('focus');if(i===3)selectTab('music');});$('deckGrid').append(b);});
  applyPrefs();focusUI();mediaUI();setInterval(updateClock,1000);
})();
