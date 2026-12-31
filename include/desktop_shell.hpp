#pragma once
// Actual Windows desktop chrome. Native LVGL framebuffer remains 800 x 480.
// Compact view retains the original exact panel dimensions and pointer mapping.
namespace DesktopShell {
constexpr int Width=1000,Height=628;
constexpr int PanelX=20,PanelY=94,PanelW=800,PanelH=480;
struct Size {int w,h;};
constexpr int min(int a,int b){return a<b?a:b;}
constexpr Size fitted(bool desktop,int availableW,int availableH,int percent=100){
    const int baseW=desktop?Width:PanelW,baseH=desktop?Height:PanelH;
    if(availableW<=0||availableH<=0)return {baseW,baseH};
    int w=percent==0?availableW:min(baseW*percent/100,availableW);
    int h=w*baseH/baseW;
    if(h>availableH){h=availableH;w=h*baseW/baseH;}
    return {w>0?w:1,h>0?h:1};
}
constexpr int logical(int physical,int actual,int base){return actual>0?physical*base/actual:physical;}
constexpr int physical(int point,int actual,int base){return base>0?point*actual/base:point;}
struct Rect {int x,y,w,h;constexpr bool contains(int px,int py)const{return px>=x&&px<x+w&&py>=y&&py<y+h;}};
constexpr int sizes[]={70,85,100,125,150,200,0};
constexpr bool validSize(int s){for(auto n:sizes)if(n==s)return true;return false;}
constexpr int nextSize(int s,int direction){
    for(int i=0;i<7;i++)if(sizes[i]==s)return sizes[(i+direction+7)%7];
    return 100;
}
constexpr Rect viewport(bool desktop,int w,int h){
    if(w<=0||h<=0)return {0,0,0,0};
    auto size=fitted(desktop,w,h,0);
    return {(w-size.w)/2,(h-size.h)/2,size.w,size.h};
}
enum Action {None,Desk,Room,Manager,Updates,Compact,Display,SizeDown,SizeUp,Fit,Fullscreen,Back,Minimize,Close};
struct Control {Action action;Rect bounds;const wchar_t* label;};
constexpr Control controls[]={
    {Desk,{842,167,136,46},L"Desk"},
    {Room,{842,222,136,46},L"Room creator"},
    {Manager,{842,277,136,46},L"PC Manager"},
    {Updates,{842,332,136,46},L"Updates"},
    {Display,{842,385,136,35},L"Display size"},
    {Compact,{842,425,136,35},L"Compact view"},
    {Minimize,{902,15,36,34},L""},
    {Close,{946,15,36,34},L""}
};
constexpr Control displayControls[]={
    {SizeDown,{842,166,38,42},L"<"},
    {SizeUp,{940,166,38,42},L">"},
    {Fit,{842,224,136,42},L"Fit monitor"},
    {Fullscreen,{842,278,136,42},L"Full screen"},
    {Compact,{842,332,136,42},L"Compact view"},
    {Back,{842,400,136,42},L"Back"}
};
constexpr Action hit(int x,int y,bool display=false){
    for(auto c:controls)if(c.bounds.contains(x,y)&&(!display||c.action==Minimize||c.action==Close))return c.action;
    if(display)for(auto c:displayControls)if(c.bounds.contains(x,y))return c.action;
    return None;
}
constexpr bool drag(int x,int y){return y>=0&&y<65&&x>=0&&x<892;}
}
