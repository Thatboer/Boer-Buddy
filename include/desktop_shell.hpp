#pragma once
// Actual Windows desktop chrome. Native LVGL framebuffer remains 800 x 480.
// Compact view retains the original exact panel dimensions and pointer mapping.
namespace DesktopShell {
constexpr int Width=1000,Height=628;
constexpr int PanelX=20,PanelY=94,PanelW=800,PanelH=480;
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
