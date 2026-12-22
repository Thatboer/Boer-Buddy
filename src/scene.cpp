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
int roomTheme=-1, requestedTheme=0;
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
void room() {
    seed = 713;
    // Moonlit window, distant haze and tower lights
    for (int y = 0; y < 119; y++) {
        C sky = y < 68 ? mix(0x100c2b, 0x5922ad, y * 256 / 68) : mix(0x5922ad, 0xff7cb1, (y - 68) * 6);
        for (int x = 0; x < W; x++) {
            int a = std::clamp((x - 65) * 2 + (y - 75) * 3, 0, 240);
            dot(x, y, mix(0x100c25, sky, a));
        }
    }
    glow(271, 35, 49, 0xb465ff, 161);
    for (int i = 0; i < 180; i++) {
        int x = rnd(355), y = rnd(87);
        if (x < 112 && y < 69)
            continue;
        dot(x, y, i % 4 ? 0x9167d4 : 0xf4d4ff);
    }
    for (int i = 0; i < 14; i++)
        shine(119 + rnd(210), 4 + rnd(58), 1 + rnd(2), 0xe5befd);
    for (int j = -14; j <= 14; j++) {
        int w = int(sqrtf(208 - j * j));
        for (int i = -w; i <= w; i++)
            if ((i - 7) * (i - 7) + (j + 5) * (j + 5) > 172)
                dot(273 + i, 33 + j, j > 10 ? 0xffc2df : 0xffeddb);
    }
    for (int i = 0; i < 23; i++) {
        int x = 120 + rnd(212), y = 54 + rnd(32);
        C c = y > 68 ? 0xa34fce : 0x7639bc;
        box(x, y, 6 + rnd(32), 1, c);
        box(x + 5, y - 1, 4 + rnd(15), 1, c);
    }
    for (int z = 0; z < 3; z++) {
        int x = 0;
        while (x < 342) {
            int w = 6 + rnd(11), y = 71 + z * 11 + rnd(18);
            if (x < 100)
                y += 14;
            if (rnd(7) == 0)
                y -= 10;
            C c = z == 0 ? 0x502699 : z == 1 ? 0x281a62 : 0x181339;
            if (x < 105)
                c = mix(0x14102d, c, x * 2);
            box(x, y, w, 119 - y, c);
            box(x, y, w, 1, mix(c, lilac, 65));
            if (rnd(3) == 0) {
                box(x + 3, y - 3, 4, 3, c);
                box(x + 4, y - 10, 1, 9, c);
                dot(x + 4, y - 10, pink);
            }
            for (int j = y + 3; j < 112; j += 4)
                for (int i = x + 2; i < x + w - 1; i += 4)
                    if (!rnd(3))
                        box(i, j, 2, 1, x < 92 ? 0x59457d : rnd(4) ? 0xac6de3 : 0xffb073);
            x += w + 1;
        }
    }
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
    glow(80, 105, 47, 0xff8763, 145);
    for (int i = 0; i < 37; i++) {
        for (int j = -7 - i / 2; j <= 7 + i / 2; j++) {
            int x = 83 + j, y = 80 + i;
            int p = work[y * W + x];
            dot(x, y,
                mix(((p & 63488) << 8) | ((p & 2016) << 5) | ((p & 31) << 3), 0xffad64, 92 - i * 2));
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
    box(68, 80, 30, 2, 0xffd08a);
    pill(77, 81, 12, 4, 2, 0xfff6bf);
    glow(83, 82, 17, 0xffce61, 178);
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
    book(355, 124, 45, 9, 0x513288);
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
void block(int x,int y,int w,int h,int d,C front,C top,C side){
    // Dark silhouette, chamfered top and side faces.
    poly({{x-1,y-1},{x+d-1,y-d-1},{x+w+d+1,y-d-1},{x+w+d+1,y+h-d+1},{x+w+1,y+h+1},{x-1,y+h+1}},ink);
    poly({{x,y},{x+d,y-d},{x+w+d,y-d},{x+w,y}},top);
    poly({{x+w,y},{x+w+d,y-d},{x+w+d,y+h-d},{x+w,y+h}},side);
    box(x,y,w,h,front);
    box(x+1,y+1,w-2,1,mix(front,white,95));
    box(x+1,y+1,1,h-2,mix(front,white,52));
    box(x+1,y+h-2,w-2,1,mix(front,ink,75));
}
void expressions(int x,int y,int ms,Mood mood,C eye,C glowColor,int spacing=18){
    bool blink=(ms%4300)<125||mood==Mood::Disconnected;
    bool listen=mood==Mood::Listening,think=mood==Mood::Processing,err=mood==Mood::Error;
    int look=think?2:((ms/2500)%3==1?-1:0);
    for(int i=0;i<2;i++){
        int u=x+i*spacing+look,v=y-(think?2:0);
        if(err){line(u,v,u+6,v+6,2,glowColor);line(u+6,v,u,v+6,2,glowColor);}
        else if(blink)box(u,v+5,7,2,eye);
        else{box(u,v,7,listen?12:9,eye);box(u+1,v+1,2,3,white);}
    }
}
void moodMarks(int ms,Mood mood,int y){
    C c=mood==Mood::Error?0xff657e:0x74eddd;
    if(mood==Mood::Processing)for(int i=0;i<3;i++)box(245+i*5,y-(ms/170%3==i?3:0),3,3,0xd7b9ff);
    if(mood==Mood::Speaking||mood==Mood::Listening)
        for(int i=0;i<3;i++){int h=4+int(4*(1+sinf(ms*.013f+i)));box(247+i*5,y+20-h/2,2,h,c);}
    if(mood==Mood::Disconnected||mood==Mood::Error)pill(246,111,6,6,3,mood==Mood::Error?0xff779d:0xaaa0b8);
}
void robot(int ms,Mood mood){
    int bob=int(sinf(ms*.003f)*1.5f), y=44+bob;
    C steel=0xa6b3c9,whiteMetal=0xe6edf5,shade=0x53677f,indigo=0x273454;
    C light=mood==Mood::Error?0xff657e:mood==Mood::Disconnected?0xa4adc1:0x79eddf;
    pill(161,119,82,6,3,0x241633);
    block(174,108,18,13,7,shade,steel,0x35475f);
    block(205,108,18,13,7,shade,steel,0x35475f);
    block(175,86,47,30,8,steel,whiteMetal,shade);
    block(163,89+(ms/180%2&&mood==Mood::Speaking?2:0),11,25,5,0x7488a3,steel,shade);
    block(226,87,11,25,5,0x7488a3,steel,shade);
    box(185,95,24,14,indigo);box(188,98,18,8,0x18273e);
    box(190,101,14,2,light);box(194,104,4,2,0xc1fcf0);
    block(169,y+17,63,42,12,0xd6e1ec,0xf5faff,0x647992);
    block(160,y+26,10,22,6,0x65778f,0xb3c3d8,0x394760);
    block(232,y+25,9,23,5,0x53667d,0x9aacc5,0x2e4057);
    box(164,y+30,3,12,light);box(235,y+30,3,12,light);
    pill(174,y+21,53,32,7,0x19253c);
    pill(176,y+23,49,28,6,0x0a1325);
    line(179,y+26,185,y+23,1,0x4e7186);
    expressions(185,y+30,ms,mood,light,light,23);
    int mouth=mood==Mood::Speaking?3+(ms/130%3):2;
    box(196,y+43,10,mouth,light);
    block(197,y+12,4,7,2,steel,whiteMetal,shade);
    block(195,y+9,9,5,3,light,0xe4fff8,0x3f9c9a);
    moodMarks(ms,mood,y+12);
}
void duck(int ms,Mood mood){
    int y=43+int(1.5f*sinf(ms*.003f));int wing=mood==Mood::Speaking?ms/170%2*3:0;
    const C gold=0xf5bc35,light=0xffdf72,shade=0xb77723,beak=0xe98037;
    pill(160,119,86,6,3,0x281b36);
    block(173,109,20,12,8,beak,0xffb250,0xb34d20);
    block(207,109,20,12,8,beak,0xffb250,0xb34d20);
    poly({{224,92},{246,81},{253,88},{242,104},{224,110}},shade);
    block(169,85,60,31,10,gold,light,shade);
    poly({{177,91},{208,93},{198,109},{179,111},{173,100}},0xe19d2b);
    poly({{180,92},{204,95-wing},{194,104},{179,105}},light);
    block(167,y+4,58,52,17,gold,0xffe79a,shade);
    // Feather steps make the top silhouette recognisably duck-like.
    poly({{178,y-1},{184,y-11},{191,y-5},{199,y-12},{204,y-4},{215,y-5},{211,y+5}},gold);
    box(181,y+11,25,3,0xffe79a);box(173,y+18,2,19,0xffd45d);
    expressions(180,y+21,ms,mood,0x442b26,0x733630,26);
    box(176,y+34,6,3,0xeb9551);box(211,y+34,6,3,0xeb9551);
    block(182,y+39,36,mood==Mood::Speaking?10+(ms/130%2)*4:10,8,beak,0xffb455,0xb95a25);
    box(185,y+46,30,2,0x9d4922);box(191,y+42,20,2,0xffce7e);
    moodMarks(ms,mood,y+4);
}
void cat(int ms,Mood mood){
    int y=47+int(1.4f*sinf(ms*.003f));int tail=int(sinf(ms*.005f)*3);
    const C fur=0x8997af,light=0xc6d0e0,shade=0x515f7c,dark=0x293952;
    pill(159,119,86,6,3,0x281b36);
    // Bent tail, independent of the head and body.
    poly({{222,107},{239,104},{247,94-tail},{247,80-tail},{254,78-tail},{255,97-tail},{246,111},{225,116}},shade);
    box(248,81-tail,5,8,light);
    block(171,86,55,31,11,fur,light,shade);
    block(172,107,21,14,5,light,0xe4edf4,shade);
    block(207,107,21,14,5,light,0xe4edf4,shade);
    poly({{166,y+12},{165,y-15},{185,y-1},{192,y+12}},shade);
    poly({{205,y+10},{226,y-15},{234,y+7},{224,y+17}},shade);
    poly({{170,y+3},{170,y-9},{183,y+2}},0xe8a3a8);
    poly({{215,y+2},{224,y-8},{228,y+4}},0xe8a3a8);
    block(164,y+7,67,42,13,fur,light,shade);
    box(187,y+9,4,10,dark);box(197,y+9,4,8,dark);box(207,y+9,4,10,dark);
    expressions(178,y+21,ms,mood,0x193343,0x4a5975,29);
    box(178,y+24,7,1,0x7be4c8);box(207,y+24,7,1,0x7be4c8);
    pill(182,y+33,26,13,5,0xe0e3e7);
    box(192,y+34,7,3,0xb97083);box(195,y+37,1,3,dark);
    if(mood==Mood::Speaking)pill(192,y+41,8,3+(ms/140%2)*3,2,dark);
    else{line(195,y+39,191,y+41,1,dark);line(195,y+39,199,y+41,1,dark);}
    for(int i=0;i<2;i++){line(179,y+37+i*4,168,y+34+i*6,1,light);line(212,y+37+i*4,223,y+34+i*6,1,light);}
    moodMarks(ms,mood,y+4);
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
void headCap(int x,int y,int width,int depth,int rise) {
    // A small continuous cap joins both sides, rather than a detached diagonal strip.
    UV top{8,0,8,8,40,0};
    for(int j=0;j<rise;j++)for(int i=0;i<width+(j>0?1:0);i++){
        int dx=(rise-j)*depth/rise;
        dot(x+i+dx,y-rise+j,mix(skinPixel(top,std::min(7,i*8/width),(rise-j-1)*8/rise),0x181124,20));
    }
}
void blockAvatar(int ms,Mood mood) {
    const bool modern=textureHeight==64;
    const int aw=skinny&&modern?3:4;
    const bool listening=mood==Mood::Listening,speaking=mood==Mood::Speaking;
    const bool thinking=mood==Mood::Processing;
    const int phase=(ms/240)%4;
    const int turn=thinking?3:(phase==0?-1:phase==2?1:0);
    const int bob=speaking?(ms/150%2):listening?1:phase==1?1:0;
    const int foot=119,headH=58,torsoH=18,legH=12;
    const int bodyY=foot-torsoH-legH,headY=bodyY-headH-bob;
    const int frontW=56+turn,sideW=29-turn,headX=200-(frontW+sideW)/2;
    const int bx=headX+15,bodyW=36,bodyDepth=14;
    const int armW=aw==3?12:14,armDepth=14;
    const int swing=listening?-3:speaking?(ms/160%2?3:-3):0;
    // A contact shadow stays on the desk while head and arms move.
    pill(160,118,80,6,3,0x211331);
    // Legs and trousers occupy only the lower twelve pixels of the silhouette.
    face({4,20,4,12,modern?4:-1,36},bx,foot-legH,bodyW/2,legH);
    face({modern?20:4,modern?52:20,4,12,modern?4:-1,52,!modern},bx+bodyW/2,foot-legH,bodyW/2,legH,9);
    face({modern?24:8,modern?52:20,4,12,modern?8:-1,52,!modern},bx+bodyW,foot-legH,bodyDepth,legH,49,2);
    // Arms, shirt and sleeve overlays follow the same compact projection.
    face({44,20,aw,12,modern?44:-1,36},bx-armW,bodyY,armW,torsoH,8,0,-swing);
    face({20,20,8,12,modern?20:-1,36},bx,bodyY,bodyW,torsoH);
    face({28,20,4,12,modern?28:-1,36},bx+bodyW,bodyY,bodyDepth,torsoH,45,2);
    face({modern?36:44,modern?52:20,aw,12,modern?52:-1,52,!modern},bx+bodyW,bodyY+2,armW,torsoH-2,0,0,swing);
    face({modern?36+aw:44+aw,modern?52:20,4,12,modern?52+aw:-1,52,!modern},
         bx+bodyW+armW,bodyY+2,armDepth,torsoH-2,52,2,swing);
    // Large face, broad side, short body. Keep the front and side flush, with a tiny cap.
    constexpr int rise=3;
    headCap(headX,headY,frontW,sideW,rise);
    face({16,8,8,8,48,8},headX+frontW,headY,sideW,headH,52,rise);
    face({8,8,8,8,40,8},headX,headY,frontW,headH);
    // Neck overlap prevents a one-pixel gap during breathing.
    if(bob) face({20,20,8,12,modern?20:-1,36},bx,bodyY-bob,bodyW,bob);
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
void live(uint32_t t, Mood state) {
    int ms = t % 120000;
    for (int y = 0; y < 132; y++)
        memcpy(work + y * W + 105, base + y * W + 105, 165 * 2);
    for (int k = 0; k < 2; k++)
        for (int i = 0; i < 9; i++) {
            int u = ms / 160 % 10;
            dot(115 + k * 6 + int(1.7 * sinf((i + u) * .7f)), 103 - i - u / 3, 0xd9b3ef);
        }
    assistant(ms, state);
    expand(105, 0, 270, 132);
}
} // namespace
void setTheme(int theme){requestedTheme=theme;}
void setCharacter(int selected) {
#ifndef ARDUINO
    character = selected==3&&!textureHeight?0:std::clamp(selected, 0, textureHeight ? 3 : 2);
#else
    character = std::clamp(selected, 0, 2);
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
    if(roomTheme!=requestedTheme){
        room();roomTheme=requestedTheme;
        if(roomTheme)for(int i=0;i<W*H;i++){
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
    static Pixel face[64 * 54];
    static lv_image_dsc_t small{};
    if (!work && !render(ms, state, 0, 0, false))
        return nullptr;
    small.header.magic = LV_IMAGE_HEADER_MAGIC;
    small.header.cf = LV_COLOR_FORMAT_RGB565;
    small.header.w = 64;
    small.header.h = 54;
    small.header.stride = 128;
    small.data = (const uint8_t*)face;
    small.data_size = sizeof(face);
    box(136,12,128,112,UI::themeColor(0x0d0918));
    assistant(ms % 120000, state);
    for (int y = 0; y < 54; y++)
        for (int x = 0; x < 64; x++) {
            int j = y * 2 + 12;
            face[y * 64 + x] = (character != 3 && (j >= 110 || (j >= 86 && (x < 10 || x > 54))))
                                  ? rgb(0x0d0918) : work[j * W + 136 + 2 * x];
        }
    return &small;
}
const lv_image_dsc_t* portrait(int selected) {
#ifndef ARDUINO
    selected=std::clamp(selected,0,textureHeight?3:2);
#else
    selected=std::clamp(selected,0,2);
#endif
    static Pixel* faces[4]{};
    static lv_image_dsc_t cards[4]{};
    if(!work&&!render(900,Mood::Idle,0,0,false))return nullptr;
    if(!faces[selected]){
#ifdef ARDUINO
        faces[selected]=(Pixel*)ps_malloc(128*112*sizeof(Pixel));
#else
        faces[selected]=(Pixel*)malloc(128*112*sizeof(Pixel));
#endif
        if(!faces[selected])return nullptr;
    }
    int old=character;character=selected;
    box(136,12,128,112,UI::themeColor(0x0d0918));assistant(900,Mood::Idle);character=old;
    for(int y=0;y<112;y++)memcpy(faces[selected]+y*128,work+(y+12)*W+136,128*sizeof(Pixel));
    auto& card=cards[selected];card.header.magic=LV_IMAGE_HEADER_MAGIC;
    card.header.cf=LV_COLOR_FORMAT_RGB565;card.header.w=128;card.header.h=112;card.header.stride=256;
    card.data=reinterpret_cast<const uint8_t*>(faces[selected]);card.data_size=128*112*2;
    lv_image_cache_drop(&card);
    return &card;
}
void animate(lv_obj_t* view, uint32_t ms, Mood state) {
    if (!screen || !view)
        return;
    live(ms, state);
    lv_area_t area;
    lv_obj_get_coords(view, &area);
    area.x2 = area.x1 + 539;
    area.x1 += 210;
    area.y2 = area.y1 + 263;
    lv_obj_invalidate_area(view, &area);
}
} // namespace Scene



