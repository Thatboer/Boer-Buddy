'use strict';
// Native-compatible RGB565 room background. Mirrors src/scene.cpp customRoomArt
// (avatar and application overlays are intentionally not part of room geometry).
(function(){
const W=400,H=140;
const rgb=c=>((c>>8)&0xf800)|((c>>5)&0x7e0)|((c>>3)&31);
const mix=(a,b,t)=>{t=Math.max(0,Math.min(256,t));const part=mask=>((((a&mask)*(256-t)+(b&mask)*t)>>>8)&mask);return part(0xff00ff)|part(0xff00)};
function render(scene,work=new Uint16Array(W*H),weather=0,time=0){
function dot(x,y,c){if(x>=0&&x<W&&y>=0&&y<H)work[y*W+x]=rgb(c)}
function box(x,y,w,h,c){const a=Math.max(0,x),b=Math.min(W,x+w);if(a>=b)return;const p=rgb(c);for(let j=Math.max(0,y);j<Math.min(y+h,H);j++)work.fill(p,j*W+a,j*W+b)}
function line(x,y,u,v,t,c){const n=Math.max(Math.abs(x-u),Math.abs(y-v));for(let i=0;i<=n;i++)box(x+Math.trunc((u-x)*i/Math.max(n,1)),y+Math.trunc((v-y)*i/Math.max(n,1)),t,t,c)}
function glow(x,y,radius,color,alpha){for(let j=Math.max(0,y-radius);j<Math.min(y+radius,H);j++)for(let i=Math.max(0,x-radius);i<Math.min(x+radius,W);i++){const r2=(x-i)**2+(y-j)**2;if(r2>=radius**2)continue;const a=Math.trunc((radius**2-r2)*alpha/(radius**2)),p=work[j*W+i];dot(i,j,mix(((p&63488)<<8)|((p&2016)<<5)|((p&31)<<3),color,Math.trunc(a*a/256)))}}
    const wall=[0x38314d,0xc4c9ce,0x415d54,0xc58b81,0x456b88,0x39424c];
    const floor=[0x95664a,0x535969,0xd0af81,0x573b3b,0x986778,0x4b7a79];
    const paint=[0xb38aff,0x65b6df,0x85b78c,0xe2b465,0xe7889f,0xe8dfc9,0x757f96,0x8b6252];
    const wc=wall[scene[0]], fc=floor[scene[1]], trim=mix(wc,0x242333,125);
    for(let y=0;y<108;y++)box(0,y,W,1,mix(wc,0x19182a,Math.trunc(y/2)));
    for(let x=4;x<W;x+=48)box(x,0,1,105,mix(wc,trim,75));
    box(0,103,W,5,trim);box(0,103,W,1,mix(wc,0xffffff,70));
    for(let y=108;y<H;y++)box(0,y,W,1,mix(fc,0x211928,(y-108)*2));
    for(let y=112;y<H;y+=7)box(0,y,W,1,mix(fc,0x221f2a,85));
    for(let x=-130;x<500;x+=51)line(200+Math.trunc((x-200)/2),108,x,139,1,mix(fc,0x28232b,90));
    // Each object is hand-drawn in a fixed logical box, then scaled by its own size.
    // List order is the layer order and the avatar always remains visible in front.
    for(let k=2;k<scene.length;k++){
        const [type,x,y,color,size]=scene[k]; const c=paint[color],dark=mix(c,0x161923,170),light=mix(c,0xfff8ee,100);
        const scale=150+size*50;
        const X=v=>x+Math.trunc(v*scale/200);
        const Y=v=>y+Math.trunc(v*scale/200);
        const b=(x,y,w,h,k)=>box(X(x),Y(y),Math.max(1,X(x+w)-X(x)),Math.max(1,Y(y+h)-Y(y)),k);
        const l=(x,y,x2,y2,t,k)=>line(X(x),Y(y),X(x2),Y(y2),t,k);
        switch(type){
        case 0: // Bed
            b(-30,-36,7,34,dark);b(-29,-34,4,22,c);b(-30,-24,60,20,dark);b(-30,-22,58,12,light);
            b(-26,-21,14,10,0xf5ebdf);b(-9,-22,37,17,c);b(-9,-12,37,4,light);
            b(-28,-4,4,4,dark);b(24,-4,4,4,dark);break;
        case 1: // Desk + desktop tower
            b(-27,-16,54,4,dark);b(-24,-12,3,12,dark);b(22,-12,3,12,dark);
            b(-18,-38,30,20,dark);b(-16,-36,26,16,0x193043);b(-14,-34,20,2,c);
            b(-13,-29,13,2,light);b(-5,-18,4,3,dark);b(-10,-15,14,2,dark);
            b(16,-34,10,18,dark);b(18,-31,6,2,c);b(19,-25,4,4,light);break;
        case 2:
            b(-13,-35,26,21,dark);b(-11,-33,22,17,c);b(-15,-12,30,5,light);b(-2,-7,4,6,dark);
            l(0,-3,-12,0,2,dark);l(0,-3,12,0,2,dark);b(-13,-2,4,2,0x20222b);b(10,-2,4,2,0x20222b);break;
        case 3:
            b(-23,-38,46,38,dark);b(-21,-36,42,34,mix(c,0x252735,100));
            for(let y=-35;y<-5;y+=12){b(-20,y+10,40,2,light);for(let n=0;n<5;n++)b(-18+n*7,y+1+(n%3),5,9-(n%3),paint[(color+n+1)%8]);}break;
        case 4:
            b(-9,-14,18,12,c);b(-10,-15,20,3,light);b(-7,-2,14,2,dark);l(0,-13,0,-32,2,0x6eaa7f);
            for(let j=0;j<4;j++){l(0,-16-j*4,(j%2?1:-1)*(7+j),-23-j*4,5,j%2?0x7ba98a:0x457961);}break;
        case 5:
            b(-12,-3,24,3,dark);b(-1,-28,2,26,light);b(-13,-39,26,12,c);b(-15,-29,30,3,light);
            glow(X(0),Y(-22),20,light,150);break;
        case 6:
            b(-12,-32,24,32,dark);b(-10,-30,20,28,c);b(-7,-26,14,11,dark);
            b(-8,-12,16,10,dark);b(-4,-23,8,5,light);b(-4,-9,8,5,light);break;
        case 7:
            b(-20,-34,40,34,dark);b(-18,-32,36,30,light);b(-15,-28,30,22,c);
            l(-14,-9,-3,-23,3,dark);l(-3,-23,8,-10,3,dark);l(8,-10,14,-19,3,dark);break;
        case 8:
            b(-30,-36,60,36,dark);b(-27,-33,54,30,mix(c,0xadcbe1,175));b(-27,-21,54,18,c);
            b(-2,-33,4,30,dark);b(-27,-19,54,3,dark);b(-31,-3,62,3,light);break;
        case 9:
            b(-30,-13,60,13,dark);b(-27,-12,54,10,c);b(-23,-10,46,6,light);b(-20,-9,40,4,c);break;
        }
    }

windowWeather(scene,weather,time,(x,y,color,alpha)=>{
 const p=work[y*W+x],behind=((p&63488)<<8)|((p&2016)<<5)|((p&31)<<3);
 dot(x,y,mix(behind,color,alpha));
});
return work;
}
function rgba(pixels,out){for(let i=0;i<pixels.length;i++){const p=pixels[i],r=p>>11,g=(p>>5)&63,b=p&31,j=i*4;out[j]=(r<<3)|(r>>2);out[j+1]=(g<<2)|(g>>4);out[j+2]=(b<<3)|(b>>2);out[j+3]=255}return out}
const halfWidths=[30,27,15,23,12,15,12,20,31,30],heights=[36,38,35,38,38,39,32,34,36,13];
function bounds(o){const scale=150+o[4]*50,span=Math.trunc(halfWidths[o[0]]*scale/200)+3,h=Math.trunc(heights[o[0]]*scale/200)+3;return {left:o[1]-span,right:o[1]+span,top:o[2]-h,bottom:o[2]+3}}
function hit(room,x,y){for(let i=room.length-1;i>=2;i--){const b=bounds(room[i]);if(x>=b.left&&x<=b.right&&y>=b.top&&y<=b.bottom)return i-2}return -1}
const presets=[{"name":"City - desk left","room":[0,1,[8,105,68,1,2],[7,318,64,0,1],[9,88,138,6,2],[1,86,119,1,2],[2,125,136,6,1],[0,310,136,0,2],[5,355,116,5,0],[4,42,118,2,0]]},{"name":"City - desk right","room":[5,0,[8,305,68,1,2],[7,85,66,6,1],[9,302,138,7,2],[0,82,136,5,2],[1,318,119,6,2],[2,278,136,0,1],[5,43,117,3,0],[4,365,118,2,0]]},{"name":"Woodland study","room":[2,2,[8,94,68,2,2],[7,325,65,3,1],[9,93,138,2,2],[3,49,121,7,1],[1,113,119,7,1],[2,138,137,2,0],[0,310,135,5,2],[4,264,120,2,1],[5,359,118,3,1]]},{"name":"Neon gaming den","room":[0,1,[8,100,65,1,2],[7,320,65,4,2],[9,306,138,0,2],[1,306,118,0,2],[2,269,137,4,1],[6,353,116,1,1],[6,257,118,1,0],[0,86,135,6,2],[5,42,116,4,0]]},{"name":"Coastal hideaway","room":[4,2,[8,92,67,1,2],[8,311,67,1,2],[9,314,138,1,2],[0,89,135,5,2],[4,138,118,2,0],[1,310,119,5,2],[2,263,136,1,1],[5,355,117,5,0]]},{"name":"Quiet reading nook","room":[3,3,[7,103,65,3,1],[8,306,67,5,2],[9,88,138,4,2],[3,53,121,7,2],[2,112,133,4,2],[5,143,114,3,1],[0,306,135,5,2],[4,355,118,2,0]]}];
// Same integer-only bounded weather geometry and frame clock as the device.
const weatherNames=['Static','Rain','Snow','Fog','Storm','Clouds'];
function weatherHash(v){v=(v^(v>>>16))>>>0;v=Math.imul(v,0x7feb352d)>>>0;v=(v^(v>>>15))>>>0;v=Math.imul(v,0x846ca68b)>>>0;return (v^(v>>>16))>>>0}
function movingWeather(room,mode){return mode>0&&room.slice(2).some(o=>o[0]===8)}
function windowWeather(room,mode,time,paint){
 if(!movingWeather(room,mode))return;
 time=time>>>0;
 for(let i=2;i<room.length;i++){
  const o=room[i],index=i-2;if(o[0]!==8)continue;
  const scale=150+o[4]*50,X=a=>o[1]+Math.trunc(a*scale/200),Y=a=>o[2]+Math.trunc(a*scale/200);
  const left=X(-27),right=X(27),top=Y(-33),bottom=Y(-3),w=right-left,h=bottom-top;
  if(w<=0||h<=0)continue;
  const point=(x,y,color,alpha)=>{
   if(x<left||x>=right||y<top||y>=bottom||(x>=X(-2)&&x<X(2))||(y>=Y(-19)&&y<Y(-16)))return;
   for(let j=i+1;j<room.length;j++){
    const p=room[j],s=150+p[4]*50,hw=Math.ceil(halfWidths[p[0]]*s/200),hh=Math.ceil(heights[p[0]]*s/200),pad=p[0]===5?10:1;
    if(x>=p[1]-hw-pad&&x<=p[1]+hw+pad&&y>=p[2]-hh-pad&&y<=p[2]+1+pad)return;
   }
   paint(x,y,color,alpha);
  };
  if(mode===3||mode===5){
   for(let k=0;k<5;k++){
    const hash=weatherHash(index*37+k+911),yy=top+((hash>>>8)%h);
    const xx=left+((Math.floor(time/(mode===3?110:80))+hash%(w+18))%(w+18))-18;
    for(let n=0;n<18;n++){const a=Math.trunc((mode===3?60:90)*(9-Math.abs(n-9))/9);point(xx+n,yy,0xe9f5ff,a);point(xx+n,yy+1,0xe9f5ff,Math.trunc(a/2))}
   }
  }else{
   const rain=mode===1||mode===4,storm=mode===4,count=rain?(storm?27:19):17;
   for(let k=0;k<count;k++){
    const hash=weatherHash(index*101+k+313),speed=rain?(storm?85:55)+hash%35:10+hash%15;
    const travel=(Math.floor(time*speed/1000)+(hash>>>9)%(h+8))>>>0;
    const yy=top+travel%(h+8)-4,xx=left+weatherHash((hash^Math.imul(Math.floor(travel/(h+8)),0x9e3779b9))>>>0)%w;
    if(rain){const len=storm?6:4;for(let n=0;n<len;n++)point(xx-Math.trunc(n/3),yy+n,0xe4f5ff,65+Math.trunc(n*95/len))}
    else{const drift=(Math.floor(time/260)+hash%8)%8,x=xx+(drift<4?drift:7-drift);point(x,yy,0xf5fcff,180);if(hash%3===0)point(x+1,yy,0xecfaff,110)}
   }
  }
 }
}
const api={render,rgba,bounds,hit,presets,weatherNames,movingWeather,W,H};
if(typeof module!=='undefined')module.exports=api;else window.RoomArt=Object.freeze(api);
})();
