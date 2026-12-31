// BOER Buddy Build35 renderer matrix.  All captures use Scene's public API and
// the real LVGL software display.  Expected texture pixels use an independent
// RGB565/alpha oracle, not a second call to the renderer's internal texel code.
#include "scene.hpp"
#include "widgets.hpp"
#include "presence.hpp"
#include <lvgl.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <tuple>
#include <vector>
using Pixel=uint16_t;
using Image=std::vector<Pixel>;
using Pose=Presence::Pose;
constexpr int W=800,H=280,DW=800,DH=480;
const std::array<int,11> characters={0,1,2,4,5,6,7,8,9,10,11};
const std::array<const char*,12> names={"robot","duck","cat","custom","fox","frog","bear","owl","bunny","penguin","panda","turtle"};
const std::array<const char*,6> moodNames={"idle","listening","processing","speaking","disconnected","error"};
const std::array<const char*,7> poseNames={"rest","curious","drowsy","focus","music","welcome","celebrate"};
static std::array<Pixel,DW*DH> screenPixels{};
alignas(64) static std::array<Pixel,DW*32> drawBuf{};
static lv_obj_t* view=nullptr;
static lv_display_t* disp=nullptr;
static std::ofstream csv;
static std::filesystem::path root;
static int cases=0,passed=0,failed=0;
static std::map<std::string,std::array<int,2>> groupStats;
static std::set<std::string> keys;
static std::vector<std::string> failures;
static uint64_t asserts=0;

