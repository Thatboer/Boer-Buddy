"""Byte-for-byte native/JavaScript room background parity on RGB565 buffers."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess, json, random, sys
ROOT=Path(__file__).resolve().parents[1]
SOURCE=(ROOT/'src/scene.cpp').read_text()
primitives=SOURCE[SOURCE.index('Pixel rgb(C c)'):SOURCE.index('void shine(')]
# Include only primitives used by customRoomArt, exact source.
art=SOURCE[SOURCE.index('void customRoomArt('):SOURCE.index('\nvoid room(',SOURCE.index('void customRoomArt('))]
head='''
#include <iostream>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include "room_editor.hpp"
using C=unsigned;using Pixel=uint16_t;
constexpr int W=400,H=140;
static Pixel work[W*H];
'''
main='''
int main(){
 int cases;std::cin>>cases;
 while(cases--){
 RoomEditor::Layout l;uint32_t time;std::cin>>l.wall>>l.floor>>l.count>>l.weather>>time;
 for(int i=0;i<l.count;i++){auto& o=l.items[i];std::cin>>o.type>>o.x>>o.y>>o.color>>o.size;}
 customRoomArt(l);
 RoomEditor::windowWeather(l,time,[](int x,int y,unsigned color,int alpha){
   if(x<0||x>=W||y<0||y>=H)return;
   Pixel p=work[y*W+x];C behind=((p&63488)<<8)|((p&2016)<<5)|((p&31)<<3);
   dot(x,y,mix(behind,color,alpha));
 });
 std::cout.write(reinterpret_cast<const char*>(work),sizeof(work));
 }
}
'''
# Compare the preset inventory itself before rendering, including sanitization.
with TemporaryDirectory() as tmp:
 p=Path(tmp);(p/'preset.cpp').write_text(r"""
#include "room_editor.hpp"
#include <iostream>
int main(){for(int i=0;i<RoomEditor::presetCount;i++){
 auto l=RoomEditor::preset(i);std::cout<<RoomEditor::presetNames[i]<<"|" <<l.wall<<" "<<l.floor;
 for(int k=0;k<l.count;k++){auto o=l.items[k];std::cout<<" "<<o.type<<" "<<o.x<<" "<<o.y<<" "<<o.color<<" "<<o.size;}
 std::cout<<"\n";
}}
""")
 subprocess.run(['g++','-std=c++17','-O2','-I',str(ROOT/'include'),str(p/'preset.cpp'),'-o',str(p/'preset')],check=True)
 native=subprocess.check_output([str(p/'preset')],text=True).splitlines()
 presets=json.loads(subprocess.check_output(['node','-e','console.log(JSON.stringify(require(process.argv[1]).presets))',str(ROOT/'companion/room_editor/room-art.js')]))
 expected=[v['name']+'|'+' '.join(map(str,v['room'][:2]+[n for item in v['room'][2:] for n in item])) for v in presets]
 assert native==expected,(native,expected)
 print(f'PASS: {len(presets)} preset inventories identical')
rng=random.Random(476)
cases=[v["room"] for v in presets]+[[w,f] for w in range(6) for f in range(6)]
for t in range(10):
 for c in range(8):
  for s in range(3):
   cases.append([t%6,c%6,[t,24+8*s,30+10*s,c,s]])
   cases.append([t%6,c%6,[t,375-8*s,138,c,s]])
for i in range(48):
 room=[i%6,(i//6)%6]
 for t in range(10):
  s=rng.randrange(3);room.append([t,rng.randrange(24+8*s,376-8*s),rng.randrange(30+10*s,139),rng.randrange(8),s])
 rng.shuffle(room[2:]) # order permutation below, retained explicitly
 if i%2:room=room[:2]+list(reversed(room[2:]))
 cases.append(room)
# Rug artwork bounds on the native RGB565 canvas are 13 logical pixels
# high at medium size. A centre anchor at y=86 places that sprite at y=80
# (within one pixel), while the old y=100 places it far below the tap.
rug_case=len(cases)
cases.extend([[0,0],[0,0,[9,100,86,0,1]],[0,0,[9,100,100,0,1]]])
frames=[(0,0)]*len(cases)
weather_start=len(cases)
for room in [v['room'] for v in presets]+[[0,0,[8,40,138,1,2],[8,359,138,0,2],[1,359,130,5,2]],[0,0,[4,60,110,0,1]]]:
 for mode in range(1,6):
  for time in (0,777,2250,4294967295):
   cases.append(room);frames.append((mode,time))
# A larger bookshelf in front of a small window completely occludes
# weather; the effect must never paint over foreground furniture.
occluded_case=len(cases)
occluded=[0,0,[8,80,90,1,0],[3,80,90,7,2]]
cases+= [occluded,occluded,occluded];frames += [(0,0),(1,1000),(2,2000)]
data=[str(len(cases))]
for r,(mode,time) in zip(cases,frames):data.append(' '.join(map(str,[r[0],r[1],len(r)-2,mode,time]))+' '+ ' '.join(' '.join(map(str,o)) for o in r[2:]))
with TemporaryDirectory() as tmp:
 p=Path(tmp);(p/'native.cpp').write_text(head+primitives+art+main)
 subprocess.run(['g++','-std=c++17','-O2','-I',str(ROOT/'include'),str(p/'native.cpp'),'-o',str(p/'native')],check=True)
 native=subprocess.check_output([str(p/'native')],input=('\n'.join(data)+'\n').encode())
 script="const fs=require('fs'),art=require(process.argv[1]);for(const [room,[mode,time]] of JSON.parse(fs.readFileSync(0,'utf8'))){const pixels=art.render(room,undefined,mode,time);process.stdout.write(Buffer.from(pixels.buffer));}"
 web=subprocess.check_output(['node','-e',script,str(ROOT/'companion/room_editor/room-art.js')],input=json.dumps(list(zip(cases,frames))).encode())
 assert len(native)==len(web)==len(cases)*400*140*2
 for i in range(len(cases)):
  offset=i*400*140*2;end=offset+400*140*2
  assert native[offset:end]==web[offset:end],f'RGB565 mismatch for case {i}: {cases[i]}'
 import struct
 dims=400*140
 def changed_rows(a,b):
  a=struct.unpack_from('<'+str(dims)+'H',native,a*dims*2)
  b=struct.unpack_from('<'+str(dims)+'H',native,b*dims*2)
  return sorted({i//400 for i,(x,y) in enumerate(zip(a,b)) if x!=y})
 centred=changed_rows(rug_case,rug_case+1);old=changed_rows(rug_case,rug_case+2)
 assert centred and abs((centred[0]+centred[-1])/2-80)<=1,centred
 assert old and (old[0]+old[-1])/2-80>=10,old
 print('PASS: actual medium rug RGB565 bounds centre at tap; previous placement is displaced')
 # All weather modes animate for the first visible window preset.
 for k in range(5):
  i=weather_start+k*4
  off=lambda n:n*dims*2
  assert native[off(i):off(i+1)]!=native[off(i+1):off(i+2)],(k,'weather frozen')
 # A room without any window is pixel-identical regardless of mode/time.
 off=lambda n:n*dims*2
 last=weather_start+7*20
 assert all(native[off(last):off(last+1)]==native[off(i):off(i+1)] for i in range(last,last+20))
 assert all(native[off(occluded_case):off(occluded_case+1)]==native[off(i):off(i+1)] for i in range(occluded_case+1,occluded_case+3))
 print(f'PASS: {len(cases)} native/web RGB565 frames byte-identical, including {len(cases)-weather_start} real animated weather frames')
