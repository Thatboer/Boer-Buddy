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
 if(!d||Object.keys(d).sort().join(',')!=='customRoom,roomSchema,roomSlot,rooms'||d.roomSchema!==1||typeof d.customRoom!=='boolean'||!int(d.roomSlot,0,2)||!Array.isArray(d.rooms)||d.rooms.length!==3)return false;
 return d.rooms.every(r=>Array.isArray(r)&&r.length>=2&&r.length<=12&&int(r[0],0,5)&&int(r[1],0,5)&&r.slice(2).every(o=>Array.isArray(o)&&o.length===5&&int(o[0],0,9)&&int(o[3],0,7)&&int(o[4],0,2)&&int(o[1],24+8*o[4],375-8*o[4])&&int(o[2],30+10*o[4],138)));
}
let state=initial(),selected=-1,undoStack=[],drag=null,token='',connected=false;
try{let saved=JSON.parse(localStorage.getItem('boer-room-studio-v1'));if(valid(saved))state=saved}catch{}
const layout=()=>state.rooms[state.roomSlot], obj=()=>selected>=0?layout()[selected+2]:null;
const notice=msg=>{$('status').textContent=msg};
function remember(){undoStack.push(copy(state));if(undoStack.length>50)undoStack.shift()}
function mutate(fn){remember();fn();render()}
function select(i){selected=i;render()}
function options(id,list){$(id).replaceChildren(...list.map((v,i)=>new Option(v,i)))}
options('wall',walls);options('floor',floors);options('paint',paints);
function itemButton(name,icon,i){const b=document.createElement('button');b.type='button';const s=document.createElement('span');s.textContent=icon;b.append(s,document.createTextNode(name));b.onclick=()=>{if(layout().length>=12)return;mutate(()=>{const size=1;layout().push([i,200,112,0,size]);selected=layout().length-3})};return b}
$('catalog').replaceChildren(...furniture.map((n,i)=>itemButton(n,symbols[i],i)));
function pick(id,fn){$(id).onchange=()=>mutate(()=>fn(Number($(id).value)))}
pick('wall',v=>layout()[0]=v);pick('floor',v=>layout()[1]=v);pick('paint',v=>{if(obj())obj()[3]=v});pick('size',v=>{if(obj()){obj()[4]=v;[obj()[1],obj()[2]]=bound(obj()[1],obj()[2],v)}});for(const id of ['x','y'])pick(id,v=>{if(obj()&&Number.isFinite(v)){[obj()[1],obj()[2]]=bound(id==='x'?v:obj()[1],id==='y'?v:obj()[2],obj()[4])}});
$('enabled').onchange=()=>mutate(()=>state.customRoom=$('enabled').checked);
document.querySelectorAll('[data-slot]').forEach(b=>b.onclick=()=>mutate(()=>{state.roomSlot=Number(b.dataset.slot);selected=-1}));
$('undo').onclick=()=>{if(undoStack.length){state=undoStack.pop();selected=-1;render()}};
$('remove').onclick=()=>mutate(()=>{if(selected>=0)layout().splice(selected+2,1);selected=-1});
function shiftLayer(d){let n=selected+d;if(n<0||n>=layout().length-2)return;mutate(()=>{[layout()[selected+2],layout()[n+2]]=[layout()[n+2],layout()[selected+2]];selected=n})}
$('back').onclick=()=>shiftLayer(-1);$('forward').onclick=()=>shiftLayer(1);
$('reset').onclick=()=>{if(layout().length>2&&confirm('Remove all furniture from this room?'))mutate(()=>{state.rooms[state.roomSlot]=layout().slice(0,2);selected=-1})};
$('save').onclick=()=>{try{localStorage.setItem('boer-room-studio-v1',JSON.stringify(state));notice('Saved in this browser.')}catch{notice('Local storage unavailable. Export a room file instead.')}};
$('export').onclick=()=>{const u=URL.createObjectURL(new Blob([JSON.stringify(state,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=u;a.download='BOER-Buddy-Rooms.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);notice('Room layout exported.')};
$('import').onclick=()=>$('file').click();
$('file').onchange=async()=>{const f=$('file').files[0];$('file').value='';if(!f)return;try{if(f.size>8192)throw Error();const v=JSON.parse(await f.text());if(!valid(v))throw Error();mutate(()=>{state=v;selected=-1});notice('Room layouts imported.')}catch{notice('Invalid room file. Only the BOER room schema is accepted.')}};
const canvas=$('room'),c=canvas.getContext('2d');function rect(x,y,w,h,col,r=2){c.fillStyle=col;c.beginPath();c.roundRect(x,y,w,h,r);c.fill()}
const dark='#20212e',edge='#171923',light='#e9e0ce';
function paint(o){const [type,x,y,color,size]=o,s=.75+size*.25,p=pp[color];c.save();c.translate(x,y);c.scale(s,s);const R=(x,y,w,h,a=p,r=2)=>rect(x,y,w,h,a,r);
 const shadow=()=>{c.fillStyle='#17192335';c.beginPath();c.ellipse(0,0,25,4,0,0,Math.PI*2);c.fill()};
 switch(type){
 case 0:shadow();R(-34,-15,68,15,'#563c38');R(-36,-31,9,28,p);R(-28,-22,57,17,light);R(-11,-22,40,14,p);R(-28,-24,14,9,'#f4e8d3');break;
 case 1:shadow();R(-30,-16,60,6,'#563c38');R(-26,-10,4,10,'#563c38');R(22,-10,4,10,'#563c38');R(-22,-42,31,22,dark);R(-19,-39,25,16,p);R(-9,-20,5,4,dark);R(14,-40,13,24,dark);R(17,-36,7,13,p);R(-19,-15,30,3,edge);break;
 case 2:shadow();R(-10,-34,20,25,p,5);R(-14,-15,28,7,p,4);R(-2,-8,4,8,dark);R(-12,-3,24,3,dark);break;
 case 3:shadow();R(-22,-52,44,52,'#5b403b');R(-19,-49,38,46,dark);for(let i=0;i<3;i++){R(-19,-34+14*i,38,3,p);for(let j=0;j<4;j++)R(-16+8*j,-46+14*i,6,12,pp[(color+j)%8])}break;
 case 4:shadow();R(-12,-18,24,18,p);R(-2,-40,4,25,'#41685c');for(const [a,b] of [[-10,-40],[3,-46],[-14,-30],[6,-32]])R(a,b,12,9,'#7fba91',4);break;
 case 5:shadow();R(-12,-3,24,3,dark);R(-2,-43,4,40,dark);R(-17,-48,34,16,p,5);R(-11,-33,22,3,light);break;
 case 6:shadow();R(-14,-36,28,36,dark,4);R(-9,-31,18,18,p,9);R(-5,-27,10,10,edge,5);R(-6,-10,12,7,p,4);break;
 case 7:R(-20,-40,40,40,edge);R(-17,-37,34,34,p);R(-13,-15,26,10,'#373348');R(-9,-33,18,13,'#e9dfc9',6);break;
 case 8:R(-27,-42,54,42,'#563c38');R(-24,-39,48,36,p);R(-24,-39,48,18,'#deebd8');R(-1,-39,2,36,'#563c38');R(-24,-22,48,2,'#563c38');break;
 case 9: R(-34,-11,68,11,p,7);R(-26,-8,52,5,'#ffffff40',3);break;
 }c.restore()}
function draw(){c.setTransform(2,0,0,2,0,0);c.clearRect(0,0,400,140);rect(0,0,400,105,wp[layout()[0]],0);rect(0,105,400,35,fp[layout()[1]],0);rect(0,103,400,3,'#17192350',0);for(let x=0;x<400;x+=45)rect(x,108,1,32,'#ffffff10',0);layout().slice(2).forEach(paint);if(selected>=0&&obj()){let [,x,y,,s]=obj();c.strokeStyle='#fff';c.lineWidth=1;c.setLineDash([3,2]);const scale=.75+s*.25;c.strokeRect(x-36*scale,y-54*scale,72*scale,56*scale);c.setLineDash([])}}
function render(){const r=layout();if(selected>=r.length-2)selected=-1;const o=selected>=0?obj():null;$('wall').value=r[0];$('floor').value=r[1];$('enabled').checked=state.customRoom;$('count').textContent=(r.length-2)+' / 10 objects';$('undo').disabled=!undoStack.length;document.querySelectorAll('[data-slot]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.slot)===state.roomSlot)));$('catalog').querySelectorAll('button').forEach(b=>b.disabled=r.length>=12);$('objects').replaceChildren(...r.slice(2).map((o,i)=>{const b=document.createElement('button');b.textContent=(i+1)+'. '+furniture[o[0]];b.setAttribute('aria-pressed',String(i===selected));b.onclick=()=>select(i);return b}));$('details').hidden=!o;$('empty').hidden=!!o;if(o){$('object-title').textContent=furniture[o[0]];$('paint').value=o[3];$('size').value=o[4];$('x').value=o[1];$('y').value=o[2];$('back').disabled=selected===0;$('forward').disabled=selected===r.length-3}draw()}
function pointer(e){const b=canvas.getBoundingClientRect();return [(e.clientX-b.left)*400/b.width,(e.clientY-b.top)*140/b.height]}
canvas.onpointerdown=e=>{if(e.button!==0)return;const [x,y]=pointer(e);const r=layout();for(let i=r.length-1;i>=2;i--){let [,ox,oy,,s]=r[i];const z=.75+s*.25;if(Math.abs(ox-x)<=36*z&&y>=oy-54*z&&y<=oy+4){selected=i-2;remember();drag={id:e.pointerId,dx:ox-x,dy:oy-y};canvas.setPointerCapture(e.pointerId);canvas.focus();render();return}}select(-1)};
canvas.onpointermove=e=>{if(!drag||drag.id!==e.pointerId||!obj())return;let [x,y]=pointer(e);[obj()[1],obj()[2]]=bound(x+drag.dx,y+drag.dy,obj()[4]);$('x').value=obj()[1];$('y').value=obj()[2];draw()};
canvas.onpointerup=canvas.onpointercancel=()=>{drag=null;render()};
canvas.onkeydown=e=>{const move={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];if(move&&selected>=0){e.preventDefault();mutate(()=>{const o=obj();[o[1],o[2]]=bound(o[1]+move[0]*(e.shiftKey?5:1),o[2]+move[1]*(e.shiftKey?5:1),o[4])})}};
const loop='http://127.0.0.1:8766',local=location.origin===loop;
async function request(path,method='GET',data){const h={'X-Boer-Room-Key':token};if(data)h['Content-Type']='application/json';let r=await fetch(loop+path,{method,headers:h,body:data?JSON.stringify(data):undefined,cache:'no-store',credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(5000)});if(!r.ok)throw Error('Connection denied or expired. Reopen Room Studio from Buddy.');return r.json()}
function connection(on){connected=on;$('website').hidden=!(on&&local);$('connection').textContent=on?'PC connected':'Offline editor';$('connect').textContent=on?'Disconnect':'Connect PC';$('apply').disabled=!on}
$('connect').onclick=()=>{if(connected){token='';connection(false);notice('Disconnected.');return}$('pairStatus').textContent='';$('pair').showModal()};
async function pair(){let key=$('token').value.trim();$('token').value='';if(!/^[0-9a-f]{32}$/.test(key)){ $('pairStatus').textContent='Enter the 32-character key from Buddy.';return}token=key;try{let r=await request('/room/current');if(!valid(r.layout))throw Error();if($('readCurrent').checked){remember();state=r.layout;selected=-1;render()}connection(true);$('pair').close();notice('Connected privately to Buddy. Apply when you are happy with the layout.')}catch{token='';connection(false);$('pairStatus').textContent='Could not connect. Open the local editor from Buddy to avoid browser local-network restrictions.'}}
$('pairNow').onclick=pair;
$('apply').onclick=async()=>{if(!connected)return;$('apply').disabled=true;try{const r=await request('/room/apply','POST',state);if(r.queued!==true)throw Error();notice('Sent to Buddy. Check the application for confirmation.');token='';connection(false)}catch{token='';connection(false);notice('Could not apply. Reopen Room Studio from Buddy or export the layout.')}};
$('website').onclick=()=>{if(local&&connected&&token){const target='https://thatboer.github.io/Boer-Buddy/room-studio/#'+token;token='';connection(false);location.assign(target)}};
const hash=location.hash.slice(1);if((local||location.origin==='https://thatboer.github.io')&&/^[0-9a-f]{32}$/.test(hash)){history.replaceState(null,'',location.pathname);$('token').value=hash;if(local)pair();else $('pair').showModal()}else if(location.hash)history.replaceState(null,'',location.pathname);
render();