std::string quote(const std::string& x) {std::string s="\"";for(char c:x){if(c=='"')s+='"';s+=c;}return s+"\"";}
uint64_t hash(const Pixel* px,size_t n){uint64_t h=1469598103934665603ull;for(size_t i=0;i<n;i++){h^=px[i];h*=1099511628211ull;}return h;}
uint64_t hash(const Image& im){return hash(im.data(),im.size());}
uint32_t prng(uint32_t x){x^=x>>16;x*=0x7feb352d;x^=x>>15;x*=0x846ca68b;x^=x>>16;return x;}
template <typename T>std::string val(T n){return std::to_string(n);}
struct Case{
    std::string group,id,detail;
    int checks=0,errors=0;
    uint64_t h=0;
    std::chrono::steady_clock::time_point started=std::chrono::steady_clock::now();
    Case(std::string g,std::string i):group(std::move(g)),id(std::move(i)){if(!keys.insert(group+"/"+id).second){std::cerr<<"Duplicate case: "<<group<<"/"<<id<<std::endl;std::exit(3);}}
    void require(bool ok,const std::string& why){++checks;++asserts;if(!ok){++errors;if(detail.size()<1200)detail+=(detail.empty()?"":" | ")+why;}}
    ~Case(){
        cases++;groupStats[group][0]++;
        if(errors){failed++;failures.push_back(group+"/"+id+": "+detail);}else {passed++;groupStats[group][1]++;}
        const double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-started).count();
        csv<<quote(group)<<","<<quote(id)<<","<<(errors?"FAIL":"PASS")<<","<<checks<<","<<errors<<","<<std::hex<<h<<std::dec<<","<<std::fixed<<std::setprecision(3)<<ms<<","<<quote(detail)<<"\n";
        if(cases%250==0){csv.flush();std::cout<<"Progress: "<<cases<<" cases, "<<failed<<" failures\n";}
    }
};
void ppm(const std::filesystem::path& path,const Image& pixels,int x=0,int y=0,int ww=W,int hh=H){
    std::ofstream o(path,std::ios::binary);o<<"P6\n"<<ww<<" "<<hh<<"\n255\n";
    for(int yy=y;yy<y+hh;yy++)for(int xx=x;xx<x+ww;xx++){
        const Pixel p=pixels[yy*W+xx];
        o.put((p>>11&31)*255/31);o.put((p>>5&63)*255/63);o.put((p&31)*255/31);
    }
}
void ppmSmall(const std::filesystem::path& path,const Image& pixels,int ww,int hh){
    std::ofstream o(path,std::ios::binary);o<<"P6\n"<<ww<<" "<<hh<<"\n255\n";
    for(Pixel p:pixels){o.put((p>>11&31)*255/31);o.put((p>>5&63)*255/63);o.put((p&31)*255/31);}
}
bool descOkay(const lv_image_dsc_t* d,int w,int h){
    return d&&d->data&&d->header.magic==LV_IMAGE_HEADER_MAGIC&&d->header.cf==LV_COLOR_FORMAT_RGB565&&
           d->header.w==w&&d->header.h==h&&d->header.stride==w*2&&d->data_size==unsigned(w*h*2);
}
Image readImage(const lv_image_dsc_t* d,int w,int h,Case& c){
    bool ok=descOkay(d,w,h);c.require(ok,"image descriptor, geometry, stride, RGB565 and size");
    if(!ok)return {};
    auto* px=reinterpret_cast<const Pixel*>(d->data);
    return {px,px+w*h};
}
struct Config{int room=0,weather=0,theme=0,character=0,hour=12,minute=34;bool clock=true;Pose pose=Pose::Rest;uint32_t age=0;DeskDecor::Options decor{};};
void apply(const Config& c){
    Scene::setRoomStyle(c.room);Scene::setDeskDecor(c.decor);Scene::setBackground(c.weather);UI::setTheme(c.theme);Scene::setTheme(c.theme);Scene::setCharacter(c.character);Scene::setPresence({c.pose,c.age});
}
Image render(const Config& c,uint32_t t,Mood m,Case& out){
    apply(c);return readImage(Scene::render(t,m,c.hour,c.minute,c.clock),W,H,out);
}
size_t diff(const Image& a,const Image& b,int x0=0,int y0=0,int x1=W,int y1=H){
    if(a.size()!=b.size()||a.size()!=W*H)return std::numeric_limits<size_t>::max();
    size_t n=0;for(int y=y0;y<y1;y++)for(int x=x0;x<x1;x++)n+=a[y*W+x]!=b[y*W+x];return n;
}
bool isDoubled(const Image& a){
    if(a.size()!=W*H)return false;
    for(int y=0;y<H;y+=2)for(int x=0;x<W;x+=2){const auto p=a[y*W+x];if(a[y*W+x+1]!=p||a[(y+1)*W+x]!=p||a[(y+1)*W+x+1]!=p)return false;}
    return true;
}
size_t uniqueColors(const Image& a){std::array<bool,65536> seen{};size_t count=0;for(Pixel p:a){if(!seen[p]){seen[p]=true;count++;}}return count;}
bool changedWithin(const Image& a,const Image& b,int x0,int y0,int x1,int y1){
    if(a.size()!=W*H||b.size()!=W*H)return false;
    for(int y=0;y<H;y++)for(int x=0;x<W;x++)if(a[y*W+x]!=b[y*W+x]&&(x<x0||x>=x1||y<y0||y>=y1))return false;
    return true;
}
bool sameHead(const Image& a,const Image& b){return diff(a,b,306,50,494,190)==0;}
bool moving(int mode,int hour){
    if(mode==0||mode==1)return false;
    if(mode==4||mode==5)return (hour>=5&&hour<7)||(hour>=17&&hour<20);
    return true;
}
int explicitMode(int mode,int hour){
    if(mode==2)return hour>=6&&hour<18?7:8;
    if(mode==6)return hour>=6&&hour<18?9:10;
    if(mode==11)return hour>=6&&hour<18?15:16;
    if(mode==12)return hour>=6&&hour<18?17:18;
    if(mode==14)return hour>=6&&hour<18?19:20;
    if(mode==4||mode==5)return hour>=5&&hour<7?13:hour>=7&&hour<17?1:hour>=17&&hour<20?3:0;
    return -1;
}
void flush(lv_display_t* d,const lv_area_t* a,uint8_t* bytes){
    const int w=a->x2-a->x1+1;
    for(int y=a->y1;y<=a->y2;y++){std::memcpy(screenPixels.data()+y*DW+a->x1,bytes,w*2);bytes+=w*2;}
    lv_display_flush_ready(d);
}
void lvSetup(){
    lv_init();
    disp=lv_display_create(DW,DH);lv_display_set_color_format(disp,LV_COLOR_FORMAT_RGB565);
    lv_display_set_buffers(disp,drawBuf.data(),nullptr,drawBuf.size()*sizeof(Pixel),LV_DISPLAY_RENDER_MODE_PARTIAL);
    lv_display_set_flush_cb(disp,flush);
    auto* screen=lv_screen_active();lv_obj_remove_style_all(screen);lv_obj_set_style_bg_color(screen,lv_color_hex(0x0d0918),0);lv_obj_set_style_bg_opa(screen,LV_OPA_COVER,0);
    view=lv_image_create(screen);lv_obj_remove_style_all(view);lv_obj_set_pos(view,0,56);
}
void setView(const lv_image_dsc_t* d){lv_image_set_src(view,d);lv_obj_update_layout(view);}
Image animate(uint32_t t,Mood m,const lv_image_dsc_t* d,Case& c){
    setView(d);Scene::animate(view,t,m);
    return readImage(d,W,H,c);
}
Pixel encode565(unsigned c){return Pixel(((c>>8)&0xf800)|((c>>5)&0x7e0)|((c>>3)&31));}
unsigned rgb(const uint8_t* p){return unsigned(p[0])<<16|unsigned(p[1])<<8|p[2];}
unsigned blend(unsigned a,unsigned b,int amount){
    unsigned out=0;for(int k:{0,8,16})out|=((((a>>k)&255)*(256-amount)+((b>>k)&255)*amount)>>8)<<k;return out;
}
Image framebufferSlice(int x,int y,int ww,int hh){
    Image out;out.reserve(ww*hh);for(int yy=y;yy<y+hh;yy++)out.insert(out.end(),screenPixels.begin()+yy*DW+x,screenPixels.begin()+yy*DW+x+ww);return out;
}

