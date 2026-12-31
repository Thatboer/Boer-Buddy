#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdlib>
namespace RoomEditor {
constexpr int slots=3, capacity=10, types=10, colors=8, surfaces=6, weatherModes=6;
constexpr const char* weatherNames[]={"Static","Rain","Snow","Fog","Storm","Clouds"};
constexpr const char* furniture[]={"Bed","Desktop PC","Chair","Bookshelf","Plant","Floor lamp","Speaker","Poster","Window","Rug"};
constexpr const char* palette[]={"Lavender","Ocean","Sage","Amber","Rose","Cream","Slate","Walnut"};
constexpr const char* walls[]={"Twilight","Cloud","Forest","Peach","Ocean","Graphite"};
constexpr const char* floors[]={"Oak","Slate","Birch","Walnut","Rose","Teal"};
struct Item {
    int type=0,x=0,y=0,color=0,size=1;
    bool operator==(const Item& o) const {return type==o.type&&x==o.x&&y==o.y&&color==o.color&&size==o.size;}
};
struct Layout {
    int wall=0,floor=0,count=0;
    std::array<Item,capacity> items{};
    int weather=0;
    bool operator==(const Layout& o) const {return wall==o.wall&&floor==o.floor&&count==o.count&&items==o.items&&weather==o.weather;}
    bool operator!=(const Layout& o) const {return !(*this==o);}
};
inline int span(const Item& o){return 24+o.size*8;}
inline int height(const Item& o){return 30+o.size*10;}
inline Item sanitize(Item o) {
    o.type=std::clamp(o.type,0,types-1);o.color=std::clamp(o.color,0,colors-1);o.size=std::clamp(o.size,0,2);
    o.x=std::clamp(o.x,span(o),399-span(o));o.y=std::clamp(o.y,height(o),138);
    return o;
}
inline Layout sanitize(Layout a) {
    a.wall=std::clamp(a.wall,0,surfaces-1);a.floor=std::clamp(a.floor,0,surfaces-1);a.count=std::clamp(a.count,0,capacity);a.weather=std::clamp(a.weather,0,weatherModes-1);
    for(int i=0;i<capacity;i++)a.items[i]=i<a.count?sanitize(a.items[i]):Item{};
    return a;
}
// Curated editable starting points: copy one layout; never modify another slot.
constexpr int presetCount=6;
constexpr const char* presetNames[]={"City - desk left","City - desk right","Woodland study","Neon gaming den","Coastal hideaway","Quiet reading nook"};
inline Layout preset(int index){
    static constexpr Layout layouts[]={
        {0,1,8,{{{8,105,68,1,2},{7,318,64,0,1},{9,88,138,6,2},{1,86,119,1,2},{2,125,136,6,1},{0,310,136,0,2},{5,355,116,5,0},{4,42,118,2,0}}}},
        {5,0,8,{{{8,305,68,1,2},{7,85,66,6,1},{9,302,138,7,2},{0,82,136,5,2},{1,318,119,6,2},{2,278,136,0,1},{5,43,117,3,0},{4,365,118,2,0}}}},
        {2,2,9,{{{8,94,68,2,2},{7,325,65,3,1},{9,93,138,2,2},{3,49,121,7,1},{1,113,119,7,1},{2,138,137,2,0},{0,310,135,5,2},{4,264,120,2,1},{5,359,118,3,1}}}},
        {0,1,9,{{{8,100,65,1,2},{7,320,65,4,2},{9,306,138,0,2},{1,306,118,0,2},{2,269,137,4,1},{6,353,116,1,1},{6,257,118,1,0},{0,86,135,6,2},{5,42,116,4,0}}}},
        {4,2,8,{{{8,92,67,1,2},{8,311,67,1,2},{9,314,138,1,2},{0,89,135,5,2},{4,138,118,2,0},{1,310,119,5,2},{2,263,136,1,1},{5,355,117,5,0}}}},
        {3,3,8,{{{7,103,65,3,1},{8,306,67,5,2},{9,88,138,4,2},{3,53,121,7,2},{2,112,133,4,2},{5,143,114,3,1},{0,306,135,5,2},{4,355,118,2,0}}}},
    };
    return sanitize(layouts[std::clamp(index,0,presetCount-1)]);
}

// Approximate each actual sprite's occupied bounds, rather than the
// conservative placement clamp shared by the serial schema. This prevents
// a tall lamp or thin plant from taking clicks far outside its artwork.
struct Footprint {int left,top,right,bottom;};
inline Footprint footprint(Item raw){
    auto o=sanitize(raw);
    constexpr std::array<int,types> half{{30,27,15,23,12,15,12,20,31,30}};
    constexpr std::array<int,types> high{{36,38,35,38,38,39,32,34,36,13}};
    int scale=150+o.size*50;
    int w=(half[o.type]*scale+199)/200,h=(high[o.type]*scale+199)/200;
    return {o.x-w,o.y-h,o.x+w,o.y+1};
}
// Tap-to-move targets the visible sprite centre, not the conservative
// minimum anchor bounds used by schema validation.
inline Item moveAtCenter(Item item,int x,int y){
    auto o=sanitize(item);auto bounds=footprint(o);
    o.x=x;o.y=y+(o.y-bounds.top)/2;
    return sanitize(o);
}
// Local one-step undo is valid only for the exact post-edit room and slot.
// A subsequently applied web layout must never be silently overwritten.
struct Undo {
    Layout before{},expected{};
    int slot=-1;
    void clear(){slot=-1;}
    void remember(int roomSlot,const Layout& original,const Layout& edited){
        before=original;expected=edited;slot=roomSlot;
    }
    bool available(int roomSlot,const Layout& current) const {
        return slot>=0&&slot==roomSlot&&current==expected;
    }
};
// Window-only effects use existing room objects and no additional buffers.
inline bool movingWeather(const Layout& l){
    if(!l.weather)return false;
    for(int i=0;i<l.count;i++)if(l.items[i].type==8)return true;
    return false;
}
inline uint32_t weatherHash(uint32_t v){
    v^=v>>16;v*=0x7feb352du;v^=v>>15;v*=0x846ca68bu;v^=v>>16;return v;
}
template<class Paint> void windowWeather(const Layout& l,uint32_t time,Paint paint){
    if(!movingWeather(l))return;
    for(int i=0;i<l.count;i++){
        const auto& o=l.items[i];if(o.type!=8)continue;
        int scale=150+o.size*50;
        auto X=[&](int a){return o.x+a*scale/200;};
        auto Y=[&](int a){return o.y+a*scale/200;};
        int left=X(-27),right=X(27),top=Y(-33),bottom=Y(-3);
        int w=right-left,h=bottom-top;
        if(w<=0||h<=0)continue;
        auto point=[&](int x,int y,unsigned color,int alpha){
            if(x<left||x>=right||y<top||y>=bottom||
               (x>=X(-2)&&x<X(2))||(y>=Y(-19)&&y<Y(-16)))return;
            // Any furniture in front of this window is a conservative,
            // opaque occluder. A lamp's halo also stays untouched.
            for(int j=i+1;j<l.count;j++){
                auto b=footprint(l.items[j]);int pad=l.items[j].type==5?10:1;
                if(x>=b.left-pad&&x<=b.right+pad&&y>=b.top-pad&&y<=b.bottom+pad)return;
            }
            paint(x,y,color,alpha);
        };
        const bool mist=l.weather==3||l.weather==5;
        if(mist){
            for(int k=0;k<5;k++){
                uint32_t hash=weatherHash(uint32_t(i)*37u+k+911u);
                int yy=top+int((hash>>8)%uint32_t(h));
                int xx=left+int((time/(l.weather==3?110u:80u)+hash%uint32_t(w+18))%uint32_t(w+18))-18;
                for(int n=0;n<18;n++){
                    int a=(l.weather==3?60:90)*(9-std::abs(n-9))/9;
                    point(xx+n,yy,0xe9f5ff,a);point(xx+n,yy+1,0xe9f5ff,a/2);
                }
            }
        }else{
            bool rain=l.weather==1||l.weather==4,storm=l.weather==4;
            const int count=rain?(storm?27:19):17;
            for(int k=0;k<count;k++){
                uint32_t hash=weatherHash(uint32_t(i)*101u+k+313u);
                uint32_t speed=rain?(storm?85u:55u)+hash%35u:10u+hash%15u;
                uint32_t travel=uint32_t((uint64_t(time)*speed)/1000u)+(hash>>9)%uint32_t(h+8);
                int yy=top+int(travel%uint32_t(h+8))-4;
                int xx=left+int(weatherHash(hash^(travel/uint32_t(h+8))*0x9e3779b9u)%uint32_t(w));
                if(rain){
                    int len=storm?6:4;
                    for(int n=0;n<len;n++)point(xx-n/3,yy+n,0xe4f5ff,65+n*95/len);
                }else{
                    int drift=int((time/260u+hash%8u)%8u);xx+=drift<4?drift:7-drift;
                    point(xx,yy,0xf5fcff,180);
                    if(hash%3u==0)point(xx+1,yy,0xecfaff,110);
                }
            }
        }
    }
}
inline int overlap(Footprint a,Footprint b){
    return std::max(0,std::min(a.right,b.right)-std::max(a.left,b.left))*
           std::max(0,std::min(a.bottom,b.bottom)-std::max(a.top,b.top));
}
inline Item spawn(const Layout& l,int type){
    const bool wallItem=type==7||type==8;
    const int rows[3]={wallItem?55:135,wallItem?85:116,wallItem?100:94};
    const int cols[]={65,335,113,287,42,357,147,253,200};
    Item best=sanitize(Item{type,cols[0],rows[0],0,1});int bestScore=0x7fffffff;
    for(int yi=0;yi<3;yi++)for(int xi=0;xi<9;xi++){
        Item candidate=sanitize(Item{type,cols[xi],rows[yi],0,1});auto b=footprint(candidate);
        // Prefer floor/wall placement and space around the avatar; if all
        // positions overlap in a full room, choose the least-bad one.
        int score=yi*95+xi+overlap(b,{145,15,255,125})*2;
        for(int i=0;i<l.count;i++){auto a=footprint(l.items[i]);a.left-=4;a.right+=4;a.top-=4;a.bottom+=4;score+=overlap(a,b)*8;}
        if(score<bestScore){bestScore=score;best=candidate;}
    }
    return best;
}
inline int hit(const Layout& l,int x,int y){
    constexpr int padding=3;
    for(int i=l.count-1;i>=0;i--){auto b=footprint(l.items[i]);
        if(x>=b.left-padding&&x<=b.right+padding&&y>=b.top-padding&&y<=b.bottom+padding)return i;}
    return -1;
}
}
