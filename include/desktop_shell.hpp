#pragma once
// Actual Windows desktop chrome. Native LVGL framebuffer remains 800 x 480.
// Compact view retains the original exact panel dimensions and pointer mapping.
namespace DesktopShell {
constexpr int Width=1088,Height=628;
constexpr int PanelX=26,PanelY=94,PanelW=800,PanelH=480;
struct Rect {int x,y,w,h;constexpr bool contains(int px,int py)const{return px>=x&&px<x+w&&py>=y&&py<y+h;}};
enum Action {None,Desk,Room,Manager,Updates,Compact,Minimize,Close};
struct Control {Action action;Rect bounds;const wchar_t* label;};
constexpr Control controls[]={
    {Desk,{858,167,204,46},L"Desk"},
    {Room,{858,222,204,46},L"Room creator"},
    {Manager,{858,277,204,46},L"PC Manager"},
    {Updates,{858,332,204,46},L"Updates"},
    {Compact,{858,400,204,43},L"Compact view"},
    {Minimize,{990,15,36,34},L""},
    {Close,{1034,15,36,34},L""}
};
constexpr Action hit(int x,int y){for(auto c:controls)if(c.bounds.contains(x,y))return c.action;return None;}
constexpr bool drag(int x,int y){return y>=0&&y<65&&x>=0&&x<980;}
}