void sceneMatrix(){
    const std::array<int,12> hours={0,4,5,6,7,12,16,17,18,19,20,23};
    for(int room=0;room<5;room++)for(int mode=0;mode<21;mode++)for(int hi=0;hi<int(hours.size());hi++){
        const int hour=hours[hi],minute=(room*17+mode*19+hi*7)%60,theme=(room*5+mode*3+hi)%12,ci=(room*11+mode*7+hi)%11;
        uint32_t t=1000+room*271u+mode*313u+hi*137u,t2=t+1900;
        Mood m=Mood((room+mode+hi)%6);
        Config cfg{room,mode,theme,characters[ci],hour,minute,false,Pose::Rest,0};
        Case c("scene-clock-weather","room="+val(room)+"/mode="+val(mode)+"/hour="+val(hour)+"/minute="+val(minute)+"/theme="+val(theme)+"/char="+val(cfg.character)+"/mood="+val(int(m)));
        auto noClock=render(cfg,t,m,c);cfg.clock=true;auto withClock=render(cfg,t,m,c);c.h=hash(withClock);
        c.require(noClock.size()==W*H&&withClock.size()==W*H&&uniqueColors(withClock)>80,"real scene has broad color range");
        c.require(isDoubled(withClock),"native pixel-art stays exact 2x nearest-neighbor");
        auto delta=diff(noClock,withClock);
        c.require(delta>=500&&delta<=13000&&changedWithin(noClock,withClock,30,42,208,102),"clock overlays only outlined digit rectangle");
        const auto* descriptor=Scene::render(t,m,cfg.hour,cfg.minute,cfg.clock);
        auto partial=animate(t2,m,descriptor,c);
        auto full=render(cfg,t2,m,c);
        c.require(partial==full,"partial animation equals full native render at same timestamp");
        const bool wet=moving(mode,hour);
        c.require(changedWithin(withClock,full,wet?0:210,0,wet?682:540,264),"animation never writes outside its scene dirty rectangle");
        if(wet)c.require(diff(withClock,full,0,0,210,218)+diff(withClock,full,540,0,682,218)>0,"weather animates outside companion region");
        // Repaint a different scene to force cache changes; revisiting the exact
        // original room/clock/theme/time must recreate byte-identical output.
        Config alternate{(room+2)%5,(mode+7)%21,(theme+5)%12,characters[(ci+4)%11],(hour+9)%24,(minute+13)%60,false,Pose::Welcome,500};
        (void)render(alternate,t2+77,Mood::Speaking,c);
        auto repeat=render(cfg,t,m,c);c.require(repeat==withClock,"scene and theme cache rebuild deterministic");
        int force=explicitMode(mode,hour);
        if(force>=0){auto manual=cfg;manual.weather=force;c.require(render(manual,t,m,c)==withClock,"automatic sky matches explicit equivalent at boundary hour");}
        if(hour==12)ppm(root/"evidence"/("scene-r"+val(room)+"-w"+val(mode)+".ppm"),withClock);
    }
}

void companionMatrix(){
    const std::array<uint32_t,2> times={1273,2887};
    for(auto ch:characters)for(int mood=0;mood<6;mood++)for(int pi=0;pi<7;pi++)for(int ti=0;ti<2;ti++){
        uint32_t t=times[ti]+unsigned(ch)*19,age=ti?1510:615;
        Config cfg{(ch+pi)%5,(mood+ti+pi+ch)%15,(pi+ch)%12,ch,(pi*3+ti+ch)%24,(ch*5+pi)%60,false,Pose(pi),age};
        Mood m=Mood(mood);
        Case c("companion-animation","char="+val(ch)+"/mood="+val(mood)+"/pose="+val(pi)+"/phase="+val(ti)+"/age="+val(age));
        auto a=render(cfg,t,m,c);c.h=hash(a);
        c.require(uniqueColors(a)>80&&isDoubled(a),"native artwork has coherent 2x pixels");
        // All non-idle moods override presentation-only presence exactly.
        if(mood!=0&&pi!=0){auto rest=cfg;rest.pose=Pose::Rest;rest.age=0;c.require(render(rest,t,m,c)==a,"real mood overrides idle pose (no false interaction)");}
        if(mood==0&&pi!=0){auto rest=cfg;rest.pose=Pose::Rest;rest.age=0;c.require(render(rest,t,m,c)!=a,"presence pose yields visible change");}
        apply(cfg);
        auto mini=readImage(Scene::avatar(t,m),64,66,c);
        c.require(uniqueColors(mini)>=8,"conversation avatar contains intentional multicolor art");
        if(mini.size()==64*66){
            auto matte=encode565(UI::themeColor(0x0d0918));size_t occupied=0;
            for(auto px:mini)occupied+=px!=matte;
            c.require(occupied>=600&&occupied<=3600,"avatar has finite, visible silhouette");
            c.require(mini.front()==matte&&mini[63]==matte&&mini[65*64]==matte&&mini.back()==matte,"avatar corners remain clear, no edge clipping");
        }
        // Portrait uses stable independent storage and resets presentation
        // without modifying the live mood/character registration.
        auto card=Scene::portrait(ch),other=Scene::portrait(characters[(ch+5)%11]);
        auto portrait=readImage(card,128,132,c);
        c.require(other&&card&&other->data!=card->data,"portrait buffers distinct by character");
        c.require(uniqueColors(portrait)>=8,"portrait contains intentional multicolor art");
        if(portrait.size()==128*132){
            auto matte=encode565(UI::themeColor(0x0d0918));size_t occupied=0;
            for(auto px:portrait)occupied+=px!=matte;
            c.require(occupied>=2200&&occupied<=14000,"portrait contains a visible bounded silhouette");
            c.require(portrait.front()==matte&&portrait[127]==matte&&portrait[131*128]==matte&&portrait.back()==matte,"portrait corners remain clear");
        }
        auto after=render(cfg,t,m,c);c.require(after==a,"portrait/mini preview does not mutate the live render");
        if(ti==0&&mood==0)ppm(root/"evidence"/("companion-"+val(ch)+"-pose"+val(pi)+".ppm"),a,272,4,256,264);
        if(ti==0&&pi==0)ppmSmall(root/"evidence"/("avatar-"+val(ch)+"-mood"+val(mood)+".ppm"),mini,64,66);
    }
}

