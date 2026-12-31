// Original 2x pixel art. A static backplate, a small animated region and an RGB565 scanout.
#include "scene.hpp"
#include "widgets.hpp"
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#ifdef ARDUINO
#include <esp32-hal-psram.h>
#endif
namespace Scene {
namespace {
using C = unsigned;
using Pixel = uint16_t;
constexpr int W = 400, H = 140;
constexpr C ink = 0x120c28, lilac = 0xb38aff, white = 0xfff5ff, pink = 0xff8fbf;
Pixel *base, *work, *screen;
lv_image_dsc_t desc{};
unsigned seed;
int character = 0;
Presence::Frame presence{};
using Pose = Presence::Pose;
Pose poseFor(Mood mood) { return mood == Mood::Idle ? presence.pose : Pose::Rest; }
bool gesturing(Mood mood) {
    auto pose=poseFor(mood);
    return pose==Pose::Welcome||pose==Pose::Celebrate;
}
int breath(int ms, Mood mood, float amplitude=2.0f) {
    auto pose=poseFor(mood);
    if(pose==Pose::Drowsy)return 4+int(sinf(ms*.0017f));
    if(pose==Pose::Focus)return int(sinf(ms*.002f));
    if(pose==Pose::Music)return int(3.5f*sinf(ms*.007f));
    if(gesturing(mood))return -int(4.f*std::abs(sinf(presence.age*.007f)));
    return int(amplitude*sinf(ms*.003f));
}
int gaze(int ms, Mood mood) {
    if(mood==Mood::Processing)return 3;
    auto pose=poseFor(mood);
    if(pose==Pose::Curious)return int(4.f*sinf(float(presence.age)*.0039f));
    if(pose==Pose::Focus)return -1;
    // Small, smoothly varied glances; no abrupt left-right snapping.
    return int(2.4f*sinf(ms*.00083f)+.7f*sinf(ms*.0019f));
}
int eyeHeight(int ms,Mood mood,int regular,int listening) {
    if(mood==Mood::Disconnected)return 2;
    if(mood!=Mood::Error&&Presence::blinking(uint32_t(ms),unsigned(character)))return 2;
    switch(poseFor(mood)){
        case Pose::Drowsy:return 5;
        case Pose::Focus:return regular-3;
        case Pose::Welcome: case Pose::Celebrate:return regular+2;
        default:return mood==Mood::Listening?listening:regular;
    }
}
int roomTheme=-1, requestedTheme=0, roomBackground=-1, requestedBackground=0;
int roomStyle=-1, requestedRoomStyle=0;
bool roomLamp=false;
DeskDecor::Options roomDecor{},requestedDecor{};
bool customRoom=false,requestedCustom=false;
RoomEditor::Layout cachedLayout{},requestedLayout{};
constexpr int weatherX0=0, weatherX1=341, weatherY1=109;
constexpr int weatherWidth=weatherX1-weatherX0;
uint8_t weatherMask[(weatherWidth*weatherY1+7)/8]{};
bool weatherMasked(int x,int y){
    if(x<weatherX0||x>=weatherX1||y<0||y>=weatherY1)return false;
    int i=y*weatherWidth+x-weatherX0;
    return weatherMask[i>>3]&(1u<<(i&7));
}
// Internal sky IDs are independent from persisted public scene IDs.
enum Sky { Night,Day,RainDay,Sunset,SnowDay,RainNight,SnowNight,FogDay,FogNight,StormDay,StormNight,Sunrise,CloudyDay,CloudyNight };
bool nightSky(int a){return a==Night||a==RainNight||a==SnowNight||a==FogNight||a==StormNight||a==CloudyNight;}
bool rainSky(int a){return a==RainDay||a==RainNight||a==StormDay||a==StormNight;}
bool snowSky(int a){return a==SnowDay||a==SnowNight;}
bool stormSky(int a){return a==StormDay||a==StormNight;}
bool fogSky(int a){return a==FogDay||a==FogNight;}
bool cloudSky(int a){return a==CloudyDay||a==CloudyNight;}
bool movingSky(int a){return rainSky(a)||snowSky(a)||fogSky(a)||cloudSky(a)||a==Sunrise||a==Sunset;}
bool clearSky(int a){return a==Night||a==Day||a==Sunset||a==Sunrise;}
int atmosphereFor(int mode,int hour){
    const bool daytime=hour>=6&&hour<18;
    switch(mode){
        case 0:return Night;case 1:return Day;case 2:return daytime?RainDay:RainNight;
        case 3:return Sunset;
        case 6:return daytime?SnowDay:SnowNight;
        case 7:return RainDay;case 8:return RainNight;case 9:return SnowDay;case 10:return SnowNight;
        case 11:return daytime?FogDay:FogNight;case 12:return daytime?StormDay:StormNight;
        case 13:return Sunrise;case 14:return daytime?CloudyDay:CloudyNight;
        case 15:return FogDay;case 16:return FogNight;case 17:return StormDay;case 18:return StormNight;
        case 19:return CloudyDay;case 20:return CloudyNight;
        default:return hour>=5&&hour<7?Sunrise:hour>=7&&hour<17?Day:hour>=17&&hour<20?Sunset:Night;
    }
}
bool clockVisible=false;
int clockHour=0,clockMinute=0;
#ifdef ARDUINO
// Allocate the 16 KiB atlas from PSRAM only when a custom skin is used.
uint8_t* skin=nullptr;
#else
uint8_t skin[64 * 64 * 4]{};
#endif
int textureHeight = 0;
bool skinny = false;
int rnd(int n) {
    seed = seed * 1664525u + 1013904223u;
    return (seed >> 8) % n;
}
Pixel rgb(C c) {
    return ((c >> 8) & 0xf800) | ((c >> 5) & 0x7e0) | ((c >> 3) & 31);
}
C mix(C a, C b, int t) {
    t = std::clamp(t, 0, 256);
    auto part = [&](C mask) { return (((a & mask) * (256 - t) + (b & mask) * t) >> 8) & mask; };
    return part(0xff00ff) | part(0xff00);
}
void dot(int x, int y, C c) {
    if (unsigned(x) < W && unsigned(y) < H)
        work[y * W + x] = rgb(c);
}
void box(int x, int y, int w, int h, C c) {
    int a = std::max(0, x), b = std::min(W, x + w);
    if (a >= b)
        return;
    for (int j = std::max(y, 0); j < std::min(y + h, H); j++)
        std::fill(work + j * W + a, work + j * W + b, rgb(c));
}
void pill(int x, int y, int w, int h, int r, C c) {
    box(x, y + r, w, h - 2 * r, c);
    for (int i = 0; i < r; i++) {
        int d = r - int(sqrtf((float)r * r - (r - i - 0.5f) * (r - i - 0.5f)) + .3f);
        box(x + d, y + i, w - 2 * d, 1, c);
        box(x + d, y + h - 1 - i, w - 2 * d, 1, c);
    }
}
void line(int x, int y, int u, int v, int t, C c) {
    int n = std::max(abs(x - u), abs(y - v));
    for (int i = 0; i <= n; i++)
        box(x + (u - x) * i / std::max(n, 1), y + (v - y) * i / std::max(n, 1), t, t, c);
}
void glow(int x, int y, int radius, C color, int alpha) {
    for (int j = std::max(0, y - radius); j < std::min(y + radius, H); j++)
        for (int i = std::max(0, x - radius); i < std::min(x + radius, W); i++) {
            int r2 = (x - i) * (x - i) + (y - j) * (y - j);
            if (r2 >= radius * radius)
                continue;
            int a = (radius * radius - r2) * alpha / (radius * radius);
            Pixel p = work[j * W + i];
            dot(i, j, mix(((p & 63488) << 8) | ((p & 2016) << 5) | ((p & 31) << 3), color, a * a / 256));
        }
}
void shine(int x, int y, int s, C c) {
    box(x - s + 1, y, 2 * s - 1, 1, c);
    box(x, y - s, 1, s * 2 + 1, c);
    if (s >= 3)
        box(x - 1, y - 1, 3, 3, c);
    dot(x, y, white);
}
void leaf(int x, int y, int d, int len, C a, C b) {
    int h = std::max(3, len * 2 / 3);
    for (int i = 0; i < len; i++) {
        int w = 1 + h * std::min(i, len - i) * 2 / len;
        box(x + d * i, y - i / 2 - w / 2, 1, w, a);
        box(x + d * i, y - i / 2 - w / 2, 1, w / 2, b);
    }
}
void plant(int x, int y, int size) {
    for (int i = 0; i < 10; i++) {
        int dx = rnd(size * 2) - size, dy = size + rnd(size);
        line(x, y, x + dx, y - dy, 1, 0x395271);
        leaf(x + dx, y - dy, dx > 0 ? 1 : -1, 6 + rnd(size), i % 2 ? 0x235174 : 0x304377,
             i % 3 ? 0x4292a1 : 0x66c7b1);
    }
    pill(x - size, y - 2, size * 2, 2 + size, 3, ink);
    pill(x - size + 2, y - 2, size * 2 - 4, size, 2, 0x7557a2);
    box(x - size + 3, y + 1, size - 4, size - 3, 0x463578);
    box(x - size, y - 2, size * 2, 3, 0xad8ee6);
    box(x + size - 4, y - 1, 2, size - 3, 0xdc9dcc);
}
void vine(int x, int n) {
    for (int j = 0; j < n; j++) {
        x += rnd(3) - 1;
        box(x, j, 1, 2, 0x2a3859);
        if (j % 4 == 0) {
            int d = (j / 4) % 2 ? 1 : -1;
            line(x, j, x + d * 3, j + 3, 3, 0x275571);
            line(x + 1, j, x + d * 3 + 1, j + 2, 1, 0x4b968e);
        }
    }
}
void book(int x, int y, int w, int h, C c) {
    box(x, y, w, h, ink);
    box(x + 1, y + 1, w - 2, h - 2, c);
    box(x + 2, y + 1, w - 4, 1, mix(c, white, 85));
    box(x + 2, y + 3, w - 3, h - 5, 0xcdb4d3);
    box(x + 2, y + 3, w / 2, h - 5, 0x82648d);
}
void customRoomArt(const RoomEditor::Layout& scene) {
    constexpr C wall[]={0x38314d,0xc4c9ce,0x415d54,0xc58b81,0x456b88,0x39424c};
    constexpr C floor[]={0x95664a,0x535969,0xd0af81,0x573b3b,0x986778,0x4b7a79};
    constexpr C paint[]={0xb38aff,0x65b6df,0x85b78c,0xe2b465,0xe7889f,0xe8dfc9,0x757f96,0x8b6252};
    C wc=wall[scene.wall], fc=floor[scene.floor], trim=mix(wc,0x242333,125);
    for(int y=0;y<108;y++)box(0,y,W,1,mix(wc,0x19182a,y/2));
    for(int x=4;x<W;x+=48)box(x,0,1,105,mix(wc,trim,75));
    box(0,103,W,5,trim);box(0,103,W,1,mix(wc,0xffffff,70));
    for(int y=108;y<H;y++)box(0,y,W,1,mix(fc,0x211928,(y-108)*2));
    for(int y=112;y<H;y+=7)box(0,y,W,1,mix(fc,0x221f2a,85));
    for(int x=-130;x<500;x+=51)line(200+(x-200)/2,108,x,139,1,mix(fc,0x28232b,90));
    // Each object is hand-drawn in a fixed logical box, then scaled by its own size.
    // List order is the layer order and the avatar always remains visible in front.
    for(int k=0;k<scene.count;k++){
        const auto& o=scene.items[k]; C c=paint[o.color],dark=mix(c,0x161923,170),light=mix(c,0xfff8ee,100);
        int scale=150+o.size*50;
        auto X=[&](int v){return o.x+v*scale/200;};
        auto Y=[&](int v){return o.y+v*scale/200;};
        auto b=[&](int x,int y,int w,int h,C k){box(X(x),Y(y),std::max(1,X(x+w)-X(x)),std::max(1,Y(y+h)-Y(y)),k);};
        auto l=[&](int x,int y,int x2,int y2,int t,C k){line(X(x),Y(y),X(x2),Y(y2),t,k);};
        switch(o.type){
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
            for(int y=-35;y<-5;y+=12){b(-20,y+10,40,2,light);for(int n=0;n<5;n++)b(-18+n*7,y+1+(n%3),5,9-(n%3),paint[(o.color+n+1)%8]);}break;
        case 4:
            b(-9,-14,18,12,c);b(-10,-15,20,3,light);b(-7,-2,14,2,dark);l(0,-13,0,-32,2,0x6eaa7f);
            for(int j=0;j<4;j++){l(0,-16-j*4,(j%2?1:-1)*(7+j),-23-j*4,5,j%2?0x7ba98a:0x457961);}break;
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
}

void room(int atmosphere, int style, bool lamp) {
    seed = 713;
    // Full-width window: atmosphere crosses all panes, including behind the clock.
    // Furniture has independent lighting, not a dark veil over the left pane.
    constexpr C upper[]={0x100c2b,0x559bd5,0x57718a,0x9d4b59,0x7795b4,0x142839,0x1b344b,0x8fa0ad,0x263d50,0x48546e,0x101b33,0x6478a6,0x7f9bb5,0x24364f};
    constexpr C middle[]={0x5922ad,0xa3d6f5,0x819bb2,0xe6836e,0xaeccdf,0x314e66,0x446581,0xb9c5c9,0x536778,0x6b738b,0x2b405d,0xf0a49b,0xb2c6d4,0x506682};
    constexpr C lower[]={0xff7cb1,0xeef6ea,0xb1c3cc,0xffce8c,0xe7f0f5,0x586e7c,0x67869f,0xd9e0df,0x708593,0x929aa9,0x495773,0xffd6a0,0xe3e8e5,0x8291a4};
    for(int y=0;y<119;y++){
        C sky=y<68?mix(upper[atmosphere],middle[atmosphere],y*256/68):mix(middle[atmosphere],lower[atmosphere],(y-68)*5);
        box(0,y,W,1,sky);
    }
    if(clearSky(atmosphere))
        glow(271,35,49,atmosphere==Day?0xfff3c7:atmosphere==Night?0xb465ff:0xffcd86,161);
    for(int i=0;i<180;i++){
        int x=rnd(342),y=rnd(87);
        if(atmosphere!=Night)continue;
        dot(x,y,i%4?0x9167d4:0xf4d4ff);
    }
    for(int i=0;atmosphere==Night&&i<14;i++)shine(13+rnd(315),4+rnd(58),1+rnd(2),0xe5befd);
    int sunY=atmosphere==Sunrise?51:33;
    for(int j=-14;j<=14;j++){
        int w=int(sqrtf(208-j*j));
        for(int i=-w;i<=w;i++)
            if(atmosphere==Day||atmosphere==Sunset||atmosphere==Sunrise||(atmosphere==Night&&(i-7)*(i-7)+(j+5)*(j+5)>172))
                dot(273+i,sunY+j,j>10?0xffc2df:0xffeddb);
    }
    for(int i=0;i<23;i++){
        int x=rnd(315),y=54+rnd(32);
        C c=mix(middle[atmosphere],lower[atmosphere],y>68?90:35);
        box(x,y,6+rnd(32),1,c);box(x+5,y-1,4+rnd(15),1,c);
    }
    if(style==1) {
        // Pine valley: three parallax ridges, snow-capped peaks, and a bank of firs.
        C ridge[3];
        if(nightSky(atmosphere)){ridge[0]=0x383b5b;ridge[1]=0x26354a;ridge[2]=0x19363b;}
        else if(atmosphere==Sunset||atmosphere==Sunrise){ridge[0]=0xc18582;ridge[1]=0x846762;ridge[2]=0x344b46;}
        else {ridge[0]=0x8aa8b5;ridge[1]=0x587d83;ridge[2]=0x2c5656;}
        for(int z=0;z<3;z++)for(int x=0;x<342;x++){
            int top=69+z*12+int(9*sinf(x*.025f+z*2.5f)+5*cosf(x*.061f+z));
            box(x,top,1,117-top,ridge[z]);
            if(snowSky(atmosphere)&&z<2)box(x,top,1,3,nightSky(atmosphere)?0x9ab3c8:0xd8e5eb);
        }
        for(int x=6;x<338;x+=7+rnd(9)){
            int y=112-rnd(10), h=8+rnd(21);
            C c=mix(ridge[2],0x182d35,rnd(120));
            for(int j=0;j<h;j++){
                int w=1+(j%std::max(3,h/3))*5/std::max(3,h/3)+j/5;
                box(x-w,y-h+j,w*2+1,1,c);
                if(snowSky(atmosphere)&&j%7==0)box(x-w+1,y-h+j,w,1,nightSky(atmosphere)?0x8aa4bc:0xbdcfdb);
            }
            box(x,y-2,2,7,0x493c3d);
        }
    }else if(style==3){
        // Coastal study: layered sea, distant island silhouette, lighthouse,
        // and warm sand. Everything shares the selected atmosphere.
        C seaTop=mix(middle[atmosphere],0x427b8b,nightSky(atmosphere)?104:155);
        C seaBottom=mix(seaTop,nightSky(atmosphere)?0x14324a:0x75b5b2,155);
        for(int y=76;y<119;y++)box(0,y,341,1,mix(seaTop,seaBottom,(y-76)*6));
        for(int x=0;x<120;x++){
            int y=76-int(8*sinf(x*.025f)+3*cosf(x*.13f));
            box(x,y,1,76-y,mix(seaTop,0x3d585d,120));
        }
        for(int i=0;i<65;i++){int x=rnd(339),y=79+rnd(33);box(x,y,3+rnd(21),1,mix(seaTop,0xe1f3ee,nightSky(atmosphere)?62:110));}
        // A distant lighthouse on the far shore.
        box(61,52,7,30,0xa9a9ae);box(59,51,11,4,0x986d64);
        box(62,56,5,5,0x606d84);box(62,68,5,3,0xae776a);
        if(nightSky(atmosphere)){box(62,53,5,3,0xffdf8b);glow(64,54,16,0xffde8a,120);}
        box(241,90,14,2,0x3f575d);line(246,89,246,80,1,0xdedce1);line(246,81,252,88,2,0xe4d9d0);
    }else if(style==4){
        // Mountain observatory: high alpine horizon and a real dome silhouetted
        // beneath the selected sky, not a weather-inconsistent outer-space overlay.
        C far=mix(middle[atmosphere],0x586580,150),near=mix(far,0x22344b,170);
        for(int x=0;x<341;x++){
            int y=81-int(11*sinf(x*.037f)+4*cosf(x*.12f));
            box(x,y,1,119-y,far);if(snowSky(atmosphere))box(x,y,1,3,0xd0e2e9);
            int yy=98+int(4*cosf(x*.04f)+6*sinf(x*.015f));
            box(x,yy,1,119-yy,near);
        }
        pill(46,70,40,27,13,mix(far,0xdee3e8,145));
        box(46,89,40,17,mix(far,0x8c98a7,90));box(64,72,5,18,near);
        line(67,76,79,57,4,mix(near,0xbec5d3,90));box(77,56,8,3,0x202d42);
        box(57,95,19,4,near);box(51,100,4,4,0xdeba86);
        for(int i=0;i<11;i++)box(rnd(340),108+rnd(8),2,1,mix(near,0xbab7d3,105));
    }else for(int z=0;z<3;z++){
        int x = 0;
        while (x < 342) {
            int w = 6 + rnd(11), y = 71 + z * 11 + rnd(18);

            if (rnd(7) == 0)
                y -= 10;
            C c=mix(middle[atmosphere],nightSky(atmosphere)?0x151d35:0x354f67,72+z*56);
            if(atmosphere==Night)c=z==0?0x502699:z==1?0x281a62:0x181339;
            box(x, y, w, 119 - y, c);
            box(x,y,w,snowSky(atmosphere)?2:1,snowSky(atmosphere)?(nightSky(atmosphere)?0x8ea7bf:0xd7e6ed):mix(c,lilac,65));
            if (rnd(3) == 0) {
                box(x + 3, y - 3, 4, 3, c);
                box(x + 4, y - 10, 1, 9, c);
                dot(x + 4, y - 10, pink);
            }
            for (int j = y + 3; j < 112; j += 4)
                for (int i = x + 2; i < x + w - 1; i += 4)
                    if (!rnd(3))
                        box(i,j,2,1,!nightSky(atmosphere)?mix(c,0xeaf7ff,78):rnd(4)?0xacb7e3:0xffcf89);
            x += w + 1;
        }
    }
    if(style==2){
        // Arcade skyline: a luminous elevated transit line, not simply a tinted loft.
        box(0,98,340,2,0x252943);box(0,100,340,1,0x508b9e);
        for(int x=4;x<335;x+=41){box(x,98,2,14,0x252943);box(x,94,12,3,0x476b91);box(x+2,95,8,1,0x6bc7d1);}
    }
    if(fogSky(atmosphere)){
        C mist=nightSky(atmosphere)?0x8199ad:0xd9e2e2;
        for(int y=48;y<109;y++){
            int a=std::clamp((y-48)*2,0,89);
            for(int x=0;x<341;x++){
                Pixel p=work[y*W+x];dot(x,y,mix(((p&63488)<<8)|((p&2016)<<5)|((p&31)<<3),mist,a));
            }
        }
    }
    // Capture the window before furniture. Precipitation is masked against the
    // finished static scene so drops never pass through the cup, plants or laptop.
    memcpy(base,work,W*H*sizeof(Pixel));
    // Mullions, sill and bookcase
    for (int x : {129, 307, 334}) {
        box(x, 0, 6, 114, 0x130e2a);
        box(x + 6, 0, 1, 114, 0x7143a3);
        box(x, 0, 1, 114, 0x332258);
    }
    box(0, 109, 400, 8, 0x201439);
    box(0, 109, 400, 1, 0xbb70ed);
    box(341, 0, 59, 113, 0x19122f);
    for (int i = 344; i < 400; i += 7)
        box(i, 0, 1, 114, 0x26194b);
    for (int i = 0; i < 3; i++) {
        int x = 330 + i * 14, h = 23 + i % 2 * 5;
        box(x, 49 - h, 12, h, ink);
        box(x + 1, 50 - h, 9, h - 2, i == 1 ? 0x8253b8 : 0x483574);
        box(x + 1, 53 - h, 9, 1, lilac);
        box(x + 1, 45, 9, 1, 0xa485cc);
    }
    plant(383, 36, 13);
    box(320, 49, 80, 6, 0x463168);
    box(320, 49, 80, 2, 0x9965c6);
    box(325, 55, 75, 3, ink);
    vine(395, 36);
    vine(374, 21);
    vine(321, 24);
    vine(330, 11);
    vine(11, 18);
    vine(2, 45);
    // Desktop material changes the actual surface, not the window or Buddy.
    struct Material{C top,bottom,edge,grainA,grainB,trim;};
    constexpr Material materials[]={
        {0x634187,0x221837,0xba73ce,0x47265b,0x744286,0x9864bc},
        {0x9e7350,0x463022,0xd3a878,0x79553a,0xb48760,0xad7951},
        {0x58606a,0x282c34,0x9099a2,0x454c55,0x676f78,0x7c858f},
        {0xb7788f,0x684250,0xe1b2bf,0x9d667c,0xc78ba1,0xc98b9f}
    };
    const auto material=materials[requestedDecor[DeskDecor::Surface]];
    for (int y = 115; y < H; y++)
        box(0, y, W, 1, mix(material.top,material.bottom,(y - 115) * 10));
    box(0, 114, W, 2, material.edge);
    for (int i = 0; i < 100; i++)
        box(rnd(400), 117 + rnd(22), 3 + rnd(41), 1, rnd(2) ? material.grainA : material.grainB);
    box(0, 137, W, 1, material.trim);
    box(0, 138, W, 2, 0x271538);
    // Task lamp and cast light
    if(lamp)glow(80,105,47,0xff8763,145);
    for (int i = 0; i < 37; i++) {
        for (int j = -7 - i / 2; j <= 7 + i / 2; j++) {
            int x = 83 + j, y = 80 + i;
            int p = work[y * W + x];
            dot(x, y,
                mix(((p & 63488) << 8) | ((p & 2016) << 5) | ((p & 31) << 3), 0xffad64, lamp?92-i*2:0));
        }
    }
    line(45, 117, 31, 92, 5, ink);
    line(31, 92, 74, 72, 5, ink);
    line(45, 116, 31, 91, 2, 0x9063af);
    line(31, 91, 74, 71, 2, 0xd58bb4);
    pill(29, 89, 9, 9, 4, ink);
    pill(31, 90, 5, 5, 2, 0x9465ab);
    pill(34, 116, 25, 5, 2, ink);
    box(38, 116, 17, 1, 0xcd88a9);
    pill(74, 69, 18, 12, 5, 0x512956);
    pill(75, 68, 15, 9, 4, 0xa95076);
    for (int i = 0; i < 8; i++)
        box(75 - i, 73 + i, 16 + 2 * i, 1, i > 5 ? 0xf09169 : 0xd76a69);
    box(68, 80, 30, 2, lamp?0xffd08a:0x987873);
    pill(77, 81, 12, 4, 2, lamp?0xfff6bf:0x7f6b73);
    if(lamp)glow(83,82,17,0xffce61,178);
    book(58, 117, 44, 9, 0xb4577b);
    book(63, 110, 44, 8, 0x543674);
    book(59, 103, 41, 8, 0xd98765);
    plant(11, 111, 16);
    // Left accessory slot. Keep the default artwork byte-identical.
    if(requestedDecor[DeskDecor::DeskObject]==0){
    // Cup with small heart
    pill(124, 109, 13, 14, 5, ink);
    pill(125, 111, 10, 10, 4, 0xce95dc);
    pill(126, 113, 6, 6, 2, 0x573871);
    pill(106, 106, 23, 21, 4, ink);
    pill(108, 108, 19, 17, 3, 0xddb7f1);
    box(108, 109, 3, 13, 0xffefda);
    box(123, 109, 4, 14, 0x9572c3);
    box(108, 107, 19, 2, white);
    box(114, 114, 3, 4, 0xa13e88);
    box(118, 114, 3, 4, 0xa13e88);
    box(115, 115, 5, 4, 0xa13e88);
    box(117, 119, 1, 1, 0xa13e88);
    }else if(requestedDecor[DeskDecor::DeskObject]==1){
        // Small terracotta cactus, ribbed stem and hand-painted ceramic pot.
        pill(111,97,13,21,5,0x234f46);pill(113,98,9,18,4,0x62aa78);
        pill(107,104,7,10,3,0x4a9468);pill(121,101,8,12,3,0x58a475);
        line(115,101,115,115,1,0xb7db9e);line(119,101,119,114,1,0x377d58);
        pill(106,114,27,14,3,ink);pill(108,116,23,10,2,0xbd795e);
        box(108,116,23,3,0xe5ae85);box(109,123,21,1,0x995643);
        box(115,120,10,2,0xf4cda5);
    }else if(requestedDecor[DeskDecor::DeskObject]==2){
        // Mini desktop speaker, grille and a tiny power LED.
        pill(105,101,28,27,5,ink);pill(107,103,24,23,4,0x49545e);
        pill(110,106,18,15,7,0x262c39);pill(113,109,12,9,4,0x657782);
        pill(117,112,4,3,1,0x9aa7aa);box(109,124,17,1,0x27313b);
        dot(128,104,0x9ce3b7);
    }
    // Right workstation slot: original laptop, terminal, sketchbook or clear.
    if(requestedDecor[DeskDecor::Workstation]==0){
    // Laptop, slanted lid and prism
    pill(258, 122, 85, 6, 3, ink);
    box(263, 123, 76, 2, 0xe6bcff);
    for (int i = 0; i < 41; i++) {
        int x = 282 - i / 4;
        box(x, 83 + i, 69, 1, ink);
        if (i >= 2 && i < 39)
            box(x + 2, 83 + i, 65, 1, mix(0x7651a5, 0x352658, i * 5));
        if (i >= 2 && i < 39)
            box(x + 3, 83 + i, 1, 1, 0xc790f1);
    }
    box(284, 84, 65, 1, 0xf0beff);
    shine(312, 103, 6, 0xf1cfff);
    shine(319, 97, 2, white);
    }else if(requestedDecor[DeskDecor::Workstation]==1){
        // Compact CRT terminal with restrained teal text and warm case.
        pill(278,84,65,39,7,ink);pill(280,85,61,34,5,0xbfa58c);
        pill(284,88,48,26,5,0x533f40);pill(287,90,42,22,4,0x15322f);
        for(int y=94;y<=108;y+=4){box(291,y,3,1,0x86cbac);box(296,y,8+(y%5)*3,1,0x588d76);}
        box(333,94,4,9,0x937958);dot(335,108,0xb9e8ac);
        pill(299,120,24,5,2,ink);pill(274,124,68,4,2,0xbca891);
        for(int x=279;x<339;x+=6)box(x,125,3,1,0x665c59);
    }else if(requestedDecor[DeskDecor::Workstation]==2){
        // Open sketchbook on the worktop, stitched spine and a pencil.
        pill(269,113,73,17,3,ink);pill(271,114,69,15,2,0xb68865);
        box(274,113,31,12,0xe9d9b9);box(307,113,31,12,0xeadbbf);
        box(305,113,2,13,0x8c715e);for(int y=117;y<125;y+=3){box(278,y,22,1,0xc0aa8f);box(312,y,21,1,0xbfa78b);}
        line(315,120,342,111,2,0xbb8756);line(341,111,345,110,1,0xe9cda0);
    }
    plant(378, 108, 16);
    book(355,124,45,9,0x513288);
    if(style==1){
        // Warm timber shelves, desk grain, and wall-mounted leafy print.
        for(int y=115;y<H;y++)box(0,y,4,1,0x57443b);
        if(!requestedDecor[DeskDecor::Surface])box(0,137,W,1,0x98765d);
        box(320,49,80,2,0x97715b);box(325,55,75,3,0x3d3034);
        box(350,62,35,36,0x342c32);box(352,64,31,32,0x967a63);box(354,66,27,28,0xe8d9b7);
        line(366,89,367,73,1,0x476753);
        line(367,78,361,74,3,0x729872);line(367,84,375,78,3,0x608465);
        // Timber cover plates give the wooden room its own visual identity.
        for(int x=343;x<400;x+=14)box(x,3,1,40,0x59463e);

    }else if(style==2){
        // Neon strip edges, modular sound bar, and a tiny arcade cabinet.

        if(!requestedDecor[DeskDecor::Surface])box(0,137,400,1,0x52b0c4);
        box(320,49,80,2,0x746acd);box(325,55,75,2,0x22445f);
        pill(348,63,29,35,4,0x120f2b);box(351,65,23,22,0x7065b5);
        box(353,68,19,15,0x17172c);box(356,70,13,10,0x437f90);
        dot(359,74,0xff8ada);dot(366,75,0xa9f8e3);box(354,88,17,2,0x9285dc);
        dot(357,90,0xf4b1f1);dot(365,90,0x89e5f0);
    }
    if(style==3){
        // Sea-glass shelves, a framed shell, and pale trim.
        box(320,49,80,2,0x91c0bc);box(325,55,75,3,0x366a72);
        box(349,62,34,34,0x395b70);box(351,64,30,30,0xa5c3b5);box(353,66,26,26,0xeddfc1);
        pill(359,75,14,11,5,0xba8e7e);line(361,84,366,76,1,0xf1c4a5);line(365,85,369,76,1,0xf1c4a5);
        if(!requestedDecor[DeskDecor::Surface])box(0,137,W,1,0x88c5c3);
    }else if(style==4){
        // Observatory shelf with star chart and a miniature telescope.
        box(320,49,80,2,0x718bc2);box(325,55,75,3,0x292e53);
        box(349,61,35,35,0x222b4d);box(351,63,31,31,0x516b92);box(353,65,27,27,0x232d49);
        line(358,84,366,72,1,0xbac7e3);line(366,72,374,80,1,0xbac7e3);
        shine(358,84,2,0xffe4a7);shine(366,72,2,0xe1eaff);shine(374,80,2,0xe1eaff);
        if(!requestedDecor[DeskDecor::Surface])box(0,137,W,1,0x6e81cc);
    }
    // Calculate the foreground mask before recoloring furnishings. Weather and
    // room-material tints never obscure objects or the illuminated window.
    memset(weatherMask,0,sizeof(weatherMask));
    for(int y=0;y<weatherY1;y++)for(int x=weatherX0;x<weatherX1;x++){
        if((x>=129&&x<=135)||(x>=307&&x<=313)||(x>=320&&y>=49&&y<=57)||(x>=334))continue;
        int i=y*W+x,bit=y*weatherWidth+x-weatherX0;
        if(base[i]==work[i])weatherMask[bit>>3]|=1u<<(bit&7);
    }
    if(atmosphere==Day||atmosphere==Sunset||atmosphere==Sunrise||!nightSky(atmosphere)){
        C ambient=atmosphere==Day?0xf8e6cf:(atmosphere==Sunset||atmosphere==Sunrise)?0xffb084:0xb6c8d8;
        int amount=atmosphere==Day?55:(atmosphere==Sunset||atmosphere==Sunrise)?35:24;
        for(int y=0;y<H;y++)for(int x=0;x<W;x++){
            if(weatherMasked(x,y))continue;
            Pixel p=work[y*W+x];C c=((p&63488)<<8)|((p&2016)<<5)|((p&31)<<3);
            dot(x,y,mix(c,ambient,amount));
        }
    }
    if(style!=0){
        // A genuine furniture/material change rather than a global hue filter:
        // preserve landscape and botanicals, tint only the purple furnishings.
        for(int y=0;y<H;y++)for(int x=0;x<W;x++){
            bool interior=!weatherMasked(x,y);
            if(!interior)continue;
            if(requestedDecor[DeskDecor::Surface]&&y>=114)continue;
            int i=y*W+x;

            Pixel p=work[i];int r=((p>>11)&31)*255/31,g=((p>>5)&63)*255/63,b=(p&31)*255/31;
            if(b<r+10||b<g+14||r<g+5)continue;
            int l=(r+g+b)/3;
            C recolor=style==1?C((std::min(255,l+37)<<16)|(std::min(255,l+13)<<8)|std::max(0,l-10)):
                style==3?C((std::max(0,l-10)<<16)|(std::min(255,l+24)<<8)|std::min(255,l+18)):
                style==4?C((std::max(0,l-8)<<16)|(std::min(255,l+11)<<8)|std::min(255,l+35)):
                C((std::max(0,l-15)<<16)|(std::min(255,l+12)<<8)|std::min(255,l+27));
            work[i]=rgb(mix(C(r<<16|g<<8|b),recolor,style==1||style==3?158:124));
        }
    }
}
// Native pixel-art, angled silhouettes and deliberately contrasting material planes.
struct Pt {int x,y;};
void poly(std::initializer_list<Pt> pts,C color){
    int ymin=H,ymax=0;for(auto p:pts){ymin=std::min(ymin,p.y);ymax=std::max(ymax,p.y);}
    for(int y=std::max(0,ymin);y<=std::min(H-1,ymax);y++){
        int cross[16],n=0;auto a=pts.begin(),b=pts.begin();++b;
        for(;a!=pts.end();++a,++b){
            if(b==pts.end())b=pts.begin();
            if((a->y<=y&&b->y>y)||(b->y<=y&&a->y>y))
                cross[n++]=a->x+(y-a->y)*(b->x-a->x)/(b->y-a->y);
            if(n>=16)break;
        }
        std::sort(cross,cross+n);
        for(int i=0;i+1<n;i+=2)box(cross[i],y,cross[i+1]-cross[i]+1,1,color);
    }
}
void moodMarks(int ms,Mood mood,int y){
    C c=mood==Mood::Error?0xff657e:0x74eddd;
    if(mood==Mood::Processing)for(int i=0;i<3;i++)box(245+i*5,y-(ms/170%3==i?3:0),3,3,0xd7b9ff);
    if(mood==Mood::Speaking||mood==Mood::Listening)
        for(int i=0;i<3;i++){int h=4+int(4*(1+sinf(ms*.013f+i)));box(247+i*5,y+20-h/2,2,h,c);}
    if(mood==Mood::Disconnected||mood==Mood::Error)pill(246,111,6,6,3,mood==Mood::Error?0xff779d:0xaaa0b8);
}
void robot(int ms, Mood mood) {
    bool off = mood == Mood::Disconnected, err = mood == Mood::Error, listen = mood == Mood::Listening;
    bool talk = mood == Mood::Speaking, think = mood == Mood::Processing;
    C light = off ? 0xa49cb9 : err ? 0xff6585 : listen ? 0x4bf7db : 0xad83ff;
    int beat = breath(ms,mood,2.7f), y = 43 + (off ? 6 : beat);
    // Seat, torso, arm joints, keyboard
    pill(156, 83, 88, 37, 14, ink);
    pill(158, 85, 84, 32, 13, 0x523881);
    pill(162, 89, 76, 28, 10, 0x251842);
    pill(168, 96, 64, 30, 10, ink);
    pill(171, 99, 58, 24, 10, 0xd2bef4);
    pill(179, 99, 42, 23, 6, 0x8765c9);
    box(186, 104, 28, 14, 0x4a308b);
    pill(193, 108, 14, 5, 2, ink);
    box(195, 109, 10, 2, light);
    // Antenna
    box(198, y - 13, 5, 15, ink);
    box(199, y - 13, 2, 15, 0xe1acff);
    glow(200, y - 14, 15, light, 185);
    for (int j = -7; j <= 7; j++) {
        int w = 7 - abs(j);
        box(200 - w, y - 14 + j, w * 2 + 1, 1, ink);
        if (w > 1)
            box(202 - w, y - 14 + j, w * 2 - 3, 1, light);
    }
    shine(200, y - 14, 2, white);
    // Porcelain shell with shaded bevel
    pill(154, y, 92, 62, 18, ink);
    pill(156, y + 2, 88, 57, 16, 0x8767ce);
    pill(157, y + 2, 86, 53, 16, 0xc4a2fc);
    pill(159, y + 2, 82, 49, 15, 0xf6eaff);
    pill(165, y + 3, 65, 11, 5, white);
    box(180, y + 6, 18, 2, 0xd7cbff);
    for (int k : {0, 1}) {
        int x = k ? 239 : 147;
        pill(x, y + 19, 14, 30, 6, ink);
        pill(x + 2, y + 21, 10, 25, 4, 0x7444bb);
        pill(x + 3, y + 22, 8, 19, 3, 0xc69aff);
        box(x + 5, y + 25, 4, 12, light);
        box(x + 6, y + 26, 2, 8, white);
        if (listen || talk) {
            int h = 4 + int(6 + 6 * sinf(ms * .012f + k));
            for (int i = 0; i < 3; i++)
                pill((k ? 256 : 141) + (k ? i : -i) * 5, y + 31 - h / 2 + i, 3, h + 1 - 2 * i, 1, light);
        }
    }
    pill(162, y + 10, 76, 44, 13, 0x9881d1);
    pill(162, y + 11, 76, 42, 13, ink);
    pill(165, y + 13, 70, 37, 11, 0x231843);
    pill(165, y + 16, 70, 34, 10, 0x100c28);
    line(168, y + 21, 173, y + 16, 2, 0x443469);
    line(172, y + 21, 176, y + 17, 1, 0x362656);
    int look = gaze(ms,mood);
    for (int k : {0, 1}) {
        int x = (k ? 215 : 185) + look, cy = y + 31 - (think ? 3 : 0);
        int h = eyeHeight(ms,mood,14,18);
        glow(x, cy, 14, light, 118);
        if (err) {
            line(x - 4, cy - 4, x + 3, cy + 3, 3, light);
            line(x + 3, cy - 4, x - 4, cy + 3, 3, light);
        } else {
            pill(x - 5, cy - h / 2, 10, h, std::min(5, h / 2), light);
            if (h > 5) {
                pill(x - 3, cy - h / 2, 6, h - 2, 3, 0xe3ccff);
                box(x - 2, cy - h / 2 + 2, 4, 5, white);
            }
        }
        if (!off && !err)
            box(k ? 221 : 173, y + 39, 6, 2, pink);
    }
    int mouth = y + 38;
    if (think) {
        for (int k = -1; k <= 1; k++)
            box(199 + 5 * k, mouth + ((ms / 180) % 3 == k + 1 ? -2 : 0), 3, 3, light);
    } else if (talk) {
        pill(195, mouth - 1, 10, 4 + int(2 + 2 * sinf(ms * .024f)), 2, pink);
    } else if (off || err)
        box(196, mouth + 1, 8, 2, light);
    else {
        box(195, mouth, 2, 3, 0xe8deff);
        box(203, mouth, 2, 3, 0xe8deff);
        box(197, mouth + 2, 6, 2, 0xe8deff);
    }
    pill(151, 119, 98, 12, 4, ink);
    pill(153, 118, 94, 10, 3, 0x9270bd);
    box(155, 126, 90, 2, 0x553680);
    for (int j = 0; j < 2; j++)
        for (int i = 0; i < 12; i++)
            box(158 + i * 7 + j * 2, 119 + j * 4, 5, 3, 0xd9b9fa);
    for (int k : {0, 1}) {
        int x = k ? 215 : 162, hand = 109 - ((think || talk) ? ((ms / 160 + k) % 2) * 3 : 0);
        if(gesturing(mood)&&k)hand-=int(8.f*std::abs(sinf(presence.age*.008f)));
        else if(poseFor(mood)==Pose::Music)hand-=int(2.f*std::abs(sinf(ms*.007f+k)));
        pill(x, hand, 23, 14, 6, ink);
        pill(x + 2, hand + 1, 19, 11, 5, 0xbf97e9);
        pill(x + 3, hand + 1, 17, 8, 4, white);
        box(x + 7, hand + 7, 1, 4, 0x9270d7);
        box(x + 14, hand + 7, 1, 4, 0x9270d7);
    }
    shine(152, 39 + beat, 2 + ((ms / 500) % 2), 0xffbbff);
    shine(252, 50 - beat, 2, white);
}
// Original stylized yellow duck and violet cat, with the same bounded animation region.
// The companions share the robot's rounded, outlined, layered pixel-art silhouette.
void creatureEyes(int ms,Mood mood,int y,C light,bool joined=true) {
    // Inset glossy expression panel borrowed from the BOER robot. The soft
    // species silhouette, ears, cheeks, beaks and muzzle remain unchanged.
    C led=mix(light,0xffeefa,90),rim=mix(light,0x5a466b,105);
    bool off=mood==Mood::Disconnected,err=mood==Mood::Error,think=mood==Mood::Processing;
    int look=gaze(ms,mood);
    if(joined){
        pill(170,y-15,60,30,10,rim);pill(172,y-13,56,27,9,ink);
        pill(174,y-11,52,23,8,0x21192c);line(176,y-7,180,y-10,2,0x50415f);
    }
    for(int i=0;i<2;i++){
        int x=(i?215:185)+look,cy=y-(think?3:0);
        int h=eyeHeight(ms,mood,14,17);
        if(!joined){
            pill(x-9,cy-11,18,23,8,rim);pill(x-7,cy-9,14,19,6,ink);
            line(x-5,cy-6,x-2,cy-9,1,0x514463);
        }
        if(err){line(x-4,cy-4,x+4,cy+4,2,0xff6585);line(x+4,cy-4,x-4,cy+4,2,0xff6585);}
        else{
            if(joined)glow(x,cy,9,led,75);
            pill(x-5,cy-h/2,10,h,std::min(5,h/2),led);
            if(h>5){pill(x-3,cy-h/2+1,6,h-3,3,mix(led,white,82));
                box(x-2,cy-h/2+2,3,4,white);dot(x+3,cy+3,white);}
        }
    }
}
void deskKeyboard(int ms,Mood mood,C keyColor){
    pill(161,115,78,13,4,ink);
    pill(163,115,74,10,3,0x8d79ad);box(166,116,68,1,0xd4c4e9);
    for(int r=0;r<2;r++)for(int n=0;n<11;n++){
        int x=166+n*6,y=118+r*3;
        C c=(mood==Mood::Speaking||mood==Mood::Processing)&&(ms/110+r)%11==n?keyColor:0x453657;
        box(x,y,4,2,c);dot(x,y,mix(c,white,64));
    }
    box(184,124,32,1,keyColor);dot(233,124,keyColor);
}
void duck(int ms,Mood mood){
    int beat=breath(ms,mood,2.3f),y=43+(mood==Mood::Disconnected?5:beat);
    C deep=0xc0802b,gold=0xf3bd45,cream=0xffe9a1,sun=0xfff3c7;
    pill(158,119,84,8,4,0x281b36);
    for(int x:{172,206}){pill(x,112,23,13,5,ink);pill(x+2,113,19,9,4,0xf5a34b);box(x+5,114,10,2,0xffd293);}
    pill(159,85,82,39,16,ink);pill(161,86,78,35,15,deep);
    pill(164,87,72,31,14,gold);pill(181,91,40,26,11,cream);
    int wing=mood==Mood::Speaking?(ms/160%2)*4:gesturing(mood)?int(5.f*std::abs(sinf(presence.age*.008f))):0;
    for(int x:{159,220}){pill(x,91-wing,21,26,8,ink);pill(x+2,91-wing,17,23,7,gold);pill(x+4,92-wing,12,12,5,cream);}
    // Soft rounded head and compact swept feather tuft, no blocky perspective.
    pill(180,y-8,21,20,8,ink);pill(182,y-8,17,18,7,deep);pill(183,y-8,13,13,6,cream);
    pill(191,y-11,18,23,7,ink);pill(193,y-10,14,19,6,gold);pill(195,y-10,11,10,4,sun);
    pill(155,y,90,61,19,ink);pill(157,y+2,86,56,17,deep);
    pill(159,y+2,82,51,16,gold);pill(164,y+4,72,43,15,cream);
    pill(170,y+5,55,12,6,sun);box(179,y+8,17,2,white);
    creatureEyes(ms,mood,y+29,0x885c46);
    pill(166,y+38,12,5,2,0xf49e78);pill(222,y+38,12,5,2,0xf49e78);
    pill(180,y+37,40,17,7,ink);pill(182,y+38,36,14,6,0xd9772e);
    pill(183,y+38,34,10,5,0xffb257);box(191,y+39,17,2,0xffda92);
    if(mood==Mood::Speaking)pill(190,y+45,20,3+ms/140%4,2,0x914c2d);
    else line(188,y+47,211,y+47,1,0xb26631);
    moodMarks(ms,mood,y+2);
    shine(151,51+beat,2,cream);shine(249,41-beat,2,sun);deskKeyboard(ms,mood,0xffcc76);
}
void cat(int ms,Mood mood){
    int beat=breath(ms,mood,2.2f),y=44+(mood==Mood::Disconnected?5:beat);
    C shadow=0x655482,fur=0x9f92c8,light=0xd2c8ef,pale=0xf1e9ff;
    pill(156,119,90,8,4,0x281b36);
    int sway=int((gesturing(mood)?7:4)*sinf(ms*.004f));
    // Tail curves behind the body; flicks while listening or speaking.
    line(225,108,244,107,10,ink);line(244,107,250,90+sway,10,ink);
    line(250,90+sway,244,82+sway,10,ink);
    line(226,108,244,108,6,shadow);line(244,108,250,90+sway,6,fur);line(250,90+sway,244,82+sway,6,light);
    pill(166,86,68,38,15,ink);pill(168,87,64,35,14,shadow);
    pill(172,88,56,29,13,fur);pill(186,92,29,26,11,light);
    for(int x:{169,211}){pill(x,110,22,16,6,ink);pill(x+2,111,18,12,5,light);box(x+6,112,10,2,pale);}
    int twitch=mood==Mood::Listening?2+ms/450%2:ms/1100%2;
    poly({{156,y+19},{158,y-17+twitch},{184,y-2},{191,y+15}},ink);
    poly({{159,y+13},{161,y-13+twitch},{182,y+2},{185,y+16}},shadow);
    poly({{163,y+8},{163,y-9+twitch},{176,y+3}},0xd69dbb);
    poly({{209,y+15},{242,y-17-twitch},{244,y+19}},ink);
    poly({{215,y+15},{239,y-12-twitch},{241,y+13}},shadow);
    poly({{224,y+5},{237,y-8-twitch},{237,y+9}},0xd69dbb);
    pill(154,y,92,60,18,ink);pill(156,y+2,88,55,17,shadow);
    pill(158,y+2,84,51,16,fur);pill(162,y+5,76,42,15,light);
    pill(168,y+6,57,9,4,pale);
    creatureEyes(ms,mood,y+28,0x69cbbf);
    pill(169,y+36,12,5,2,0xeaa8c1);pill(219,y+36,12,5,2,0xeaa8c1);
    pill(181,y+37,38,16,8,pale);
    pill(195,y+37,10,5,2,0xb676a0);box(199,y+41,2,3,shadow);
    if(mood==Mood::Speaking)pill(195,y+45,10,3+ms/140%3,2,shadow);
    else{line(200,y+43,195,y+46,1,shadow);line(200,y+43,205,y+46,1,shadow);}
    for(int i=0;i<2;i++){line(177,y+40+i*4,164,y+38+i*6,1,shadow);line(223,y+40+i*4,236,y+38+i*6,1,shadow);}
    moodMarks(ms,mood,y+2);shine(152,45+beat,2,pale);shine(249,42-beat,2,pale);deskKeyboard(ms,mood,0xc6beff);
}
void fox(int ms,Mood mood){
    int beat=breath(ms,mood,2.0f),y=43+(mood==Mood::Disconnected?5:beat);
    C rust=0xb35c34,orange=0xec9852,cream=0xffe1b7,pale=0xfff1d9;
    pill(155,119,91,8,4,0x281b36);
    // Bushy upright tail, seated rounded body, and pointed soft-lined ears.
    pill(225,90,30,33,13,ink);pill(228,91,25,29,11,rust);pill(232,90,21,16,8,cream);
    pill(166,86,68,38,15,ink);pill(169,88,62,34,14,orange);pill(186,93,28,25,10,cream);
    for(int x:{169,211}){pill(x,109,22,16,6,ink);pill(x+2,110,18,12,5,rust);box(x+5,111,10,2,orange);}
    poly({{156,y+19},{158,y-17},{189,y+13}},ink);poly({{159,y+15},{161,y-12},{184,y+13}},rust);
    poly({{162,y+9},{163,y-7},{177,y+8}},cream);
    poly({{211,y+13},{242,y-17},{244,y+19}},ink);poly({{216,y+13},{239,y-12},{241,y+15}},rust);
    poly({{223,y+8},{237,y-7},{238,y+9}},cream);
    pill(154,y,92,60,18,ink);pill(157,y+2,86,55,16,rust);
    pill(159,y+2,82,51,15,orange);pill(166,y+4,68,39,14,0xffb867);
    pill(170,y+5,55,10,4,cream);
    creatureEyes(ms,mood,y+27,0xac6f4c);
    pill(164,y+35,38,17,8,pale);pill(198,y+35,38,17,8,pale);
    pill(195,y+38,11,6,3,ink);
    if(mood==Mood::Speaking)pill(194,y+47,13,3+ms/150%3,2,rust);
    else{line(200,y+44,195,y+47,1,rust);line(200,y+44,205,y+47,1,rust);}
    moodMarks(ms,mood,y+2);deskKeyboard(ms,mood,0xffc28b);
}
void frog(int ms,Mood mood){
    int beat=breath(ms,mood,2.0f),y=45+(mood==Mood::Disconnected?5:beat);
    C dark=0x36876a,green=0x68c890,mint=0xc7f3b8,pale=0xe7f9d3;
    pill(153,119,94,8,4,0x281b36);
    pill(166,88,68,36,15,ink);pill(168,89,64,32,14,dark);pill(172,89,56,30,13,green);
    pill(184,94,32,24,9,mint);
    for(int x:{164,213}){pill(x,109,23,16,6,ink);pill(x+2,110,19,13,5,green);box(x+5,111,12,2,mint);}
    for(int x:{167,207}){pill(x,y-12,27,29,12,ink);pill(x+2,y-10,23,25,10,dark);pill(x+4,y-9,19,21,8,mint);}
    pill(153,y,94,59,18,ink);pill(156,y+2,88,55,16,dark);
    pill(158,y+2,84,51,17,green);pill(164,y+5,72,42,15,mint);
    pill(169,y+6,59,10,5,pale);creatureEyes(ms,mood,y+23,0x4cbda0);
    pill(165,y+34,12,5,2,0xf3afaa);pill(223,y+34,12,5,2,0xf3afaa);
    if(mood==Mood::Speaking)pill(189,y+36,22,5+ms/140%4,4,dark);
    else {line(186,y+36,192,y+42,2,dark);line(192,y+42,208,y+42,2,dark);line(208,y+42,214,y+36,2,dark);}
    moodMarks(ms,mood,y+2);deskKeyboard(ms,mood,0x9febc8);
}
void bear(int ms,Mood mood){
    int beat=breath(ms,mood,2.0f),y=43+(mood==Mood::Disconnected?5:beat);
    C dark=0x865138,honey=0xc78a56,cream=0xf9ca8f,pale=0xffe5bd;
    pill(153,119,94,8,4,0x281b36);
    pill(166,85,68,39,15,ink);pill(168,87,64,35,14,dark);
    pill(172,88,56,30,13,honey);pill(184,92,32,25,10,cream);
    for(int k:{0,1}){
        int x=k?211:169,hand=109-(mood==Mood::Speaking||mood==Mood::Processing?ms/180%2*3:0);
        pill(x,hand,22,16,6,ink);pill(x+2,hand+1,18,12,5,honey);
        pill(x+5,hand+2,12,7,3,cream);
    }
    for(int x:{157,218}){
        pill(x,y-13,25,31,12,ink);pill(x+2,y-11,21,26,10,dark);
        pill(x+4,y-10,17,20,8,honey);pill(x+8,y-6,9,12,4,0xeab49d);
    }
    pill(154,y,92,61,19,ink);pill(156,y+2,88,56,17,dark);
    pill(158,y+2,84,51,16,honey);pill(163,y+4,74,43,15,cream);
    pill(169,y+5,58,10,5,pale);box(184,y+8,17,2,white);
    creatureEyes(ms,mood,y+27,0xa76a42);
    pill(167,y+36,12,5,2,0xe7a48b);pill(221,y+36,12,5,2,0xe7a48b);
    pill(181,y+35,38,19,8,pale);pill(195,y+37,10,6,3,0x583c3a);
    if(mood==Mood::Speaking)pill(194,y+46,12,3+ms/150%4,2,dark);
    else{line(200,y+42,195,y+46,1,dark);line(200,y+42,205,y+46,1,dark);}
    moodMarks(ms,mood,y+2);shine(151,50+beat,2,pale);deskKeyboard(ms,mood,0xffc78f);
}
void owl(int ms,Mood mood){
    int beat=int(1.9f*sinf(ms*.003f)),y=43+(mood==Mood::Disconnected?5:beat);
    C dark=0x49578e,plum=0x6979ad,light=0xaabbee,pale=0xe4eaff;
    pill(153,119,94,8,4,0x281b36);
    pill(164,85,72,39,15,ink);pill(167,87,66,34,14,dark);
    pill(171,88,58,30,13,plum);pill(181,93,38,24,10,light);
    for(int k:{0,1}){
        int x=k?213:165,hand=104-(mood==Mood::Listening?2:0);
        pill(x,hand,23,18,7,ink);pill(x+2,hand+1,19,15,6,plum);
        box(x+5,hand+4,13,2,light);
        pill(x+4,119,14,6,2,0xe9ae70);
    }
    poly({{156,y+19},{158,y-11},{189,y+13}},ink);poly({{159,y+15},{161,y-7},{184,y+13}},dark);
    poly({{211,y+13},{242,y-11},{244,y+19}},ink);poly({{216,y+13},{239,y-7},{241,y+15}},dark);
    pill(153,y,94,60,18,ink);pill(155,y+2,90,56,17,dark);
    pill(158,y+2,84,50,16,plum);pill(164,y+5,72,12,6,light);
    // Two large soft-feather disks and amber eyes are a distinct owl expression.
    pill(165,y+15,35,33,15,light);pill(200,y+15,35,33,15,light);
    pill(168,y+17,29,28,13,pale);pill(203,y+17,29,28,13,pale);
    creatureEyes(ms,mood,y+28,0xd2a46c,false);
    poly({{193,y+39},{206,y+39},{200,y+48}},0xad7147);
    poly({{195,y+39},{204,y+39},{200,y+44}},0xffd193);
    if(mood==Mood::Speaking)box(198,y+44,5,3+ms/140%3,0xad7147);
    moodMarks(ms,mood,y+2);shine(249,42-beat,2,pale);deskKeyboard(ms,mood,0xbac6ff);
}
void robotPet(int ms,Mood mood,int kind){
    const C shell[]={0xdacaf0,0x849edc,0xe69b78,0x78cbbf};
    const C shade[]={0x9277ba,0x485b9a,0xa75549,0x367f85};
    const C pale[]={0xfff3ff,0xeaf0ff,0xffe9cd,0xdbfff3};
    const C light[]={0xe5abff,0x9adfff,0xffc994,0x8ff6cc};
    C dark=shade[kind],color=shell[kind],hi=pale[kind],led=light[kind];
    int bob=breath(ms,mood),y=45+(mood==Mood::Disconnected?4:bob);
    pill(153,119,94,8,4,0x281b36);
    if(kind==2){ // red panda's striped curled tail
        pill(225,87,30,34,13,ink);pill(228,90,24,27,11,dark);
        box(229,95,23,5,color);box(231,106,20,5,hi);
    }else if(kind==3){ // turtle's back shell, segmented teal panels
        pill(147,82,108,43,17,ink);pill(150,84,102,39,15,dark);
        pill(154,86,94,32,13,0x477b83);line(158,99,171,86,2,0x92d3bf);
        line(232,86,247,101,2,0x92d3bf);
        line(239,93,249,94,2,0x92d3bf);line(149,94,160,94,2,0x92d3bf);
        pill(149,108,17,14,6,dark);pill(236,108,17,14,6,dark);
    }
    pill(166,87,68,38,15,ink);pill(168,89,64,34,13,dark);
    pill(173,90,54,28,11,color);pill(183,96,34,20,8,hi);
    if(kind==1){ // penguin flippers and little orange feet
        for(int k:{0,1}){int x=k?228:153;int f=mood==Mood::Speaking?ms/230%2:0;
            pill(x,91-f,17,25,7,ink);pill(x+2,92-f,13,21,5,dark);box(x+4,94-f,7,10,color);
            pill(k?210:175,116,17,8,3,0xf3b46a);}
    }
    if(kind==0){ // bunny ears, each with a porcelain bevel and illuminated inset
        for(int k:{0,1}){int x=k?207:171,tilt=mood==Mood::Listening?2:0;
            pill(x,y-24-tilt,22,37+tilt,9,ink);pill(x+2,y-23-tilt,18,33+tilt,8,dark);
            pill(x+4,y-22-tilt,14,30+tilt,6,color);pill(x+7,y-19-tilt,8,22+tilt,4,0xe9a9d0);
            box(x+8,y-17-tilt,3,12,hi);}
    }else if(kind==2){ // rounded red-panda ears
        for(int x:{157,218}){pill(x,y-12,25,29,10,ink);pill(x+2,y-10,21,25,9,dark);pill(x+4,y-8,17,20,7,hi);pill(x+7,y-6,11,12,5,color);}
    }
    // Glossy molded shell and inset dark display repeat the BOER robot visual grammar.
    pill(153,y,94,60,18,ink);pill(155,y+2,90,56,17,dark);
    pill(158,y+2,84,52,16,color);pill(161,y+4,78,47,15,hi);
    if(kind==1){pill(160,y+4,80,38,15,dark);pill(163,y+5,74,11,5,color);}
    else{pill(164,y+6,68,10,5,hi);box(180,y+8,18,2,white);}
    pill(163,y+12,74,42,13,dark);pill(165,y+14,70,39,12,ink);
    pill(167,y+16,66,35,11,0x17152a);
    line(169,y+22,174,y+17,2,0x4c486b);
    int eh=mood==Mood::Disconnected||(ms%3890<120&&mood!=Mood::Error)?2:mood==Mood::Listening?17:13;
    int look=mood==Mood::Processing?3:(ms/2600%3==1?-2:0);
    for(int k:{0,1}){int x=(k?215:185)+look,cy=y+30;
        if(mood==Mood::Error){line(x-4,cy-4,x+4,cy+4,2,0xff6585);line(x+4,cy-4,x-4,cy+4,2,0xff6585);}
        else{glow(x,cy,10,led,102);pill(x-5,cy-eh/2,10,eh,std::min(5,eh/2),led);
            if(eh>5){pill(x-3,cy-eh/2+1,6,eh-2,3,hi);box(x-2,cy-eh/2+1,3,4,white);}}
    }
    if(kind==0){pill(181,y+38,9,3,1,0xeea6cf);pill(210,y+38,9,3,1,0xeea6cf);pill(195,y+38,10,5,2,0xf2aed6);}
    else if(kind==1){poly({{192,y+38},{208,y+38},{200,y+45}},0xc98356);poly({{194,y+38},{206,y+38},{200,y+43}},0xffcf84);}
    else if(kind==2){pill(180,y+38,10,3,1,0xeaa55d);pill(210,y+38,10,3,1,0xeaa55d);pill(195,y+38,10,5,2,hi);}
    else{pill(184,y+38,8,3,1,0x8af4d1);pill(208,y+38,8,3,1,0x8af4d1);box(197,y+39,6,2,led);}
    if(mood==Mood::Speaking)pill(195,y+44,10,3+ms/150%3,2,led);
    else if(mood==Mood::Processing)for(int k=-1;k<=1;k++)box(199+k*5,y+44-((ms/160)%3==k+1?2:0),3,2,led);
    else {line(196,y+44,200,y+46,1,led);line(200,y+46,204,y+44,1,led);}
    deskKeyboard(ms,mood,led);
    for(int k:{0,1}){int hand=108-((mood==Mood::Speaking||mood==Mood::Processing)?(ms/180+k)%2*3:0),x=k?215:162;
        pill(x,hand,23,14,6,ink);pill(x+2,hand+1,19,11,5,dark);
        pill(x+3,hand+1,17,8,4,color);box(x+6,hand+2,11,3,hi);}
    moodMarks(ms,mood,y+2);shine(250,42-bob,2,led);
}
// Minecraft Drops-inspired 2.5D chibi projection.  Each axis-aligned plate
// samples the original Java skin UV atlas directly.  The head stays upright,
// with a broad front and a narrow darkened side (no top-plane perspective).
// Compressed torso and sleeves, then a short pair of feet, sit beneath it.
// Never resize the whole sprite or move its registration between mood frames.
struct SkinUV {
    int u,v,w,h,ou=-1,ov=-1;
    bool mirror=false;
};
C texel(const SkinUV& uv,int x,int y){
    int u=uv.u+(uv.mirror?uv.w-1-x:x),v=uv.v+y;
    if(u<0||u>=64||v<0||v>=textureHeight)return 0x473950;
    const uint8_t* base=skin+4*(v*64+u);
    C c=base[3]?C(base[0]<<16|base[1]<<8|base[2]):0x473950;
    const int ou=uv.ou+(uv.mirror?uv.w-1-x:x),ov=uv.ov+y;
    // Match the transparent jacket, sleeve, trousers and hat texels in the
    // same logical face.  Fully transparent overlay pixels preserve base;
    // opaque ones replace it exactly.  No painted/deduced facial features.
    if(uv.ou>=0&&uv.ov>=0&&ou>=0&&ou<64&&ov>=0&&ov<textureHeight){
        const uint8_t* q=skin+4*(ov*64+ou);
        if(q[3]==255)c=C(q[0]<<16|q[1]<<8|q[2]);
        else if(q[3])c=mix(c,C(q[0]<<16|q[1]<<8|q[2]),(q[3]*256+127)/255);
    }
    return c;
}
void skinPlate(Pixel* dst,int scale,const SkinUV& uv,int x,int y,int w,int h,int shade=0){
    // Render at the native screen size when requested and sample texels by
    // nearest neighbor.  Integer rectangles ensure every seam is contiguous
    // and a face remains pixel-sharp even when shown as a small portrait.
    const int stride=W*scale,limit=H*scale;
    x*=scale;y*=scale;w*=scale;h*=scale;
    if(w<=0||h<=0)return;
    const int xmin=std::max(0,x),ymin=std::max(0,y);
    const int xmax=std::min(stride,x+w),ymax=std::min(limit,y+h);
    for(int yy=ymin;yy<ymax;yy++){
        const int ty=(yy-y)*uv.h/h;
        for(int xx=xmin;xx<xmax;xx++){
            C c=texel(uv,(xx-x)*uv.w/w,ty);
            if(shade)c=mix(c,0x1b1629,shade);
            dst[yy*stride+xx]=rgb(c);
        }
    }
}
void paintSkin(Pixel* dst,int scale,int ms,Mood mood){
    const bool modern=textureHeight==64,slim=modern&&skinny;
    const int aw=slim?3:4;
    // Source reference proportions: head 94 wide (front 62 / side 32),
    // 70 tall; compressed 19-tall torso and 8-tall boots below.
    constexpr int front=62,side=32,headH=70,shirtH=19,legH=8,footY=122;
    constexpr int headX=(W-front-side)/2,headY=footY-headH-shirtH-legH;
    constexpr int shirtY=headY+headH,legY=shirtY+shirtH;
    constexpr int chestW=34,sideW=26;
    const int sleeveW=slim?10:13,fullW=chestW+2*sleeveW;
    const int leftX=headX+(front-fullW)/2+3,chestX=leftX+sleeveW,rightX=chestX+chestW;
    const int bodyEdge=rightX+sleeveW;
    const bool animated=mood==Mood::Speaking||mood==Mood::Processing;
    // Tiny alternating sleeve motion is physically attached under the head.
    // The two-pixel tucked overlap prevents gaps even mid-gesture.
    const int motion=animated?((ms/190)%3==1?2:0):mood==Mood::Listening?1:0;
    const int leftHand=animated&&((ms/190)%2)?motion:0;
    const int rightHand=animated&&!(ms/190%2)?motion:mood==Mood::Listening?1:0;

    // Compressed legs are drawn first, behind the jacket and sleeve hems.
    // Legacy 64x32 skins reuse mirrored limb textures, while modern skins
    // preserve independent left/right leg UVs and trouser layers.
    skinPlate(dst,scale,{modern?20:4,modern?52:20,4,12,modern?4:-1,52,!modern},
              chestX+chestW/2,legY,chestW/2,legH);
    skinPlate(dst,scale,{modern?24:0,modern?52:20,4,12,modern?8:-1,52,!modern},
              chestX+chestW,legY,sideW*2/3,legH,56);
    skinPlate(dst,scale,{4,20,4,12,modern?4:-1,36},
              chestX,legY,chestW/2,legH);
    // Body-side and right-hand shell stay flush with their front pieces.
    skinPlate(dst,scale,{modern?36+aw:40,modern?52:20,4,12,modern?52+aw:-1,52,!modern},
              bodyEdge,shirtY-2,sideW,shirtH+2-rightHand,54);
    skinPlate(dst,scale,{44,20,aw,12,modern?44:-1,36},
              leftX,shirtY-2,sleeveW,shirtH+2-leftHand);
    skinPlate(dst,scale,{20,20,8,12,modern?20:-1,36},
              chestX,shirtY-2,chestW,shirtH+2);
    skinPlate(dst,scale,{modern?36:44,modern?52:20,aw,12,modern?52:-1,52,!modern},
              rightX,shirtY-2,sleeveW,shirtH+2-rightHand);
    // Head dominates the silhouette.  All eight original front-face texels
    // retain exact skin colors while the right plane receives subtle shade.
    // Head overlay is included per texel, so hair/hats/hoods remain intact.
    skinPlate(dst,scale,{16,8,8,8,48,8},headX+front,headY,side,headH,54);
    skinPlate(dst,scale,{8,8,8,8,40,8},headX,headY,front,headH);
}
void skinMarks(int ms,Mood mood){
    pill(162,122,76,4,2,0x211331);
    if(mood==Mood::Processing)for(int i=0;i<3;i++)pill(250+i*4,29-(ms/180%3==i?3:0),3,3,1,lilac);
    if(mood==Mood::Listening||mood==Mood::Speaking)for(int i=0;i<3;i++){
        int h=4+int(5*(1+sinf(ms*.013f+i)));pill(251+i*4,51-h/2,2,h,1,0x76ecea);}
    if(mood==Mood::Disconnected||mood==Mood::Error)pill(251,117,5,5,2,mood==Mood::Error?0xff779d:0xaaa0b8);
}
void blockAvatar(int ms,Mood mood){skinMarks(ms,mood);paintSkin(work,1,ms,mood);}
void presenceMarks(int ms,Mood mood) {
    // All marks are inside the established 105..269 x 0..131 dirty region,
    // also inside the avatar crop. No new render targets or dynamic assets.
    const auto pose=poseFor(mood);
    int x=252,y=20;
    if(pose==Pose::Music){
        y-=int((ms/100)%9);
        for(int offset:{0,9}){
            int xx=x+offset-7,yy=y+(offset?4:0);
            C c=offset?0xbba3ff:0x8ce8d4;
            pill(xx-3,yy+8,5,4,2,c);box(xx+1,yy,2,10,c);box(xx+3,yy,4,2,c);
        }
    }else if(pose==Pose::Focus){
        // A small, steady hourglass; it never represents a second timer.
        box(x-5,y-7,11,2,0xbb9ce8);box(x-5,y+7,11,2,0xbb9ce8);
        line(x-4,y-4,x+4,y+5,1,0xd7bef5);line(x+4,y-4,x-4,y+5,1,0xd7bef5);
        box(x-2,y+3,5,3,0xe4c4ff);
    }else if(pose==Pose::Drowsy){
        y-=int(ms/240%7);
        box(x-6,y,6,1,0xb3aad1);line(x-1,y,x-6,y+5,1,0xb3aad1);box(x-6,y+5,6,1,0xb3aad1);
        box(x+3,y-7,7,1,0xd1bce8);line(x+9,y-7,x+3,y-1,1,0xd1bce8);box(x+3,y-1,7,1,0xd1bce8);
    }else if(pose==Pose::Welcome){
        y+=int(2*sinf(ms*.008f));
        pill(x-6,y-4,7,7,3,0xff9ac4);pill(x,y-4,7,7,3,0xff9ac4);
        poly({{x-6,y},{x+6,y},{x,y+7}},0xff9ac4);
    }else if(pose==Pose::Celebrate){
        // Brief soft confetti, constrained to the space beside the head.
        for(int i=0;i<6;i++){
            int xx=242+(i*7)%20,yy=5+(i*11+int(presence.age/65))%21;
            shine(xx,yy,1+i%2,i%2?0xf9d69f:0xcbb5ff);
        }
    }else if(pose==Pose::Curious){
        shine(x,y,2,0xe2c9ff);dot(x+7,y-6,0xafe9df);
    }
}
void assistant(int ms, Mood mood) {
    if (character == 3 && textureHeight) { blockAvatar(ms,mood); presenceMarks(ms,mood); return; }
    if (character == 0) robot(ms, mood);
    else if(character==1) duck(ms,mood);
    else if(character==4)fox(ms,mood);
    else if(character==5)frog(ms,mood);
    else if(character==6)bear(ms,mood);
    else if(character==7)owl(ms,mood);
    else if(character>=8&&character<=11)robotPet(ms,mood,character-8);
    else cat(ms,mood);
    presenceMarks(ms,mood);
}
void digits(int h,int m){
    static const char* maps[]={"6999996","2622227","691248f","e11611e","1359f11","f8e1196","688e996","f112444","6996996","6997116"};
    // Two-pass close outline, not a darkened pane: legibility remains on snow
    // and midday skies while the entire window is equally illuminated.
    for(int pass=0;pass<2;pass++){
        int x=16,r=pass==0?1:0;C c=pass==0?0x25223c:white;
        for(int n:{h/10,h%10,-1,m/10,m%10}){
            if(n==-1){box(x+1-r,28-r,4+2*r,4+2*r,pass?lilac:c);box(x+1-r,40-r,4+2*r,4+2*r,pass?lilac:c);x+=11;continue;}
            for(int j=0;j<7;j++){char d=maps[n][j];int row=d<='9'?d-'0':10+d-'a';
                for(int i=0;i<4;i++)if(row&(8>>i))box(x+i*4-r,22+j*4-r,4+2*r,4+2*r,c);}
            x+=20;
        }
    }
}
void expand(int a, int b, int c, int d) {
    for (int y = b; y < d; y++) {
        Pixel* row = screen + y * 4 * W;
        for (int x = a; x < c; x++)
            row[x * 2] = row[x * 2 + 1] = work[y * W + x];
        memcpy(row + 2 * W + 2 * a, row + 2 * a, (c - a) * 4);
    }
}
void weatherDot(int x,int y,C c,int alpha){
    if(x<weatherX0||x>=weatherX1||y<0||y>=weatherY1)return;
    int i=y*W+x;
    if(!weatherMasked(x,y))return;
    Pixel p=work[i];
    C behind=((p&63488)<<8)|((p&2016)<<5)|((p&31)<<3);
    dot(x,y,mix(behind,c,alpha));
}
uint32_t particleHash(uint32_t x){
    x^=x>>16;x*=0x7feb352du;x^=x>>15;x*=0x846ca68bu;x^=x>>16;return x;
}
void driftingMist(uint32_t t,int atmosphere){
    bool fog=fogSky(atmosphere),warm=atmosphere==Sunrise||atmosphere==Sunset;int count=fog?9:6;
    C mist=warm?0xffe5d4:nightSky(atmosphere)?0x9bbcc9:0xf1f6ef;
    for(int n=0;n<count;n++){
        uint32_t h=particleHash(n+921u);int w=45+int(h%85),hgt=(fog?7:warm?3:5)+int((h>>12)%5);
        int y=(fog?48:6)+int((h>>7)%(fog?57u:42u));
        int cx=int((t/(fog?110u:160u)+h%480u)%480u)-70;
        for(int dy=-hgt;dy<=hgt;dy++){
            int ww=w-(w*dy*dy)/(2*hgt*hgt);
            int alpha=(fog?65:warm?23:48)*(hgt+1-abs(dy))/(hgt+1);
            for(int dx=-ww;dx<=ww;dx+=2){
                int a=alpha*(ww+1-abs(dx))/(ww+1);
                weatherDot(cx+dx,y+dy,mist,a);weatherDot(cx+dx+1,y+dy,mist,a);
            }
        }
    }
}
void animateWeather(uint32_t t,int atmosphere){
    if(fogSky(atmosphere)||cloudSky(atmosphere)||atmosphere==Sunrise||atmosphere==Sunset){driftingMist(t,atmosphere);return;}
    bool rain=rainSky(atmosphere),storm=stormSky(atmosphere),night=nightSky(atmosphere);
    const int count=rain?(storm?230:174):175,span=weatherX1-weatherX0;
    for(int n=0;n<count;n++){
        uint32_t h=particleHash(n+313u);
        int speed=rain?(storm?75:42)+int(h%(storm?75:49)):8+int(h%15);
        uint32_t travel=(uint32_t)(((uint64_t)t*speed)/1000u)+(h>>9)%135u;
        uint32_t pass=travel/135u;
        uint32_t drift=particleHash(h^pass*0x9e3779b9u);
        int y=int(travel%135u)-13,x=weatherX0+int(drift%span);
        if(rain){
            x-=((y+13)*(2+int(h%(storm?7:4))))/16;
            if(x<weatherX0)x+=span;
            int len=3+int((h>>7)%(storm?12:8)),alpha=(night?78:90)+int((h>>17)%82);
            C c=night?0xb3d4fd:0xeff9ff;
            for(int j=0;j<len;j++)weatherDot(x-j/(storm?2:3),y+j,c,alpha*(j+1)/len);
        }else{
            float phase=float(h%628u)*.01f+float(t%240000u)*.0008f;
            x+=int(5*sinf(phase)+3*sinf(phase*1.7f))+((y+13)/16);
            if(x>=weatherX1)x-=span;else if(x<weatherX0)x+=span;
            int alpha=112+int((h>>18)%111);
            weatherDot(x,y,0xf5fcff,alpha);
            if(h%3==0){weatherDot(x+1,y,0xe4f1fc,alpha*2/3);weatherDot(x,y+1,0xf3f9ff,alpha*3/4);}
        }
    }
    if(storm){
        // Infrequent, softened lightning: one distant fork; never a full-screen
        // bright flash or a repeated rapid strobe.
        uint32_t epoch=t/11000u,h=particleHash(epoch+1971),phase=t%11000u,arrival=1500u+h%7000u;
        if(phase>=arrival&&phase<arrival+280u){
            int alpha=int((arrival+280u-phase)*112u/280u),x=30+int(h%268u),y=0;
            for(int branch=0;branch<8;branch++){
                int xx=x+int(particleHash(h+branch)%31)-15;
                int yy=y+7+int(particleHash(h+branch+37)%7);
                int n=std::max(abs(xx-x),yy-y);
                for(int i=0;i<=n;i++)weatherDot(x+(xx-x)*i/std::max(n,1),y+(yy-y)*i/std::max(n,1),0xf0f3ff,alpha);
                if(branch==3)for(int k=0;k<13;k++)weatherDot(xx+k,yy+k/2,0xc6d8ec,alpha/2);
                x=xx;y=yy;
            }
        }
    }
}
RoomEditor::Footprint animationBounds(bool wet,bool roomWet){
    RoomEditor::Footprint b{wet?weatherX0:105,0,wet?weatherX1:270,132};
    if(roomWet)for(int i=0;i<cachedLayout.count;i++){
        if(cachedLayout.items[i].type!=8)continue;
        auto pane=RoomEditor::footprint(cachedLayout.items[i]);
        b.left=std::min(b.left,std::max(0,pane.left));
        b.right=std::max(b.right,std::min(W,pane.right+1));
        b.bottom=std::max(b.bottom,std::min(H,pane.bottom));
    }
    return b;
}
void live(uint32_t t, Mood state) {
    int ms=t%120000;
    bool wet=!customRoom&&movingSky(roomBackground),roomWet=customRoom&&RoomEditor::movingWeather(cachedLayout);
    auto b=animationBounds(wet,roomWet);int left=b.left,right=b.right,height=b.bottom;
    for(int y=0;y<height;y++)
        memcpy(work+y*W+left,base+y*W+left,(right-left)*sizeof(Pixel));
    if(wet)animateWeather(t,roomBackground);
    if(roomWet)RoomEditor::windowWeather(cachedLayout,t,[](int x,int y,unsigned color,int alpha){
        if(x<0||x>=W||y<0||y>=H)return;
        Pixel p=work[y*W+x];C behind=((p&63488)<<8)|((p&2016)<<5)|((p&31)<<3);
        dot(x,y,mix(behind,color,alpha));
    });
    if((wet||roomWet)&&clockVisible)digits(clockHour,clockMinute);
    // Auras occupy only the companion's bounded animated region. They're
    // behind the companion, preserving faces, skin UVs and mood indicators.
    switch(requestedDecor[DeskDecor::Aura]){
        case 1:glow(200,68,47,UI::themeColor(0xb38aff),100);break;
        case 2:
            for(int k=0;k<6;k++){
                float a=float(ms%12000)*.000523599f+k*1.047198f;
                int x=200+int(51*cosf(a)),y=59+int(37*sinf(a));
                shine(x,y,k%3==0?2:1,UI::themeColor(k%2?0xf6d6ff:0xb38aff));
            }break;
        case 3:
            for(int x=151;x<250;x++){
                int y=119+int(3*cosf((x-200)*.032f));
                dot(x,y,UI::themeColor(0xb38aff));
                if(x%3==0)dot(x,y+1,UI::themeColor(0xf1cfff));
            }break;
        default:break;
    }
    if(!customRoom&&!requestedDecor[DeskDecor::DeskObject])for(int k=0;k<2;k++)for(int i=0;i<9;i++){
        int u=ms/160%10;
        dot(115+k*6+int(1.7*sinf((i+u)*.7f)),103-i-u/3,0xd9b3ef);
    }
    if(character==3&&textureHeight){skinMarks(ms,state);presenceMarks(ms,state);expand(left,0,right,height);paintSkin(screen,2,ms,state);return;}
    assistant(ms,state);
    expand(left,0,right,height);
}
} // namespace
void setPresence(Presence::Frame frame){presence=frame;}
void setTheme(int theme){requestedTheme=theme;}
void setBackground(int mode){requestedBackground=std::clamp(mode,0,20);}
void setRoomStyle(int style){requestedRoomStyle=std::clamp(style,0,4);}
void setCustomRoom(bool enabled,RoomEditor::Layout layout){requestedCustom=enabled;requestedLayout=RoomEditor::sanitize(layout);}
void setDeskDecor(DeskDecor::Options options){requestedDecor=DeskDecor::sanitize(options);}
void setCharacter(int selected) {
    character = selected==3&&!textureHeight?0:std::clamp(selected,0,11);
}
bool setSkin(const uint8_t* rgba,int w,int h) {
    if (!rgba || w<64 || w>1024 || w%64 || h<=0 || h>w || (h!=w && h*2!=w)) return false;
    // skinData() exposes canonical pixels; re-importing that exact atlas is a
    // no-op. Reject a different shape before memset/copy can read cleared bytes.
    if(rgba==skin)return w==64&&h==textureHeight;
    int scale=w/64;
#ifdef ARDUINO
    if(!skin){skin=static_cast<uint8_t*>(ps_malloc(64*64*4));if(!skin)return false;}
#endif
    memset(skin,0,64*64*4);
    textureHeight=h/scale;
    for(int y=0;y<textureHeight;y++) for(int x=0;x<64;x++)
        memcpy(skin+4*(64*y+x),rgba+4*(w*y*scale+x*scale),4);
    return true;
}
bool hasSkin(){return textureHeight!=0;}
void clearSkin(){textureHeight=0;if(character==3)character=0;}
void setSlim(bool slim){skinny=slim;}
int skinHeight(){return textureHeight;}
const uint8_t* skinData(){return skin;}
const lv_image_dsc_t* render(uint32_t ms, Mood state, int hour, int minute, bool showTime) {
    if (!screen) {
#ifdef ARDUINO
        base = (Pixel*)ps_malloc(W * H * 12);
#else
        base = (Pixel*)malloc(W * H * 12);
#endif
        if (!base)
            return nullptr;
        work = base + W * H;
        screen = work + W * H;
        desc.header.magic = LV_IMAGE_HEADER_MAGIC;
        desc.header.cf = LV_COLOR_FORMAT_RGB565;
        desc.header.w = W * 2;
        desc.header.h = H * 2;
        desc.header.stride = W * 4;
        desc.data = (const uint8_t*)screen;
        desc.data_size = W * H * 8;
    }
    int atmosphere=atmosphereFor(requestedBackground,hour);
    bool lamp=requestedDecor[DeskDecor::Lighting]==2||
        (requestedDecor[DeskDecor::Lighting]==0&&(nightSky(atmosphere)||atmosphere==Sunset));
    clockVisible=showTime;clockHour=std::clamp(hour,0,23);clockMinute=std::clamp(minute,0,59);
    if(roomTheme!=requestedTheme||roomBackground!=atmosphere||roomStyle!=requestedRoomStyle||roomLamp!=lamp||roomDecor!=requestedDecor||customRoom!=requestedCustom||(requestedCustom&&cachedLayout!=requestedLayout)){
        customRoom=requestedCustom;cachedLayout=requestedLayout;
        if(customRoom)customRoomArt(cachedLayout);else room(atmosphere,requestedRoomStyle,lamp);roomTheme=requestedTheme;roomBackground=atmosphere;
        roomStyle=requestedRoomStyle;roomLamp=lamp;roomDecor=requestedDecor;
        if(!customRoom&&roomTheme && atmosphere==Night)for(int i=0;i<W*H;i++){
            unsigned v=work[i];C c=((v&0xf800)<<8)|((v&0x7e0)<<5)|((v&31)<<3);
            work[i]=rgb(UI::themeColor(c));
        }
        memcpy(base,work,W*H*2);
    }
    memcpy(work, base, W * H * 2);
    if (showTime)
        digits(clockHour,clockMinute);
    expand(0, 0, W, H);
    live(ms, state);
    return &desc;
}
const lv_image_dsc_t* avatar(uint32_t ms, Mood state) {
    // Reuse the same animated character in conversations, sampling every other pixel.
    static Pixel face[64 * 66];
    static lv_image_dsc_t small{};
    if (!work && !render(ms, state, 0, 0, false))
        return nullptr;
    small.header.magic = LV_IMAGE_HEADER_MAGIC;
    small.header.cf = LV_COLOR_FORMAT_RGB565;
    small.header.w = 64;
    small.header.h = 66;
    small.header.stride = 128;
    small.data = (const uint8_t*)face;
    small.data_size = sizeof(face);
    box(136,2,128,132,UI::themeColor(0x0d0918));
    assistant(ms % 120000, state);
    for (int y = 0; y < 66; y++)
        for (int x = 0; x < 64; x++) {
            int j = y * 2 + 2;
            face[y * 64 + x] = work[j * W + 136 + 2 * x];
        }
    return &small;
}
const lv_image_dsc_t* portrait(int selected) {
    selected=selected==3&&!textureHeight?0:std::clamp(selected,0,11);
    static Pixel* faces[12]{};
    static lv_image_dsc_t cards[12]{};
    if(!work&&!render(900,Mood::Idle,0,0,false))return nullptr;
    if(!faces[selected]){
#ifdef ARDUINO
        faces[selected]=(Pixel*)ps_malloc(128*132*sizeof(Pixel));
#else
        faces[selected]=(Pixel*)malloc(128*132*sizeof(Pixel));
#endif
        if(!faces[selected])return nullptr;
    }
    int old=character;character=selected;
    auto lastPresence=presence;presence={};
    box(136,2,128,132,UI::themeColor(0x0d0918));assistant(900,Mood::Idle);character=old;presence=lastPresence;
    int height=selected==3?112:132,y0=selected==3?12:2;
    for(int y=0;y<height;y++)memcpy(faces[selected]+y*128,work+(y+y0)*W+136,128*sizeof(Pixel));
    auto& card=cards[selected];card.header.magic=LV_IMAGE_HEADER_MAGIC;
    card.header.cf=LV_COLOR_FORMAT_RGB565;card.header.w=128;card.header.h=height;card.header.stride=256;
    card.data=reinterpret_cast<const uint8_t*>(faces[selected]);card.data_size=128*height*2;
    lv_image_cache_drop(&card);
    return &card;
}
void animate(lv_obj_t* view, uint32_t ms, Mood state,bool full) {
    if (!screen || !view)
        return;
    live(ms, state);
    lv_area_t area;
    lv_obj_get_coords(view, &area);
    if(full){lv_obj_invalidate(view);return;}
    auto b=animationBounds(!customRoom&&movingSky(roomBackground),customRoom&&RoomEditor::movingWeather(cachedLayout));
    area.x2=area.x1+b.right*2-1;
    area.x1+=b.left*2;
    area.y2=area.y1+b.bottom*2-1;
    lv_obj_invalidate_area(view, &area);
}
} // namespace Scene



