'use strict';
const $=id=>document.getElementById(id), copy=x=>JSON.parse(JSON.stringify(x));
const furniture=['Bed','Desktop PC','Chair','Bookshelf','Plant','Floor lamp','Speaker','Poster','Window','Rug'];
const symbols=['▰','▣','▱','▤','♧','◉','◈','▧','⊞','▨'];
const walls=['Twilight','Cloud','Forest','Peach','Ocean','Graphite'], floors=['Oak','Slate','Birch','Walnut','Rose','Teal'], paints=['Lavender','Ocean','Sage','Amber','Rose','Cream','Slate','Walnut'];
const wp=['#38314d','#c4c9ce','#415d54','#c58b81','#456b88','#39424c'],fp=['#95664a','#535969','#d0af81','#573b3b','#986778','#4b7a79'],pp=['#b38aff','#65b6df','#85b78c','#e2b465','#e7889f','#e8dfc9','#757f96','#8b6252'];
const initial=()=>({roomSchema:1, customRoom:true, roomSlot:0, rooms:[[0,0,[3,64,106,7,1],[1,195,111,6,1],[2,239,132,0,1],[4,345,111,2,1],[8,320,70,1,1]],[2,2],[4,1]]});
const int=(x,a,b)=>Number.isInteger(x)&&x>=a&&x<=b;
const bound=(x,y,s)=>[Math.max(24+8*s,Math.min(375-8*s,Math.round(x))),Math.max(30+10*s,Math.min(138,Math.round(y)))];
function valid(d){
 if(!d||!int(d.roomSchema,1,2)||Object.keys(d).sort().join(',')!==(d.roomSchema===2?'customRoom,roomSchema,roomSlot,roomWeather,rooms':'customRoom,roomSchema,roomSlot,rooms')||typeof d.customRoom!=='boolean'||!int(d.roomSlot,0,2)||!Array.isArray(d.rooms)||d.rooms.length!==3)return false;
 if(d.roomSchema===2&&(!Array.isArray(d.roomWeather)||d.roomWeather.length!==3||!d.roomWeather.every(w=>int(w,0,RoomArt.weatherNames.length-1))))return false;
 return d.rooms.every(r=>Array.isArray(r)&&r.length>=2&&r.length<=12&&int(r[0],0,5)&&int(r[1],0,5)&&r.slice(2).every(o=>Array.isArray(o)&&o.length===5&&int(o[0],0,9)&&int(o[3],0,7)&&int(o[4],0,2)&&int(o[1],24+8*o[4],375-8*o[4])&&int(o[2],30+10*o[4],138)));
}
let state=initial(),selected=-1,undoStack=[],redoStack=[],drag=null,placing=null,token='',connected=false,paintFrame=0,pairedLayout=null,weatherSupported=false;
try{for(const key of ['boer-room-studio-v2','boer-room-studio-v1']){let saved=JSON.parse(localStorage.getItem(key));if(valid(saved)){state=saved;break}}}catch{}
const layout=()=>state.rooms[state.roomSlot], obj=()=>selected>=0?layout()[selected+2]:null;
const notice=msg=>{$('status').textContent=msg};
function remember(snapshot=copy(state)){undoStack.push(snapshot);if(undoStack.length>50)undoStack.shift();redoStack=[]}
function mutate(fn){const previous=copy(state);fn();if(JSON.stringify(previous)!==JSON.stringify(state)){remember(previous);notice('Unsaved room changes. Save locally or apply to Buddy.')}render()}
function select(i){selected=i;placing=null;render()}
function placeAt(type,x,y){if(layout().length>=12)return;mutate(()=>{const size=1;const [bx,by]=bound(x,y,size);layout().push([type,bx,by,0,size]);selected=layout().length-3;placing=null})}
function chooseFurniture(type,focus=true){if(layout().length>=12)return;placing=type;selected=-1;render();if(focus)canvas.focus({preventScroll:true});notice('Click where you want the '+furniture[type]+' to sit. Escape cancels.')}

function options(id,list){$(id).replaceChildren(...list.map((v,i)=>new Option(v,i)))}
options('wall',walls);options('floor',floors);options('paint',paints);
options('preset',RoomArt.presets.map(p=>p.name));
options('roomWeather',RoomArt.weatherNames);
$('usePreset').onclick=()=>{const p=RoomArt.presets[Number($('preset').value)];if(!p||!confirm('Use '+p.name+' in Room '+(state.roomSlot+1)+'? This replaces only this room. Undo restores your previous layout.'))return;mutate(()=>{state.rooms[state.roomSlot]=copy(p.room);selected=-1;placing=null});notice('Preset applied. Every object is editable; Undo restores the previous room.')};