std::vector<uint8_t> makeTexture(int seed,int height){
    std::vector<uint8_t> out(64*height*4);
    constexpr std::array<uint8_t,9> alpha={0,1,17,64,127,128,190,254,255};
    for(int y=0;y<height;y++)for(int x=0;x<64;x++){
        uint32_t h=prng(seed*0x9e3779b9u+unsigned(y*64+x)*0x85ebca6bu+1);
        auto* p=out.data()+(y*64+x)*4;
        p[0]=h>>24;p[1]=h>>16;p[2]=h>>8;
        p[3]=alpha[h%alpha.size()];
    }
    return out;
}
std::vector<uint8_t> scaled(const std::vector<uint8_t>& in,int height,int scale){
    int w=64*scale,h=height*scale;std::vector<uint8_t> out(w*h*4);
    // Nearest normalization intentionally picks the top-left pixel of each
    // source block. Other pixels differ so accidental interpolation is caught.
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        auto* p=out.data()+(y*w+x)*4;auto* q=in.data()+4*((y/scale)*64+x/scale);
        std::copy_n(q,4,p);
        if(x%scale||y%scale){p[0]^=0x55;p[1]^=0x7a;p[2]^=0x29;p[3]^=0xAA;}
    }
    return out;
}
struct FaceUV{int u,v,w,h,ou=-1,ov=-1;bool mirror=false;};
Pixel oracle(const std::vector<uint8_t>& pixels,int height,const FaceUV& f,int x,int y,int shade=0){
    int tx=f.mirror?f.w-1-x:x;
    const auto* q=pixels.data()+4*((f.v+y)*64+f.u+tx);
    unsigned c=q[3]?rgb(q):0x473950;
    if(f.ou>=0&&f.ov>=0&&f.ov+y<height){
        const auto* o=pixels.data()+4*((f.ov+y)*64+f.ou+tx);
        if(o[3]==255)c=rgb(o);else if(o[3])c=blend(c,rgb(o),(o[3]*256+127)/255);
    }
    if(shade)c=blend(c,0x1b1629,shade);
    return encode565(c);
}
bool checkRect(const Image& f,const std::vector<uint8_t>& skin,int height,const FaceUV& uv,int x,int y,int w,int h,int shade=0){
    if(f.size()!=W*H)return false;
    // Check every target pixel, not just selected colors: detects all seams,
    // unwanted filtering, mirror direction and transparent-overlay mistakes.
    for(int yy=0;yy<h;yy++)for(int xx=0;xx<w;xx++){
        Pixel expected=oracle(skin,height,uv,xx*uv.w/w,yy*uv.h/h,shade);
        if(f[(y+yy)*W+x+xx]!=expected)return false;
    }
    return true;
}
void skinOracle(Case& c,const Image& f,const std::vector<uint8_t>& skin,int height,bool slim,uint32_t t,Mood mood){
    const bool modern=height==64,s=modern&&slim;int aw=s?3:4,sw=s?10:13;
    int bodyX=153+(62-(34+2*sw))/2+3,chest=bodyX+sw,right=chest+34,edge=right+sw;
    bool animated=mood==Mood::Speaking||mood==Mood::Processing;
    uint32_t ms=t%120000u;int move=animated?((ms/190)%3==1?2:0):mood==Mood::Listening?1:0;
    int lh=animated&&(ms/190)%2?move:0,rh=animated&&!(ms/190%2)?move:mood==Mood::Listening?1:0;
    c.require(checkRect(f,skin,height,{8,8,8,8,40,8},306,50,124,140),"exact front face nearest pixels with composited alpha");
    c.require(checkRect(f,skin,height,{16,8,8,8,48,8},430,50,64,140,54),"exact shaded side UV with alpha");
    // Shoulder plates overlap the head by four output pixels. Compare only
    // their exposed body area, using the full destination rectangle's y origin.
    auto body=[&](FaceUV uv,int xx,int ww,int lift,int shade){
        int h=(19+2-lift)*2,y=186,x=xx*2,w=ww*2;
        if(f.size()!=W*H)return false;
        for(int yy=4;yy<h;yy++)for(int dx=0;dx<w;dx++){
            if(f[(y+yy)*W+x+dx]!=oracle(skin,height,uv,dx*uv.w/w,yy*uv.h/h,shade))return false;
        }
        return true;
    };
    c.require(body({44,20,aw,12,modern?44:-1,36},bodyX,sw,lh,0),"left screen sleeve owns correct independent texture");
    c.require(body({20,20,8,12,modern?20:-1,36},chest,34,0,0),"compressed torso uses chest/jacket alpha");
    c.require(body({modern?36:44,modern?52:20,aw,12,modern?52:-1,52,!modern},right,sw,rh,0),"right screen sleeve handles modern/slim/legacy mirror");
    c.require(body({modern?36+aw:40,modern?52:20,4,12,modern?52+aw:-1,52,!modern},edge,26,rh,54),"right body plane stays flush and shaded");
    c.require(checkRect(f,skin,height,{4,20,4,12,modern?4:-1,36},chest*2,228,34,16),"left compressed trouser and boot texture");
    c.require(checkRect(f,skin,height,{modern?20:4,modern?52:20,4,12,modern?4:-1,52,!modern},(chest+17)*2,228,34,16),"right compressed trouser preserves independent or mirrored texture");
    c.require(checkRect(f,skin,height,{modern?24:0,modern?52:20,4,12,modern?8:-1,52,!modern},(chest+34)*2,228,34,16,56),"side boots shaded and joined without gap");
}
void skinMatrix(){
    // 8 independent texel patterns, all 16 accepted scales, legacy & modern,
    // and Classic/Slim selection: 512 real imports with whole-face UV oracles.
    for(int seed=1;seed<=8;seed++)for(int height:{32,64})for(int scale=1;scale<=16;scale++)for(int thin=0;thin<2;thin++){
        int width=64*scale;
        Case c("skin-import-uv","pattern="+val(seed)+"/width="+val(width)+"/height="+val(height*scale)+"/slim="+val(thin));
        auto raw=makeTexture(seed,height),input=scaled(raw,height,scale);
        c.require(Scene::setSkin(input.data(),width,height*scale),"valid RGBA Java atlas imported");
        c.require(Scene::hasSkin()&&Scene::skinHeight()==height,"normalized canonical dimensions");
        c.require(Scene::skinData()&&std::memcmp(Scene::skinData(),raw.data(),raw.size())==0,"byte-for-byte normalized skin");
        if(height==32)c.require(std::all_of(Scene::skinData()+64*32*4,Scene::skinData()+64*64*4,[](uint8_t p){return p==0;}),"legacy lower texture cleared, no stale overlay");
        Scene::setSlim(thin);
        Mood mood=Mood((seed+scale+thin+height)%6);
        uint32_t t=211+seed*190u+scale*71u+thin*390u;
        Config cfg{(seed+scale)%5,(seed+height+scale)%15,(seed+thin)%12,3,(seed+scale)%24,seed*3,true,Pose::Rest,0};
        auto frame=render(cfg,t,mood,c);c.h=hash(frame);skinOracle(c,frame,raw,height,thin,t,mood);
        auto other=render(cfg,t+510,Mood::Speaking,c);c.require(sameHead(frame,other),"large imported head stays registered through animation");
        if(seed<=2&&scale==1)ppm(root/"evidence"/("skin-"+val(seed)+"-h"+val(height)+"-slim"+val(thin)+".ppm"),frame,272,4,256,264);
    }
    // Every invalid input must leave a prior valid skin untouched.
    auto seed=makeTexture(12,64);
    const std::array<std::pair<int,int>,24> bad={
        std::pair{0,0},{1,1},{63,64},{65,64},{127,64},{129,64},{1023,512},{1025,512},
        {64,16},{64,31},{64,33},{64,63},{64,65},{128,32},{128,63},{128,65},{128,127},{64,-1},
        {-64,32},{64,0},{1024,513},{1024,1025},{std::numeric_limits<int>::max(),64},{64,std::numeric_limits<int>::max()}
    };
    for(int i=0;i<int(bad.size());i++){
        Scene::setSkin(seed.data(),64,64);Scene::setSlim(false);
        Case c("skin-reject","width="+val(bad[i].first)+"/height="+val(bad[i].second));
        c.require(!Scene::setSkin(seed.data(),bad[i].first,bad[i].second),"malformed dimensions rejected before reading input");
        c.require(Scene::skinHeight()==64&&std::memcmp(Scene::skinData(),seed.data(),seed.size())==0,"failed import preserves previous atlas");
        Config cfg{0,1,0,3,12,0,false,Pose::Rest,0};
        auto frame=render(cfg,900,Mood::Idle,c);c.h=hash(frame);skinOracle(c,frame,seed,64,false,900,Mood::Idle);
    }
    for(int height:{32,64}){
        Case c("skin-reject","null-height="+val(height));
        Scene::setSkin(seed.data(),64,64);
        c.require(!Scene::setSkin(nullptr,64,height),"null input rejects");
        c.require(Scene::skinHeight()==64&&std::memcmp(Scene::skinData(),seed.data(),seed.size())==0,"null input preserves prior skin");
    }
    // Public API's own read-only pointer is a legitimate same-atlas source.
    for(int height:{32,64}){
        auto original=makeTexture(17,height);Scene::setSkin(original.data(),64,height);
        Case c("skin-lifecycle","self-reimport-height="+val(height));
        const uint8_t* same=Scene::skinData();
        c.require(Scene::setSkin(same,64,height),"self-reimport accepted");
        c.require(std::memcmp(Scene::skinData(),original.data(),original.size())==0,"self-reimport must preserve exact texture instead of clearing in-place");
    }
    for(int height:{32,64}){
        auto original=makeTexture(18,height);Scene::setSkin(original.data(),64,height);
        Case c("skin-lifecycle","self-reimport-shape-mismatch-height="+val(height));
        const uint8_t* same=Scene::skinData();
        // The canonical pointer is bounded to 64*64 RGBA. A caller cannot
        // reinterpret it as another width or crop it while clearing the source.
        c.require(!Scene::setSkin(same,128,height*2),"expanded self-alias shape rejected before reading beyond storage");
        c.require(!Scene::setSkin(same,64,height==64?32:64),"cross-height self-alias rejected");
        c.require(Scene::skinHeight()==height&&std::memcmp(Scene::skinData(),original.data(),original.size())==0,"rejected self-alias leaves texture unchanged");
    }
    Scene::clearSkin();
    {
        Case c("skin-lifecycle","clear-fallback-character-and-portrait");
        c.require(!Scene::hasSkin()&&Scene::skinHeight()==0,"clear resets active state");
        Config cfg{0,1,0,3,12,0,false,Pose::Rest,0},robot=cfg;robot.character=0;
        auto a=render(cfg,900,Mood::Idle,c),b=render(robot,900,Mood::Idle,c);c.require(a==b,"custom skin without asset falls back to robot");
        auto* aCard=Scene::portrait(3);auto* bCard=Scene::portrait(0);
        c.require(aCard&&bCard&&aCard->data==bCard->data,"missing custom portrait resolves to robot");
    }
}
void geometryMatrix(){
    // Exercise actual LVGL's RGB565 flush geometry at 4 x offsets, 3 y offsets,
    // all 11 companions and representative scenes. 160 cases, each checking
    // actual screen pixels vs source descriptor, and partial update after flush.
    struct Placement{int x,y;};
    const std::array<Placement,6> places={Placement{0,0},Placement{0,56},Placement{0,200},Placement{-24,56},Placement{24,56},Placement{0,-20}};
    for(auto ch:characters)for(const auto& pos:places)for(int mode:{1,7,10}){
        int room=(ch+mode)%5,theme=(ch+mode)%12;
        Config cfg{room,mode,theme,ch,(ch+mode)%24,34,true,Pose::Curious,800};
        uint32_t t=1000+ch*31+mode*57,t2=t+700;
        Case c("lvgl-display-geometry","char="+val(ch)+"/room="+val(room)+"/weather="+val(mode)+"/x="+val(pos.x)+"/y="+val(pos.y)+"/theme="+val(theme));
        apply(cfg);const auto* d=Scene::render(t,Mood::Idle,cfg.hour,cfg.minute,cfg.clock);
        auto expected=readImage(d,W,H,c);c.h=hash(expected);
        lv_obj_set_pos(view,pos.x,pos.y);setView(d);
        // Explicitly invalidate and force a genuine LVGL refresh/flush.
        lv_obj_invalidate(lv_screen_active());lv_refr_now(disp);
        auto matches=[&](const Image& src){
            if(src.size()!=W*H)return false;
            int x0=std::max(0,pos.x),x1=std::min(DW,pos.x+W),y0=std::max(0,pos.y),y1=std::min(DH,pos.y+H);
            for(int y=y0;y<y1;y++)for(int x=x0;x<x1;x++)
                if(screenPixels[y*DW+x]!=src[(y-pos.y)*W+x-pos.x])return false;
            return true;
        };
        c.require(matches(expected),"physical LVGL software flush matches clipped RGB565 descriptor");
        // The actual app reuses the same image descriptor and invalidates only
        // changed regions. A second refresh must visually equal full render.
        Scene::animate(view,t2,Mood::Listening);
        auto updated=readImage(d,W,H,c);lv_refr_now(disp);
        c.require(matches(updated),"incremental LVGL dirty-region refresh preserves exact scene");
        if(ch==0&&pos.x==0&&pos.y==56){Image screen(screenPixels.begin(),screenPixels.end());ppmSmall(root/"evidence"/("lvgl-screen-"+val(mode)+".ppm"),screen,DW,DH);}
    }
}
void themeMatrix(){
    for(int room=0;room<5;room++)for(int theme=0;theme<12;theme++)for(int mode:{0,1}){
        Config cfg{room,mode,theme,characters[(room+theme)%11],12,34,false,Pose::Rest,0};
        Case c("scene-theme","room="+val(room)+"/theme="+val(theme)+"/sky="+val(mode));
        auto reference=cfg;reference.theme=0;
        auto base=render(reference,1200,Mood::Idle,c),chosen=render(cfg,1200,Mood::Idle,c);c.h=hash(chosen);
        if(theme==0||mode==1)c.require(chosen==base,"daytime sky/furniture art stays faithful; default violet unchanged");
        else c.require(diff(base,chosen,0,0,210,280)+diff(base,chosen,540,0,800,280)>1800,"night theme transforms room palette beyond companion");
        auto card=readImage(Scene::portrait(cfg.character),128,132,c);
        c.require(card.size()==128*132&&card.front()==encode565(UI::themeColor(UI::bg)),"portrait matte matches current theme");
        c.require(render(cfg,1200,Mood::Idle,c)==chosen,"theme portrait preview leaves cached scene intact");
        if(room==0&&mode==0)ppm(root/"evidence"/("night-theme-"+val(theme)+".ppm"),chosen);
    }
}
void clockEdges(){
    const std::array<std::pair<int,int>,6> input={std::pair{-1,-1},{24,60},{-50,90},{99,-90},{std::numeric_limits<int>::min(),std::numeric_limits<int>::max()},{std::numeric_limits<int>::max(),std::numeric_limits<int>::min()}};
    for(int room:{0,4})for(int mode:{0,1,7,10,13})for(auto q:input){
        Case c("clock-invalid-boundary","room="+val(room)+"/weather="+val(mode)+"/hour="+val(q.first)+"/minute="+val(q.second));
        Config cfg{room,mode,0,0,q.first,q.second,true,Pose::Rest,0};
        auto actual=render(cfg,900,Mood::Idle,c);c.h=hash(actual);
        cfg.hour=std::clamp(q.first,0,23);cfg.minute=std::clamp(q.second,0,59);
        c.require(render(cfg,900,Mood::Idle,c)==actual,"clock digits clamp out-of-range fields without changing explicit atmosphere");
    }
}
void wrapMatrix(){
    const std::array<uint32_t,4> ts={0u,1u,0xffffffffu-1000u,0xffffffffu-1u};
    for(int room=0;room<5;room++)for(int mode:{7,8,9,10,12})for(auto t:ts){
        Case c("weather-time-wrap","room="+val(room)+"/weather="+val(mode)+"/timestamp="+val(t));
        Config cfg{room,mode,0,0,mode==8||mode==10?22:12,34,true,Pose::Music,1300};
        auto a=render(cfg,t,Mood::Idle,c);c.h=hash(a);
        c.require(isDoubled(a)&&uniqueColors(a)>80,"extreme timestamp renders intact native image");
        const auto* d=Scene::render(t,Mood::Idle,cfg.hour,cfg.minute,cfg.clock);
        auto incremental=animate(t+590u,Mood::Idle,d,c),full=render(cfg,t+590u,Mood::Idle,c);
        c.require(incremental==full&&changedWithin(a,full,0,0,682,264),"wraparound incremental weather remains inside dirty rectangle and matches full render");
    }
}
void poseEdges(){
    const std::array<uint32_t,3> ages={0u,3200u,0xffffffffu};
    for(auto ch:characters)for(int p=0;p<7;p++)for(uint32_t age:ages){
        Case c("presence-age-boundary","char="+val(ch)+"/pose="+val(p)+"/age="+val(age));
        Config cfg{(ch+p)%5,1,(p+ch)%12,ch,12,34,false,Pose(p),age};
        auto a=render(cfg,4294967295u,Mood::Idle,c);c.h=hash(a);
        c.require(isDoubled(a)&&uniqueColors(a)>80,"presence age rollover does not deform/off-grid native scene");
        auto mini=readImage(Scene::avatar(4294967295u,Mood::Idle),64,66,c);
        const Pixel matte=encode565(UI::themeColor(UI::bg));
        c.require(mini.size()==64*66&&mini.front()==matte&&mini[63]==matte&&mini.back()==matte&&mini[65*64]==matte,"presence extreme-age avatar remains within crop");
        auto next=render(cfg,0u,Mood::Idle,c);
        c.require(changedWithin(a,next,210,0,540,264),"animation rollover does not modify room artwork");
    }
}
void deskDecorMatrix(){
    // Every non-default choice must produce visible, bounded worktop art.
    for(int room=0;room<5;room++)for(int option=0;option<DeskDecor::Count;option++)
        for(int value=1;value<DeskDecor::sizes[option];value++){
            Config cfg;cfg.room=room;cfg.character=characters[room];cfg.hour=12;cfg.weather=1;
            if(option==DeskDecor::Lighting&&value==1){cfg.hour=22;cfg.weather=0;}
            Case c("desk-decor","room="+val(room)+"/choice="+val(option)+"/option="+val(value));
            auto original=render(cfg,1200,Mood::Idle,c);cfg.decor[option]=value;
            auto customized=render(cfg,1200,Mood::Idle,c);c.h=hash(customized);
            c.require(isDoubled(customized)&&diff(original,customized)>=12,"selection is visibly distinct at native 2x resolution");
            const int bounds[DeskDecor::Count][4]={{0,228,800,280},{0,100,264,280},{204,160,282,264},{510,158,710,262},{270,20,532,264}};
            auto& b=bounds[option];c.require(changedWithin(original,customized,b[0],b[1],b[2],b[3]),"selection changes only its intended scene region");
            auto changed=animate(2900,Mood::Idle,Scene::render(1200,Mood::Idle,cfg.hour,cfg.minute,cfg.clock),c);
            auto full=render(cfg,2900,Mood::Idle,c);
            c.require(changed==full,"incremental and full render agree for customized desk");
            Config defaults=cfg;defaults.decor={};
            c.require(render(defaults,1200,Mood::Idle,c)==original,"reset restores original art without stale cache");
            c.require(render(cfg,1200,Mood::Idle,c)==customized,"reapplying choice recreates identical art");
            if(room==0)ppm(root/"evidence"/("decor-"+val(option)+"-"+val(value)+".ppm"),customized);
        }
    // Multiple choices remain independent across weather/room/character changes.
    for(int room=0;room<5;room++){
        Config c0;c0.room=room;c0.weather=9;c0.character=characters[room];c0.hour=12;
        c0.decor={{1,2,1,1,2}};
        Case c("desk-decor","combined-snow-room="+val(room));
        auto image=render(c0,2200,Mood::Speaking,c);auto fromPartial=animate(3900,Mood::Speaking,Scene::render(2200,Mood::Speaking,12,34,true),c);
        c.require(fromPartial==render(c0,3900,Mood::Speaking,c),"snow and character animation preserve customization");
        c.require(isDoubled(image),"combined decor stays pixel-sharp");ppm(root/"evidence"/("decor-combined-room-"+val(room)+".ppm"),image);
    }
    Scene::setDeskDecor({});
}
void roomCreatorMatrix(){
    Config cfg;cfg.room=0;cfg.weather=9;cfg.clock=false;cfg.character=2;cfg.hour=12;
    for(int type=0;type<RoomEditor::types;type++)for(int color=0;color<RoomEditor::colors;color++)for(int size=0;size<3;size++){
        Case c("room-creator","type="+val(type)+"/color="+val(color)+"/size="+val(size));
        Scene::setCustomRoom(false,{});auto preset=render(cfg,1200,Mood::Idle,c);
        RoomEditor::Layout l;l.wall=color%6;l.floor=type%6;
        Scene::setCustomRoom(true,l);auto empty=render(cfg,1200,Mood::Idle,c);
        l.count=1;l.items[0]={type,65,110,color,size};
        Scene::setCustomRoom(true,l);auto custom=render(cfg,1200,Mood::Idle,c);c.h=hash(custom);
        c.require(isDoubled(custom)&&diff(empty,custom)>12,"every object/color/size creates distinct native art");
        auto partial=animate(2900,Mood::Idle,Scene::render(1200,Mood::Idle,cfg.hour,cfg.minute,cfg.clock),c);
        c.require(partial==render(cfg,2900,Mood::Idle,c),"incremental after custom room agrees with full render");
        l.items[0].x=330;Scene::setCustomRoom(true,l);auto moved=render(cfg,1200,Mood::Idle,c);
        c.require(diff(moved,custom)>12,"move updates pixels without stale cache");
        Scene::setCustomRoom(false,l);c.require(render(cfg,1200,Mood::Idle,c)==preset,"disabled creator reproduces original preset exactly");
        if(color==0&&size==1)ppm(root/"evidence"/("room-creator-"+val(type)+".ppm"),custom);
    }
    for(int i=0;i<RoomEditor::presetCount;i++){
        Case c("room-creator-preset",RoomEditor::presetNames[i]);
        auto l=RoomEditor::preset(i);
        Scene::setCustomRoom(true,l);auto custom=render(cfg,1200,Mood::Idle,c);c.h=hash(custom);
        c.require(isDoubled(custom)&&l.count>0,"editable preset renders");
        auto partial=animate(2900,Mood::Idle,Scene::render(1200,Mood::Idle,cfg.hour,cfg.minute,cfg.clock),c);
        c.require(partial==render(cfg,2900,Mood::Idle,c),"preset animation agrees with full render");
        ppm(root/"evidence"/("room-preset-"+val(i)+".ppm"),custom);
    }
    // Real LVGL descriptor and dirty region tests for native animated windows,
    // including a far-right low pane outside the old avatar-only bounds.
    for(int mode=1;mode<RoomEditor::weatherModes;mode++){
        Case c("room-window-weather",RoomEditor::weatherNames[mode]);
        RoomEditor::Layout l;l.count=2;l.items[0]={8,50,75,1,2};l.items[1]={8,350,138,5,2};
        Scene::setCustomRoom(true,l);auto still=render(cfg,1000,Mood::Idle,c);
        l.weather=mode;Scene::setCustomRoom(true,l);auto wet=render(cfg,1000,Mood::Idle,c);
        c.require(diff(still,wet,0,0,180,220)>0&&diff(still,wet,620,170,800,280)>0,"both windows show weather");
        auto next=animate(1700,Mood::Idle,Scene::render(1000,Mood::Idle,cfg.hour,cfg.minute,cfg.clock),c);
        c.require(next==render(cfg,1700,Mood::Idle,c),"window weather incremental equals full render");
        c.require(diff(wet,next,0,0,180,220)>0&&diff(wet,next,620,170,800,280)>0,"particles advance in both panes");
        c.require(diff(still,wet,0,0,800,280)==diff(still,wet,0,0,180,220)+diff(still,wet,620,170,800,280),"weather does not overwrite other room pixels");
        ppm(root/"evidence"/("room-window-weather-"+val(mode)+".ppm"),wet);
        l.weather=0;Scene::setCustomRoom(true,l);c.require(render(cfg,1000,Mood::Idle,c)==still,"switching off returns exact original room");
    }
    Case c("room-creator","decorated-studio");
    RoomEditor::Layout l;l.wall=4;l.floor=2;l.count=8;
    l.items[0]={8,75,55,1,2};l.items[1]={7,330,51,0,1};
    l.items[2]={3,350,138,7,2};l.items[3]={0,60,135,4,2};
    l.items[4]={9,205,138,1,2};l.items[5]={5,125,136,3,2};
    l.items[6]={1,281,136,1,2};l.items[7]={4,22,103,2,0};
    l=RoomEditor::sanitize(l);
    Scene::setCustomRoom(true,l);auto scene=render(cfg,1200,Mood::Idle,c);c.h=hash(scene);
    c.require(isDoubled(scene),"complete decorated studio renders");ppm(root/"evidence"/"room-creator-studio.ppm",scene);
    Scene::setCustomRoom(false,{});
}
int main(int argc,char** argv){
    root=argc>1?argv[1]:".";std::filesystem::create_directories(root/"evidence");
    csv.open(root/"renderer-results.csv");csv<<"group,case,status,assertions,failures,render_hash,ms,detail\n";
    lvSetup();Scene::clearSkin();
    std::string mode=argc>2?argv[2]:"all";
    if(mode=="all"||mode=="scene")sceneMatrix();
    if(mode=="all"||mode=="companion")companionMatrix();
    if(mode=="all"||mode=="skin")skinMatrix();
    if(mode=="all"||mode=="geometry")geometryMatrix();
    if(mode=="all"||mode=="decor")deskDecorMatrix();
    if(mode=="all"||mode=="room")roomCreatorMatrix();
    if(mode=="all"||mode=="edges"){themeMatrix();clockEdges();wrapMatrix();poseEdges();}
    csv.flush();
    std::ofstream report(root/"renderer-summary.txt");
    report<<"BOER Buddy isolated renderer QA\nDistinct cases: "<<cases<<"\nPassed: "<<passed<<"\nFailed: "<<failed<<"\nExecuted assertions: "<<asserts<<"\n";
    for(auto& [g,n]:groupStats)report<<g<<": "<<n[1]<<"/"<<n[0]<<" passed\n";
    for(auto& e:failures)report<<"FAIL "<<e<<"\n";
    std::cout<<"RENDERER MATRIX: "<<passed<<"/"<<cases<<" passed, "<<failed<<" failed, "<<asserts<<" assertions\n";
    for(auto& [g,n]:groupStats)std::cout<<g<<": "<<n[1]<<"/"<<n[0]<<"\n";
    for(size_t i=0;i<std::min<size_t>(failures.size(),15);i++)std::cout<<"FAIL "<<failures[i]<<"\n";
    return failed?2:0;
}
