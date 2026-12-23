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
int roomTheme=-1, requestedTheme=0, roomBackground=-1, requestedBackground=0;
int roomStyle=-1, requestedRoomStyle=0;
bool roomLamp=false;
constexpr int weatherX0=130, weatherX1=335, weatherY1=109;
constexpr int weatherWidth=weatherX1-weatherX0;
uint8_t weatherMask[(weatherWidth*weatherY1+7)/8]{};
bool weatherMasked(int x,int y){
    if(x<weatherX0||x>=weatherX1||y<0||y>=weatherY1)return false;
    int i=y*weatherWidth+x-weatherX0;
    return weatherMask[i>>3]&(1u<<(i&7));
}
bool precipitation(int atmosphere){return atmosphere==2||atmosphere==4;}
#ifndef ARDUINO
uint8_t skin[64 * 64 * 4]{};
int textureHeight = 0;
bool skinny = false;
#endif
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
void room(int atmosphere, int style, bool lamp) {
    seed = 713;
    // Moonlit window, distant haze and tower lights
    for (int y = 0; y < 119; y++) {
        const C upper[]={0x100c2b,0x559bd5,0x455d7b,0x9d4b59,0x607d9c}, middle[]={0x5922ad,0xa3d6f5,0x738da6,0xe6836e,0x99b6d3}, lower[]={0xff7cb1,0xeef6ea,0xa4b9c8,0xffce8c,0xe4eef4};
        C sky = y < 68 ? mix(upper[atmosphere], middle[atmosphere], y * 256 / 68) : mix(middle[atmosphere], lower[atmosphere], (y - 68) * 6);
        for (int x = 0; x < W; x++) {
            int a=atmosphere==1?std::clamp((x-98)*10+125,60,256):std::clamp((x-65)*2+(y-75)*3,0,240);
            dot(x, y, mix(0x100c25, sky, a));
        }
    }
    if(!precipitation(atmosphere))glow(271, 35, 49, atmosphere==1?0xfff3c7:atmosphere==3?0xffcd86:0xb465ff, 161);
    for (int i = 0; i < 180; i++) {
        int x = rnd(355), y = rnd(87);
        if (atmosphere!=0 || (x < 112 && y < 69))
            continue;
        dot(x, y, i % 4 ? 0x9167d4 : 0xf4d4ff);
    }
    for (int i = 0; atmosphere==0 && i < 14; i++)
        shine(119 + rnd(210), 4 + rnd(58), 1 + rnd(2), 0xe5befd);
    for (int j = -14; j <= 14; j++) {
        int w = int(sqrtf(208 - j * j));
        for (int i = -w; i <= w; i++)
            if (atmosphere==1 || atmosphere==3 || (atmosphere==0 && (i - 7) * (i - 7) + (j + 5) * (j + 5) > 172))
                dot(273 + i, 33 + j, j > 10 ? 0xffc2df : 0xffeddb);
    }
    for (int i = 0; i < 23; i++) {
        int x = 120 + rnd(212), y = 54 + rnd(32);
        C c=atmosphere==1?(y>68?0xb1ccdb:0xa3c3d4):atmosphere==3?(y>68?0xd18c8e:0xf1ab92):atmosphere==4?(y>68?0xc1d5e4:0xa6bbcf):atmosphere==2?(y>68?0x8ea6b6:0x687f9a):y>68?0xa34fce:0x7639bc;
        box(x, y, 6 + rnd(32), 1, c);
        box(x + 5, y - 1, 4 + rnd(15), 1, c);
    }
    if(style==1) {
        // Pine valley: three parallax ridges, snow-capped peaks, and a bank of firs.
        C ridge[3];
        if(atmosphere==0){ridge[0]=0x38375e;ridge[1]=0x282d48;ridge[2]=0x142f31;}
        else if(atmosphere==3){ridge[0]=0xc18582;ridge[1]=0x846762;ridge[2]=0x344b46;}
        else {ridge[0]=0x8aa8b5;ridge[1]=0x587d83;ridge[2]=0x2c5656;}
        for(int z=0;z<3;z++)for(int x=0;x<342;x++){
            int top=69+z*12+int(9*sinf(x*.025f+z*2.5f)+5*cosf(x*.061f+z));
            box(x,top,1,117-top,ridge[z]);
            if(atmosphere==4&&z<2)box(x,top,1,3,0xd8e5eb);
        }
        for(int x=6;x<338;x+=7+rnd(9)){
            int y=112-rnd(10), h=8+rnd(21);
            C c=mix(ridge[2],0x182d35,rnd(120));
            for(int j=0;j<h;j++){
                int w=1+(j%std::max(3,h/3))*5/std::max(3,h/3)+j/5;
                box(x-w,y-h+j,w*2+1,1,c);
                if(atmosphere==4&&j%7==0)box(x-w+1,y-h+j,w,1,0xbdcfdb);
            }
            box(x,y-2,2,7,0x493c3d);
        }
    }else for (int z = 0; z < 3; z++) {
        int x = 0;
        while (x < 342) {
            int w = 6 + rnd(11), y = 71 + z * 11 + rnd(18);
            if (x < 100)
                y += 14;
            if (rnd(7) == 0)
                y -= 10;
            C c=(atmosphere==1||atmosphere==4)?(z==0?0x8eafc8:z==1?0x63879e:0x476579):atmosphere==2?(z==0?0x748b9e:z==1?0x4b6079:0x35475e):atmosphere==3?(z==0?0xa4778d:z==1?0x74586f:0x49394f):z==0?0x502699:z==1?0x281a62:0x181339;
            if (x < 105)
                c = mix(0x14102d, c, x * 2);
            box(x, y, w, 119 - y, c);
            box(x, y, w, atmosphere==4?2:1, atmosphere==4?0xd7e6ed:mix(c, lilac, 65));
            if (rnd(3) == 0) {
                box(x + 3, y - 3, 4, 3, c);
                box(x + 4, y - 10, 1, 9, c);
                dot(x + 4, y - 10, pink);
            }
            for (int j = y + 3; j < 112; j += 4)
                for (int i = x + 2; i < x + w - 1; i += 4)
                    if (!rnd(3))
                        box(i,j,2,1,(atmosphere==1||atmosphere==4)?mix(c,0xeaf7ff,78):x<92?0x59457d:rnd(4)?0xac6de3:0xffb073);
            x += w + 1;
        }
    }
    if(style==2){
        // Arcade skyline: a luminous elevated transit line, not simply a tinted loft.
        box(0,98,340,2,0x252943);box(0,100,340,1,0x508b9e);
        for(int x=4;x<335;x+=41){box(x,98,2,14,0x252943);box(x,94,12,3,0x476b91);box(x+2,95,8,1,0x6bc7d1);}
    }
    // Capture the window before furniture. Precipitation is masked against the
    // finished static scene so drops never pass through the cup, plants or laptop.
    if(precipitation(atmosphere))memcpy(base,work,W*H*sizeof(Pixel));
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
    // Desktop
    for (int y = 115; y < H; y++)
        box(0, y, W, 1, mix(0x634187, 0x221837, (y - 115) * 10));
    box(0, 114, W, 2, 0xba73ce);
    for (int i = 0; i < 100; i++)
        box(rnd(400), 117 + rnd(22), 3 + rnd(41), 1, rnd(2) ? 0x47265b : 0x744286);
    box(0, 137, W, 1, 0x9864bc);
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
    plant(378, 108, 16);
    book(355,124,45,9,0x513288);
    if(style==1){
        // Warm timber shelves, desk grain, and wall-mounted leafy print.
        for(int y=115;y<H;y++)box(0,y,4,1,0x57443b);
        box(0,137,W,1,0x98765d);
        box(320,49,80,2,0x97715b);box(325,55,75,3,0x3d3034);
        box(350,62,35,36,0x342c32);box(352,64,31,32,0x967a63);box(354,66,27,28,0xe8d9b7);
        line(366,89,367,73,1,0x476753);
        line(367,78,361,74,3,0x729872);line(367,84,375,78,3,0x608465);
        // Timber cover plates give the wooden room its own visual identity.
        for(int x=343;x<400;x+=14)box(x,3,1,40,0x59463e);

    }else if(style==2){
        // Neon strip edges, modular sound bar, and a tiny arcade cabinet.

        box(0,137,400,1,0x52b0c4);
        box(320,49,80,2,0x746acd);box(325,55,75,2,0x22445f);
        pill(348,63,29,35,4,0x120f2b);box(351,65,23,22,0x7065b5);
        box(353,68,19,15,0x17172c);box(356,70,13,10,0x437f90);
        dot(359,74,0xff8ada);dot(366,75,0xa9f8e3);box(354,88,17,2,0x9285dc);
        dot(357,90,0xf4b1f1);dot(365,90,0x89e5f0);
    }
    if(atmosphere==1||atmosphere==3){
        // Bounce light changes the furniture and trim, not only the window's sky.
        for(int y=0;y<H;y++)for(int x=0;x<W;x++){
            Pixel p=work[y*W+x];C c=((p&63488)<<8)|((p&2016)<<5)|((p&31)<<3);
            const C ambient=atmosphere==1?0xf8e6cf:0xffb084;
            int amount=atmosphere==1?(x<112?26:63):(x<112?12:35);
            dot(x,y,mix(c,ambient,amount));
        }
    }
    memset(weatherMask,0,sizeof(weatherMask));
    if(precipitation(atmosphere)){
        for(int y=0;y<weatherY1;y++)for(int x=weatherX0;x<weatherX1;x++){
            // Ignore structural mullions and the shelf even if a color coincides.
            if((x>=129&&x<=135)||(x>=307&&x<=313)||(x>=320&&y>=49&&y<=57)||(x>=334))continue;
            int i=y*W+x;
            int bit=y*weatherWidth+x-weatherX0;
            if(base[i]==work[i])weatherMask[bit>>3]|=1u<<(bit&7);
        }
    }
    if(style!=0){
        // A genuine furniture/material change rather than a global hue filter:
        // preserve landscape and botanicals, tint only the purple furnishings.
        for(int y=0;y<H;y++)for(int x=0;x<W;x++){
            bool interior=y>=109||x<129||x>=341||(x>=307&&x<=313)||(x>=129&&x<=135)||
                          (x>=263&&x<=350&&y>=83)||(x>=320&&y>=49&&y<=57);
            if(!interior)continue;
            int i=y*W+x;
            if(precipitation(atmosphere)&&weatherMasked(x,y))continue;
            Pixel p=work[i];int r=((p>>11)&31)*255/31,g=((p>>5)&63)*255/63,b=(p&31)*255/31;
            if(b<r+10||b<g+14||r<g+5)continue;
            int l=(r+g+b)/3;
            C recolor=style==1?C((std::min(255,l+37)<<16)|(std::min(255,l+13)<<8)|std::max(0,l-10)):
                C((std::max(0,l-15)<<16)|(std::min(255,l+12)<<8)|std::min(255,l+27));
            work[i]=rgb(mix(C(r<<16|g<<8|b),recolor,style==1?158:112));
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
    int beat = int(2.7f * sinf(ms * .003f)), y = 43 + (off ? 6 : beat);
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
    int look = think ? 3 : ((ms / 3000) % 4 == 1 ? -2 : ((ms / 3000) % 4 == 3 ? 2 : 0));
    for (int k : {0, 1}) {
        int x = (k ? 215 : 185) + look, cy = y + 31 - (think ? 3 : 0);
        int h = off || (ms % 3890 < 120 && !err) ? 2 : listen ? 18 : 14;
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
void creatureEyes(int ms,Mood mood,int y,C light) {
    bool off=mood==Mood::Disconnected,err=mood==Mood::Error,think=mood==Mood::Processing;
    int look=think?3:((ms/2700)%4==1?-2:((ms/2700)%4==3?2:0));
    for(int i=0;i<2;i++){
        int x=(i?215:185)+look,cy=y-(think?3:0);
        int h=off||(ms%3890<120&&!err)?2:mood==Mood::Listening?17:14;
        if(err){line(x-4,cy-4,x+4,cy+4,2,light);line(x+4,cy-4,x-4,cy+4,2,light);}
        else{
            pill(x-6,cy-h/2,12,h,std::min(5,h/2),0x281d31);
            if(h>5){pill(x-4,cy-h/2+1,8,h-3,3,light);box(x-3,cy-h/2+2,4,4,white);dot(x+3,cy+3,white);}
        }
    }
}
void deskKeyboard(int ms,Mood mood,C keyColor){
    pill(166,116,68,12,5,ink);
    pill(169,117,62,8,3,0xa99abf);
    for(int r=0;r<2;r++)for(int x=174;x<225;x+=6)box(x,118+r*3,4,2,0x4b3e67);
    box(185,123,30,2,keyColor);
    if(mood==Mood::Speaking||mood==Mood::Processing){int k=ms/110%8;box(174+6*k,118,4,2,keyColor);}
}
void duck(int ms,Mood mood){
    int beat=int(2.3f*sinf(ms*.003f)),y=43+(mood==Mood::Disconnected?5:beat);
    C deep=0xc0802b,gold=0xf3bd45,cream=0xffe9a1,sun=0xfff3c7;
    pill(158,119,84,8,4,0x281b36);
    for(int x:{172,206}){pill(x,112,23,13,5,ink);pill(x+2,113,19,9,4,0xf5a34b);box(x+5,114,10,2,0xffd293);}
    pill(159,85,82,39,16,ink);pill(161,86,78,35,15,deep);
    pill(164,87,72,31,14,gold);pill(181,91,40,26,11,cream);
    int wing=mood==Mood::Speaking?(ms/160%2)*4:0;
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
    int beat=int(2.2f*sinf(ms*.003f)),y=44+(mood==Mood::Disconnected?5:beat);
    C shadow=0x655482,fur=0x9f92c8,light=0xd2c8ef,pale=0xf1e9ff;
    pill(156,119,90,8,4,0x281b36);
    int sway=int(4*sinf(ms*.004f));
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
    int beat=int(2.0f*sinf(ms*.003f)),y=43+(mood==Mood::Disconnected?5:beat);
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
    int beat=int(2.0f*sinf(ms*.003f)),y=45+(mood==Mood::Disconnected?5:beat);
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
    int beat=int(2.0f*sinf(ms*.003f)),y=43+(mood==Mood::Disconnected?5:beat);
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
    creatureEyes(ms,mood,y+28,0xd2a46c);
    poly({{193,y+39},{206,y+39},{200,y+48}},0xad7147);
    poly({{195,y+39},{204,y+39},{200,y+44}},0xffd193);
    if(mood==Mood::Speaking)box(198,y+44,5,3+ms/140%3,0xad7147);
    moodMarks(ms,mood,y+2);shine(249,42-beat,2,pale);deskKeyboard(ms,mood,0xbac6ff);
}
#ifndef ARDUINO
// Minecraft UV atlas: sample the user's own texels; never infer or redraw facial features.
// Each rectangular face is projected using nearest-neighbour sampling at native scene resolution.
struct UV { int u,v,w,h,ou=-1,ov=-1; bool mirror=false; };
C skinPixel(const UV& patch,int i,int j) {
    const int k=patch.mirror?patch.w-1-i:i;
    const int u=patch.u+k,v=patch.v+j;
    if(u<0||u>=64||v<0||v>=textureHeight)return 0x473950;
    const uint8_t* p=skin+4*(64*v+u);
    C c=p[0]<<16|p[1]<<8|p[2];
    if(!p[3])c=0x473950;
    int ou=patch.ou+k,ov=patch.ov+j;
    if(patch.ou>=0&&patch.ov>=0&&ou>=0&&ou<64&&ov>=0&&ov<textureHeight){
        const auto* q=skin+4*(64*ov+ou);
        c=mix(c,q[0]<<16|q[1]<<8|q[2],q[3]*256/255);
    }
    return c;
}
void face(const UV& uv,int x,int y,int w,int h,int shade=0,int rise=0,int swing=0) {
    // Horizontal shear projects the far side; vertical shear animates arms at the shoulder.
    for(int j=0;j<h;j++)for(int i=0;i<w;i++){
        C c=skinPixel(uv,i*uv.w/w,j*uv.h/h);
        dot(x+i+swing*j/h,y+j-rise*i/w,mix(c,0x181124,shade));
    }
}
void cap(const UV& uv,int x,int y,int width,int depth,int rise,int shade=16) {
    // Use exactly the same shear as the side face. Rasterizing by depth
    // rather than by row prevents a hairline of background along their seam.
    for(int d=depth-1;d>=0;d--)for(int i=0;i<width;i++)
        dot(x+i+d,y-rise*d/depth,
            mix(skinPixel(uv,i*uv.w/width,d*uv.h/depth),0x181124,shade));
}
void blockAvatar(int ms,Mood mood) {
    const bool modern=textureHeight==64;
    const int aw=skinny&&modern?3:4;
    const bool listening=mood==Mood::Listening,speaking=mood==Mood::Speaking;
    const bool thinking=mood==Mood::Processing;
    // Proportionate full-body model: each visible plane uses the original UVs.
    // The head is mildly stylized but no longer obscures the torso or trousers.
    constexpr int foot=121,legH=23,torsoH=32,headH=35;
    constexpr int bodyY=foot-legH-torsoH,headY=bodyY-headH;
    constexpr int bodyW=32,bodyDepth=9,frontW=38,sideW=12,rise=5;
    constexpr int bx=180,headX=bx+(bodyW-frontW)/2;
    const int armW=aw==3?11:14,armDepth=9;
    const int swing=speaking?(ms/200%2?1:-1):listening?-1:0;
    pill(154,120,92,6,3,0x211331);
    // Trousers, boots and sleeve overlays are deliberately drawn as real faces
    // rather than a flattened strip. Far leg goes behind its nearer neighbor.
    face({4,20,4,12,modern?4:-1,36},bx,foot-legH,bodyW/2,legH,5);
    face({modern?20:4,modern?52:20,4,12,modern?4:-1,52,!modern},bx+bodyW/2,foot-legH,bodyW/2,legH);
    face({modern?24:8,modern?52:20,4,12,modern?8:-1,52,!modern},bx+bodyW,foot-legH,bodyDepth,legH,43,3);
    // A minimal arm motion retains stable shoulder and foot anchors.
    cap({44,16,aw,4,modern?44:-1,32},bx-armW,bodyY,armW,armDepth,3);
    cap({20,16,8,4,modern?20:-1,32},bx,bodyY,bodyW,bodyDepth,3);
    cap({modern?36:44,modern?48:16,aw,4,modern?52:-1,48,!modern},bx+bodyW,bodyY,armW,armDepth,3);
    face({44,20,aw,12,modern?44:-1,36},bx-armW,bodyY,armW,torsoH,12,0,-swing);
    face({20,20,8,12,modern?20:-1,36},bx,bodyY,bodyW,torsoH);
    face({28,20,4,12,modern?28:-1,36},bx+bodyW,bodyY,bodyDepth,torsoH,42,3);
    face({modern?36:44,modern?52:20,aw,12,modern?52:-1,52,!modern},bx+bodyW,bodyY,armW,torsoH,5,0,swing);
    face({modern?36+aw:44+aw,modern?52:20,4,12,modern?52+aw:-1,52,!modern},
         bx+bodyW+armW,bodyY,armDepth,torsoH,43,3,swing);
    // Draw the shared front edge last: the UV planes meet without a cap gap,
    // flattened nose, or a moving side strip.
    cap({8,0,8,8,40,0},headX,headY,frontW,sideW,rise);
    face({16,8,8,8,48,8},headX+frontW,headY,sideW,headH,43,rise);
    face({8,8,8,8,40,8},headX,headY,frontW,headH);
    if(thinking) for(int i=0;i<3;i++)
        pill(245+i*5,headY+2-(ms/180%3==i?3:0),3,3,1,lilac);
    if(listening||speaking) for(int i=0;i<3;i++){
        int h=4+int(5*(1+sinf(ms*.013f+i)));
        pill(246+i*5,headY+24-h/2,2,h,1,0x76ecea);
    }
    if(mood==Mood::Disconnected||mood==Mood::Error)
        pill(251,foot-4,5,5,2,mood==Mood::Error?0xff779d:0xaaa0b8);
}
#endif
void assistant(int ms, Mood mood) {
#ifndef ARDUINO
    if (character == 3 && textureHeight) { blockAvatar(ms,mood); return; }
#endif
    if (character == 0) robot(ms, mood);
    else if(character==1) duck(ms,mood);
    else if(character==4)fox(ms,mood);
    else if(character==5)frog(ms,mood);
    else if(character==6)bear(ms,mood);
    else if(character==7)owl(ms,mood);
    else cat(ms,mood);
}
void digits(int h, int m) {
    static const char* maps[] = {"6999996", "2622227", "691248f", "e11611e", "1359f11",
                                 "f8e1196", "688e996", "f112444", "6996996", "6997116"};
    int x = 16;
    for (int n : {h / 10, h % 10, -1, m / 10, m % 10}) {
        if (n == -1) {
            box(x + 1, 28, 4, 4, lilac);
            box(x + 1, 40, 4, 4, lilac);
            x += 11;
            continue;
        }
        for (int j = 0; j < 7; j++) {
            char c = maps[n][j];
            int row = c <= '9' ? c - '0' : 10 + c - 'a';
            for (int i = 0; i < 4; i++)
                if (row & (8 >> i))
                    box(x + i * 4, 22 + j * 4, 4, 4, white);
        }
        x += 20;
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
void animateWeather(uint32_t t,int atmosphere){
    // Use distinct trajectories, lengths and fall speeds with newly hashed
    // positions whenever a drop exits the window. No fixed-frame GIF loop.
    const int count=atmosphere==2?116:120;
    const int span=weatherX1-weatherX0;
    for(int n=0;n<count;n++){
        uint32_t h=particleHash(n+313u);
        int speed=atmosphere==2?42+int(h%49):8+int(h%15);
        uint32_t travel=(uint32_t)(((uint64_t)t*speed)/1000u)+(h>>9)%135u;
        uint32_t pass=travel/135u;
        uint32_t drift=particleHash(h^pass*0x9e3779b9u);
        int y=int(travel%135u)-13;
        int x=weatherX0+int(drift%span);
        if(atmosphere==2){
            x-=((y+13)*(2+int(h%4)))/16;
            if(x<weatherX0)x+=span;
            int len=3+int((h>>7)%8),alpha=65+int((h>>17)%75);
            for(int j=0;j<len;j++)weatherDot(x-j/3,y+j,0xc4d8f0,alpha*(j+1)/len);
        }else{
            // Snowflakes drift more slowly and independently with light crosswinds.
            float phase=float(h%628u)*.01f+float(t%240000u)*.0008f;
            x+=int(5*sinf(phase)+3*sinf(phase*1.7f))+((y+13)/16);
            if(x>=weatherX1)x-=span;else if(x<weatherX0)x+=span;
            int alpha=112+int((h>>18)%111);
            weatherDot(x,y,0xf5fcff,alpha);
            if(h%3==0){weatherDot(x+1,y,0xe4f1fc,alpha*2/3);weatherDot(x,y+1,0xf3f9ff,alpha*3/4);}
        }
    }
}
void live(uint32_t t, Mood state) {
    int ms=t%120000;
    bool wet=precipitation(roomBackground);
    int right=wet?weatherX1:270;
    for(int y=0;y<132;y++)
        memcpy(work+y*W+105,base+y*W+105,(right-105)*sizeof(Pixel));
    if(wet)animateWeather(t,roomBackground);
    for(int k=0;k<2;k++)for(int i=0;i<9;i++){
        int u=ms/160%10;
        dot(115+k*6+int(1.7*sinf((i+u)*.7f)),103-i-u/3,0xd9b3ef);
    }
    assistant(ms,state);
    expand(105,0,right,132);
}
} // namespace
void setTheme(int theme){requestedTheme=theme;}
void setBackground(int mode){requestedBackground=std::clamp(mode,0,6);}
void setRoomStyle(int style){requestedRoomStyle=std::clamp(style,0,2);}
void setCharacter(int selected) {
#ifndef ARDUINO
    character = selected==3&&!textureHeight?0:std::clamp(selected,0,7);
#else
    character = selected==3?0:std::clamp(selected,0,7);
#endif
}
#ifndef ARDUINO
bool setSkin(const uint8_t* rgba,int w,int h) {
    if (!rgba || w<64 || w>1024 || w%64 || h<=0 || h>w || (h!=w && h*2!=w)) return false;
    int scale=w/64;
    memset(skin,0,sizeof(skin));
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
#endif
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
    int atmosphere=requestedBackground==6?4:(requestedBackground==4||requestedBackground==5)?(hour>=6&&hour<17?1:hour>=17&&hour<20?3:0):requestedBackground;
    bool lamp=atmosphere!=1&&(!precipitation(atmosphere)||hour<6||hour>=18);
    if(roomTheme!=requestedTheme||roomBackground!=atmosphere||roomStyle!=requestedRoomStyle||roomLamp!=lamp){
        room(atmosphere,requestedRoomStyle,lamp);roomTheme=requestedTheme;roomBackground=atmosphere;
        roomStyle=requestedRoomStyle;roomLamp=lamp;
        if(roomTheme && atmosphere==0)for(int i=0;i<W*H;i++){
            unsigned v=work[i];C c=((v&0xf800)<<8)|((v&0x7e0)<<5)|((v&31)<<3);
            work[i]=rgb(UI::themeColor(c));
        }
        memcpy(base,work,W*H*2);
    }
    memcpy(work, base, W * H * 2);
    if (showTime)
        digits(hour, minute);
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
#ifndef ARDUINO
    selected=selected==3&&!textureHeight?0:std::clamp(selected,0,7);
#else
    selected=selected==3?0:std::clamp(selected,0,7);
#endif
    static Pixel* faces[8]{};
    static lv_image_dsc_t cards[8]{};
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
    box(136,2,128,132,UI::themeColor(0x0d0918));assistant(900,Mood::Idle);character=old;
    int height=selected==3?112:132,y0=selected==3?12:2;
    for(int y=0;y<height;y++)memcpy(faces[selected]+y*128,work+(y+y0)*W+136,128*sizeof(Pixel));
    auto& card=cards[selected];card.header.magic=LV_IMAGE_HEADER_MAGIC;
    card.header.cf=LV_COLOR_FORMAT_RGB565;card.header.w=128;card.header.h=height;card.header.stride=256;
    card.data=reinterpret_cast<const uint8_t*>(faces[selected]);card.data_size=128*height*2;
    lv_image_cache_drop(&card);
    return &card;
}
void animate(lv_obj_t* view, uint32_t ms, Mood state) {
    if (!screen || !view)
        return;
    live(ms, state);
    lv_area_t area;
    lv_obj_get_coords(view, &area);
    area.x2 = area.x1 + (precipitation(roomBackground)?weatherX1*2-1:539);
    area.x1 += 210;
    area.y2 = area.y1 + 263;
    lv_obj_invalidate_area(view, &area);
}
} // namespace Scene



