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
    int w=min(baseW*percent/100,availableW);
    int h=w*baseH/baseW;
    if(h>availableH){h=availableH;w=h*baseW/baseH;}
    return {w>0?w:1,h>0?h:1};
}
constexpr int logical(int physical,int actual,int base){return actual>0?physical*base/actual:physical;}
constexpr int physical(int point,int actual,int base){return base>0?point*actual/base:point;}
struct Rect {int x,y,w,h;constexpr bool contains(int px,int py)const{return px>=x&&px<x+w&&py>=y&&py<y+h;}};
enum Action {None,Desk,Room,Manager,Updates,Compact,Minimize,Close};
struct Control {Action action;Rect bounds;const wchar_t* label;};
constexpr Control controls[]={
    {Desk,{842,167,136,46},L"Desk"},
    {Room,{842,222,136,46},L"Room creator"},
    {Manager,{842,277,136,46},L"PC Manager"},
    {Updates,{842,332,136,46},L"Updates"},
    {Compact,{842,400,136,43},L"Compact view"},
    {Minimize,{902,15,36,34},L""},
    {Close,{946,15,36,34},L""}
};
constexpr Action hit(int x,int y){for(auto c:controls)if(c.bounds.contains(x,y))return c.action;return None;}
constexpr bool drag(int x,int y){return y>=0&&y<65&&x>=0&&x<892;}
}