function itemButton(name,icon,i){const b=document.createElement('button');b.type='button';const s=document.createElement('span');s.textContent=icon;b.append(s,document.createTextNode(name));b.dataset.type=i;b.onclick=()=>chooseFurniture(i);b.draggable=true;b.ondragstart=e=>{e.dataTransfer.setData('text/plain',String(i));e.dataTransfer.effectAllowed='copy';chooseFurniture(i,false)};return b}
$('catalog').replaceChildren(...furniture.map((n,i)=>itemButton(n,symbols[i],i)));
function pick(id,fn){$(id).onchange=()=>mutate(()=>fn(Number($(id).value)))}
const weather=()=>state.roomSchema===2?state.roomWeather[state.roomSlot]:0;
pick('roomWeather',v=>{if(v===0&&state.roomSchema===1)return;if(state.roomSchema===1){state.roomSchema=2;state.roomWeather=[0,0,0]}state.roomWeather[state.roomSlot]=v});
pick('wall',v=>layout()[0]=v);pick('floor',v=>layout()[1]=v);pick('paint',v=>{if(obj())obj()[3]=v});pick('size',v=>{if(obj()){obj()[4]=v;[obj()[1],obj()[2]]=bound(obj()[1],obj()[2],v)}});for(const id of ['x','y'])pick(id,v=>{if(obj()&&Number.isFinite(v)){[obj()[1],obj()[2]]=bound(id==='x'?v:obj()[1],id==='y'?v:obj()[2],obj()[4])}});
$('enabled').onchange=()=>mutate(()=>state.customRoom=$('enabled').checked);
document.querySelectorAll('[data-slot]').forEach(b=>b.onclick=()=>mutate(()=>{state.roomSlot=Number(b.dataset.slot);selected=-1;placing=null}));
$('undo').onclick=()=>{if(undoStack.length){redoStack.push(copy(state));state=undoStack.pop();selected=-1;placing=null;render();notice('Undid last room edit.')}};
$('redo').onclick=()=>{if(redoStack.length){undoStack.push(copy(state));state=redoStack.pop();selected=-1;placing=null;render();notice('Restored room edit.')}};
$('placeHere').onclick=()=>{if(placing==='move'){mutate(()=>{[obj()[1],obj()[2]]=bound(200,112,obj()[4]);placing=null})}else if(placing!==null)placeAt(placing,200,112)};
$('cancelPlace').onclick=()=>{placing=null;render();notice('Placement canceled.')};
$('movePoint').onclick=()=>{if(obj()){placing='move';render();canvas.focus({preventScroll:true});notice('Click the new position for '+furniture[obj()[0]]+'.')}};
$('remove').onclick=()=>mutate(()=>{if(selected>=0)layout().splice(selected+2,1);selected=-1});
function shiftLayer(d){let n=selected+d;if(n<0||n>=layout().length-2)return;mutate(()=>{[layout()[selected+2],layout()[n+2]]=[layout()[n+2],layout()[selected+2]];selected=n})}
$('back').onclick=()=>shiftLayer(-1);$('forward').onclick=()=>shiftLayer(1);
$('reset').onclick=()=>{if(layout().length>2&&confirm('Remove all furniture from this room?'))mutate(()=>{state.rooms[state.roomSlot]=layout().slice(0,2);selected=-1})};
$('save').onclick=()=>{try{if(state.roomSchema===2){localStorage.setItem('boer-room-studio-v2',JSON.stringify(state))}else{localStorage.setItem('boer-room-studio-v1',JSON.stringify(state));localStorage.removeItem('boer-room-studio-v2')}notice('Saved in this browser.')}catch{notice('Local storage unavailable. Export a room file instead.')}};
$('export').onclick=()=>{const u=URL.createObjectURL(new Blob([JSON.stringify(state,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=u;a.download='BOER-Buddy-Rooms.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);notice('Room layout exported.')};
$('import').onclick=()=>$('file').click();
$('file').onchange=async()=>{const f=$('file').files[0];$('file').value='';if(!f)return;try{if(f.size>8192)throw Error();const v=JSON.parse(await f.text());if(!valid(v))throw Error();mutate(()=>{state=v;selected=-1;placing=null});notice('Room layouts imported.')}catch{notice('Invalid room file. Only the BOER room schema is accepted.')}};
const canvas=$('room'),c=canvas.getContext('2d'),tile=document.createElement('canvas');tile.width=400;tile.height=140;
const tc=tile.getContext('2d'),pixels=new Uint16Array(400*140),image=tc.createImageData(400,140);
function draw(){
 RoomArt.render(layout(),pixels,weather(),Math.floor(performance.now()));RoomArt.rgba(pixels,image.data);tc.putImageData(image,0,0);c.setTransform(1,0,0,1,0,0);c.imageSmoothingEnabled=false;c.drawImage(tile,0,0,800,280);
 if(obj()){const b=RoomArt.bounds(obj());c.strokeStyle='#f2e4ff';c.lineWidth=2;c.setLineDash([7,4]);c.strokeRect(b.left*2,b.top*2,(b.right-b.left)*2,(b.bottom-b.top)*2);c.setLineDash([])}
}
function scheduleDraw(){if(!paintFrame)paintFrame=requestAnimationFrame(()=>{paintFrame=0;draw()})}
function render(){const r=layout();$('roomWeather').value=weather();$('roomWeather').disabled=connected&&!weatherSupported;$('weatherHint').textContent=connected&&!weatherSupported?'This Buddy version supports static rooms only.':RoomArt.movingWeather(r,weather())?'Weather is animated inside windows.':'Add a Window to see animated weather.';if(selected>=r.length-2)selected=-1;const o=selected>=0?obj():null;$('wall').value=r[0];$('floor').value=r[1];$('enabled').checked=state.customRoom;$('count').textContent=(r.length-2)+' / 10 objects';$('undo').disabled=!undoStack.length;$('redo').disabled=!redoStack.length;$('placement').dataset.active=String(placing!==null);$('placeHere').disabled=placing===null;$('cancelPlace').disabled=placing===null;$('placingLabel').textContent=placing==='move'?'Choose a new position':placing!==null?'Place '+furniture[placing]:'Choose furniture';canvas.dataset.mode=placing!==null?'place':obj()?'selected':'idle';document.querySelectorAll('[data-slot]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.slot)===state.roomSlot)));$('catalog').querySelectorAll('button').forEach(b=>{b.disabled=r.length>=12;b.setAttribute('aria-pressed',String(placing===Number(b.dataset.type)))});const list=$('objects'),types=r.slice(2).map(o=>o[0]).join(',');if(list.dataset.types!==types){list.dataset.types=types;list.replaceChildren(...r.slice(2).map((o,i)=>{const b=document.createElement('button');b.textContent=(i+1)+'. '+furniture[o[0]];b.onclick=()=>select(i);return b}))}Array.from(list.children).forEach((b,i)=>b.setAttribute('aria-pressed',String(i===selected)));const active=list.children[selected];if(active){const viewport=list.getBoundingClientRect(),row=active.getBoundingClientRect();if(list.scrollHeight>list.clientHeight){if(row.bottom>viewport.bottom)list.scrollTop+=Math.ceil(row.bottom-viewport.bottom);else if(row.top<viewport.top)list.scrollTop-=Math.ceil(viewport.top-row.top)}if(list.scrollWidth>list.clientWidth){if(row.right>viewport.right)list.scrollLeft+=Math.ceil(row.right-viewport.right);else if(row.left<viewport.left)list.scrollLeft-=Math.ceil(viewport.left-row.left)}}$('details').hidden=!o;$('empty').hidden=!!o;if(o){$('object-title').textContent=furniture[o[0]];$('paint').value=o[3];$('size').value=o[4];$('x').value=o[1];$('y').value=o[2];$('back').disabled=selected===0;$('forward').disabled=selected===r.length-3}draw()}
function pointer(e){const b=canvas.getBoundingClientRect();return [(e.clientX-b.left)*400/b.width,(e.clientY-b.top)*140/b.height]}
function position(e){const [x,y]=pointer(e);if(placing==='move'&&obj()){mutate(()=>{[obj()[1],obj()[2]]=bound(x,y,obj()[4]);placing=null});return true}if(typeof placing==='number'){placeAt(placing,x,y);return true}return false}
canvas.onpointerdown=e=>{if(e.button!==0||drag)return;if(position(e)){canvas.focus({preventScroll:true});return}const [x,y]=pointer(e),i=RoomArt.hit(layout(),x,y);select(i);if(i<0)return;const o=obj();drag={id:e.pointerId,dx:o[1]-x,dy:o[2]-y,startX:e.clientX,startY:e.clientY,before:copy(state),moved:false};canvas.setPointerCapture(e.pointerId);canvas.focus({preventScroll:true})};
canvas.onpointermove=e=>{if(!drag||drag.id!==e.pointerId||!obj())return;if(!drag.moved&&Math.hypot(e.clientX-drag.startX,e.clientY-drag.startY)<3)return;drag.moved=true;let [x,y]=pointer(e);[obj()[1],obj()[2]]=bound(x+drag.dx,y+drag.dy,obj()[4]);$('x').value=obj()[1];$('y').value=obj()[2];scheduleDraw()};
function finishDrag(e,cancel=false){if(!drag||drag.id!==e.pointerId)return;const d=drag;drag=null;if(cancel){state=d.before;render();return}if(d.moved&&JSON.stringify(d.before)!==JSON.stringify(state)){remember(d.before);notice('Object moved. Save or apply when ready.')}render()}
canvas.onpointerup=e=>finishDrag(e);canvas.onpointercancel=e=>finishDrag(e,true);canvas.onlostpointercapture=e=>finishDrag(e,true);
canvas.ondragover=e=>{if(typeof placing==='number'){e.preventDefault();e.dataTransfer.dropEffect='copy'}};
canvas.ondrop=e=>{e.preventDefault();if(typeof placing==='number')position(e)};
canvas.onkeydown=e=>{if(e.key==='Escape'&&placing!==null){e.preventDefault();placing=null;render();notice('Placement canceled.');return}if((e.key==='Enter'||e.key===' ')&&placing!==null){e.preventDefault();$('placeHere').click();return}const move={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];if(move&&selected>=0&&placing===null){e.preventDefault();mutate(()=>{const o=obj();[o[1],o[2]]=bound(o[1]+move[0]*(e.shiftKey?5:1),o[2]+move[1]*(e.shiftKey?5:1),o[4])})}};
const loop='http://127.0.0.1:8766',local=location.origin===loop;
async function request(path,method='GET',data){const h={'X-Boer-Room-Key':token};if(data)h['Content-Type']='application/json';let r=await fetch(loop+path,{method,headers:h,body:data?JSON.stringify(data):undefined,cache:'no-store',credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(5000)});if(!r.ok)throw Error('Connection denied or expired. Reopen Room Studio from Buddy.');return r.json()}
function connection(on){connected=on;if(!on){pairedLayout=null;weatherSupported=false;}$('website').hidden=!(on&&local);$('connection').textContent=on?'PC connected':'Offline editor';$('connect').textContent=on?'Disconnect':'Connect PC';$('apply').disabled=!on;render()}
$('connect').onclick=()=>{if(connected){token='';connection(false);notice('Disconnected.');return}$('pairStatus').textContent='';$('pair').showModal()};
async function pair(){let key=$('token').value.trim();$('token').value='';if(!/^[0-9a-f]{32}$/.test(key)){ $('pairStatus').textContent='Enter the 32-character key from Buddy.';return}token=key;try{let r=await request('/room/current');if(!valid(r.layout))throw Error();if($('readCurrent').checked){state=r.layout;undoStack=[];redoStack=[];selected=-1;placing=null;render()}pairedLayout=copy(r.layout);weatherSupported=r.roomWeatherSupported===true;connection(true);$('pair').close();notice('Connected privately to Buddy. Apply when you are happy with the layout.')}catch{token='';connection(false);if(!$('pair').open)$('pair').showModal();$('pairStatus').textContent='Could not connect. Open the local editor from Buddy to avoid browser local-network restrictions.'}}
$('pairNow').onclick=pair;
$('apply').onclick=async()=>{if(!connected)return;$('apply').disabled=true;try{const payload=copy(state);if(!weatherSupported&&payload.roomSchema===2){if(payload.roomWeather.some(w=>w!==0)){notice('This Buddy version does not support animated weather. Export your room or update Buddy.');$('apply').disabled=false;return}payload.roomSchema=1;delete payload.roomWeather}if(pairedLayout?.roomSchema===2&&payload.roomSchema===1){payload.roomSchema=2;payload.roomWeather=[0,0,0]}const r=await request('/room/apply','POST',payload);if(r.queued!==true)throw Error();notice('Sent to Buddy. Check the application for confirmation.');token='';connection(false)}catch{token='';connection(false);notice('Could not apply. Reopen Room Studio from Buddy or export the layout.')}};
$('website').onclick=()=>{if(local&&connected&&token){if(pairedLayout&&JSON.stringify(state)!==JSON.stringify(pairedLayout)&&!confirm('Your unsent local edits will not transfer to the public editor. Export them first, or continue and reopen the current Buddy layout?'))return;const target='https://thatboer.github.io/Boer-Buddy/room-studio/#'+token;token='';connection(false);location.assign(target)}};
// Weather only redraws visible, enabled window scenes; static rooms keep event-driven rendering.
setInterval(()=>{if(!document.hidden&&RoomArt.movingWeather(layout(),weather()))scheduleDraw()},100);
const hash=location.hash.slice(1);if((local||location.origin==='https://thatboer.github.io')&&/^[0-9a-f]{32}$/.test(hash)){history.replaceState(null,'',location.pathname);$('token').value=hash;if(local)pair();else $('pair').showModal()}else if(location.hash)history.replaceState(null,'',location.pathname);
render();
