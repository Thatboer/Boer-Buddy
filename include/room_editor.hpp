#pragma once
#include <algorithm>
#include <array>
#include <cstdint>
namespace RoomEditor {
constexpr int slots=3, capacity=10, types=10, colors=8, surfaces=6;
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
    bool operator==(const Layout& o) const {return wall==o.wall&&floor==o.floor&&count==o.count&&items==o.items;}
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
    a.wall=std::clamp(a.wall,0,surfaces-1);a.floor=std::clamp(a.floor,0,surfaces-1);a.count=std::clamp(a.count,0,capacity);
    for(int i=0;i<capacity;i++)a.items[i]=i<a.count?sanitize(a.items[i]):Item{};
    return a;
}
inline int hit(const Layout& l,int x,int y){
    for(int i=l.count-1;i>=0;i--){const auto& o=l.items[i];if(x>=o.x-span(o)&&x<=o.x+span(o)&&y>=o.y-height(o)&&y<=o.y)return i;}
    return -1;
}
}
