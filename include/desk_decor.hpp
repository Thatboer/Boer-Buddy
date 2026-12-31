#pragma once
#include <algorithm>
#include <array>
#include <cstddef>
// Stable, independent choices. Zero is the original room for old settings.
namespace DeskDecor {
enum Choice { Surface, Lighting, DeskObject, Workstation, Aura, Count };
using Options = std::array<int, Count>;
constexpr std::array<int, Count> sizes{{4,3,4,4,4}};
constexpr const char* titles[]={"Desk surface","Task lamp","Desk object","Workstation","Buddy aura"};
constexpr const char* names[Count][4]={
    {"Room default","Oak grain","Slate matte","Soft rose"},
    {"Follow room","Always off","Always on",nullptr},
    {"Heart mug","Cactus","Mini speaker","Clear"},
    {"Laptop","Retro terminal","Sketchbook","Clear"},
    {"None","Soft glow","Orbit stars","Desk halo"}
};
inline int sanitize(size_t i,int value){return std::clamp(value,0,sizes[i]-1);}
inline Options sanitize(Options value){for(size_t i=0;i<Count;i++)value[i]=sanitize(i,value[i]);return value;}
inline int next(size_t i,int value,int direction){return (sanitize(i,value)+sizes[i]+(direction<0?-1:1))%sizes[i];}
}
