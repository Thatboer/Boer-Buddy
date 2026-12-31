#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX 1
#include <windows.h>
#include <winhttp.h>
#include <ArduinoJson.h>
#include <mmsystem.h>
#include "chime.hpp"
#include "vision.hpp"
#include <shlobj.h>
#include <shellapi.h>
#include <commdlg.h>
#include <wincodec.h>
#include <vector>
#include "scene.hpp"
#include "desktop_shell.hpp"
#include <cstring>
#include <algorithm>
#include <lvgl.h>
#include "net.hpp"
namespace App { bool canDragWindow(int x, int y); bool canCloseWindow(int x, int y); void desktopShortcut(int); }
namespace Device { bool openIntegrations(bool,bool); }
namespace {
uint16_t pixels[480][800], strip[800 * 32];
struct {
    BITMAPINFOHEADER bmiHeader;
    DWORD masks[3];
} bitmap{{}, {0xf800, 0x7e0, 0x1f}};
constexpr DWORD panelWindowStyle = WS_POPUP | WS_SYSMENU;
int px = 0, py = 0, brightness = 100;
bool down = false, pendingDown = false, closeHeld = false;
bool desktopShell=true;
int workspaceScale=100;
bool displayMenu=false, fullscreen=false, suppressEscapeChar=false;
RECT restoreBounds{};
DesktopShell::Action shellPressed=DesktopShell::None,shellHover=DesktopShell::None;
HWND window;
HANDLE companionProcess=nullptr, companionJob=nullptr, authProcess=nullptr;
RECT workspaceRect(HWND hwnd){
    RECT r{};GetClientRect(hwnd,&r);
    auto v=DesktopShell::viewport(desktopShell,r.right,r.bottom);
    return RECT{v.x,v.y,v.x+v.w,v.y+v.h};
}
RECT contentRect(HWND hwnd) {
    auto v=workspaceRect(hwnd);int w=v.right-v.left,h=v.bottom-v.top;
    if(desktopShell)return RECT{
        v.left+DesktopShell::physical(DesktopShell::PanelX,w,DesktopShell::Width),v.top+DesktopShell::physical(DesktopShell::PanelY,h,DesktopShell::Height),
        v.left+DesktopShell::physical(DesktopShell::PanelX+800,w,DesktopShell::Width),v.top+DesktopShell::physical(DesktopShell::PanelY+480,h,DesktopShell::Height)};
    return v;
}
POINT shellPoint(HWND hwnd,int x,int y) {
    auto r=workspaceRect(hwnd);
    if(x<r.left||x>=r.right||y<r.top||y>=r.bottom)return POINT{-1,-1};
    return POINT{DesktopShell::logical(x-r.left,r.right-r.left,DesktopShell::Width),DesktopShell::logical(y-r.top,r.bottom-r.top,DesktopShell::Height)};
}
DesktopShell::Action shellHit(HWND hwnd,LPARAM lp){
    auto p=shellPoint(hwnd,(short)LOWORD(lp),(short)HIWORD(lp));
    return DesktopShell::hit(p.x,p.y,displayMenu);
}
RECT workArea(HWND hwnd=nullptr,bool entire=false){
    MONITORINFO info{sizeof(MONITORINFO)};
    auto mon=hwnd?MonitorFromWindow(hwnd,MONITOR_DEFAULTTONEAREST):MonitorFromPoint(POINT{0,0},MONITOR_DEFAULTTOPRIMARY);
    if(GetMonitorInfoW(mon,&info))return entire?info.rcMonitor:info.rcWork;
    RECT work{};SystemParametersInfoW(SPI_GETWORKAREA,0,&work,0);return work;
}
RECT fittedWindow(const RECT& work){
    RECT border{};AdjustWindowRect(&border,panelWindowStyle,FALSE);
    int bw=border.right-border.left,bh=border.bottom-border.top;
    auto fit=DesktopShell::fitted(desktopShell,work.right-work.left-bw,work.bottom-work.top-bh,workspaceScale);
    RECT next{0,0,fit.w,fit.h};AdjustWindowRect(&next,panelWindowStyle,FALSE);return next;
}
bool pointerPosition(HWND hwnd, LPARAM lp) {
    RECT r = contentRect(hwnd);
    int w = r.right - r.left, h = r.bottom - r.top;
    int x = (short)LOWORD(lp), y = (short)HIWORD(lp);
    if (w <= 0 || h <= 0) return false;
    px = std::clamp<int>((x - r.left) * 800 / w, 0, 799);
    py = std::clamp<int>((y - r.top) * 480 / h, 0, 479);
    return x >= r.left && x < r.right && y >= r.top && y < r.bottom;
}
std::wstring settingsPath() {
    wchar_t root[MAX_PATH];
    if (FAILED(SHGetFolderPathW(nullptr, CSIDL_LOCAL_APPDATA | CSIDL_FLAG_CREATE, nullptr, 0, root)))
        return {};
    std::wstring dir = std::wstring(root) + L"\\BOER-AI";
    CreateDirectoryW(dir.c_str(), nullptr);
    return dir + L"\\settings.json";
}
std::wstring desktopPrefsPath(){
    auto path=settingsPath();auto i=path.find_last_of(L"\\");
    return i==std::wstring::npos?std::wstring{}:path.substr(0,i+1)+L"desktop-view.ini";
}
void loadDesktopPrefs(){
    auto path=desktopPrefsPath();if(path.empty())return;
    int scale=(int)GetPrivateProfileIntW(L"Display",L"Scale",100,path.c_str());
    workspaceScale=DesktopShell::validSize(scale)?scale:100;
    desktopShell=GetPrivateProfileIntW(L"Display",L"Workspace",1,path.c_str())!=0;
}
void saveDesktopPrefs(){
    auto path=desktopPrefsPath();if(path.empty())return;
    WritePrivateProfileStringW(L"Display",L"Scale",std::to_wstring(workspaceScale).c_str(),path.c_str());
    WritePrivateProfileStringW(L"Display",L"Workspace",desktopShell?L"1":L"0",path.c_str());
}
void paint(lv_display_t* d, const lv_area_t* a, uint8_t* bytes) {
    int n = a->x2 - a->x1 + 1;
    for (int y = a->y1; y <= a->y2; y++) {
        memcpy(&pixels[y][a->x1], bytes, n * 2);
        bytes += n * 2;
    }
    // Accumulate all LVGL strips, then invalidate once. Never expose an intermediate strip.
    if(lv_display_flush_is_last(d)) InvalidateRect(window,nullptr,FALSE);
    lv_display_flush_ready(d);
}
COLORREF shellColor(unsigned c){return RGB((c>>16)&255,(c>>8)&255,c&255);}
void shellRect(HDC dc,int x,int y,int w,int h,unsigned fill,unsigned stroke=0,int radius=0){
    HBRUSH b=CreateSolidBrush(shellColor(fill));HPEN p=CreatePen(PS_SOLID,1,shellColor(stroke?stroke:fill));
    auto ob=SelectObject(dc,b),op=SelectObject(dc,p);
    if(radius)RoundRect(dc,x,y,x+w,y+h,radius*2,radius*2);else Rectangle(dc,x,y,x+w,y+h);
    SelectObject(dc,ob);SelectObject(dc,op);DeleteObject(b);DeleteObject(p);
}
void shellText(HDC dc,int x,int y,int w,int h,const wchar_t* text,int size,unsigned color,int weight=FW_NORMAL,UINT align=DT_LEFT){
    static HFONT regular[32]{},bold[32]{};
    size=std::clamp(size,10,31);
    HFONT& font=weight>=FW_SEMIBOLD?bold[size]:regular[size];
    if(!font)font=CreateFontW(-size,0,0,0,weight>=FW_SEMIBOLD?FW_SEMIBOLD:FW_NORMAL,FALSE,FALSE,FALSE,DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,CLEARTYPE_QUALITY,DEFAULT_PITCH,L"Segoe UI");
    auto prev=SelectObject(dc,font);SetBkMode(dc,TRANSPARENT);SetTextColor(dc,shellColor(color));
    RECT r{x,y,x+w,y+h};DrawTextW(dc,text,-1,&r,align|DT_SINGLELINE|DT_VCENTER|DT_END_ELLIPSIS|DT_NOPREFIX);
    SelectObject(dc,prev);
}
void shellLine(HDC dc,int x,int y,int u,int v,unsigned c,int width=1){
    HPEN p=CreatePen(PS_SOLID,width,shellColor(c));auto prev=SelectObject(dc,p);MoveToEx(dc,x,y,nullptr);LineTo(dc,u,v);SelectObject(dc,prev);DeleteObject(p);
}
void drawDesktopShell(HDC dc,const RECT& client){
    constexpr unsigned bg=0x101016,surface=0x17171f,soft=0x1c1c26,stroke=0x33333e,fg=0xf4f3f8,muted=0xacacbb,accent=0xc9b0ff;
    shellRect(dc,0,0,client.right,client.bottom,bg);
    // Website's robot mark, compact native title area and calm accent.
    shellRect(dc,25,17,39,33,0x252034,accent,9);
    shellLine(dc,44,12,44,18,accent,2);shellRect(dc,41,8,6,6,accent,accent,3);
    shellRect(dc,35,29,6,8,accent,accent,2);shellRect(dc,48,29,6,8,accent,accent,2);
    shellText(dc,77,12,230,41,L"BOER Buddy",26,fg,FW_SEMIBOLD);
    shellRect(dc,284,19,184,27,0x211b30,0x433658,13);
    shellText(dc,294,19,164,27,L"DESKTOP WORKSPACE",12,accent,FW_SEMIBOLD,DT_CENTER);
    shellText(dc,483,19,406,26,L"Your desk. A little more alive.",16,muted);
    shellLine(dc,0,64,client.right,64,0x292933);
    shellRect(dc,10,82,820,502,0x1b1a24,0x45404f,14);
    shellRect(dc,18,92,804,484,0x101016,0x302c3c,5);
    shellRect(dc,832,82,158,502,surface,stroke,13);
    shellText(dc,842,96,138,20,displayMenu?L"DISPLAY":L"WORKSPACE",12,accent,FW_SEMIBOLD);
    shellText(dc,842,120,138,38,displayMenu?L"Output size":L"Make it yours.",19,fg,FW_SEMIBOLD);
    auto drawControl=[&](DesktopShell::Control c){
        bool hover=shellHover==c.action||shellPressed==c.action;
        unsigned color=hover?0x282533:soft,edge=hover?0x69528e:stroke;
        if(c.action==DesktopShell::Close||c.action==DesktopShell::Minimize){
            if(hover)shellRect(dc,c.bounds.x,c.bounds.y,c.bounds.w,c.bounds.h,c.action==DesktopShell::Close?0x492333:soft,edge,8);
            int cx=c.bounds.x+c.bounds.w/2,cy=c.bounds.y+c.bounds.h/2;
            if(c.action==DesktopShell::Close){shellLine(dc,cx-5,cy-5,cx+6,cy+6,fg,2);shellLine(dc,cx+5,cy-5,cx-6,cy+6,fg,2);}
            else shellLine(dc,cx-6,cy+2,cx+7,cy+2,fg,2);
            return;
        }
        if(c.action==DesktopShell::Room||(displayMenu&&c.action==DesktopShell::Fullscreen)){color=hover?0x8853e3:0x7741d0;edge=0x8a4ff0;}
        shellRect(dc,c.bounds.x,c.bounds.y,c.bounds.w,c.bounds.h,color,edge,9);
        const wchar_t* label=c.action==DesktopShell::Fullscreen&&fullscreen?L"Exit full screen":c.label;
        shellText(dc,c.bounds.x+9,c.bounds.y,c.bounds.w-18,c.bounds.h,label,14,fg,FW_SEMIBOLD,(c.action==DesktopShell::SizeUp||c.action==DesktopShell::SizeDown)?DT_CENTER:DT_LEFT);
    };
    for(auto c:DesktopShell::controls)if(!displayMenu||c.action==DesktopShell::Close||c.action==DesktopShell::Minimize)drawControl(c);
    if(displayMenu){
        for(auto c:DesktopShell::displayControls)drawControl(c);
        auto size=workspaceScale==0?std::wstring(L"Fit"):std::to_wstring(workspaceScale)+L"%";
        shellText(dc,882,166,56,42,size.c_str(),15,accent,FW_SEMIBOLD,DT_CENTER);
        RECT actual=workspaceRect(window);
        auto label=std::to_wstring(actual.right-actual.left)+L" x "+std::to_wstring(actual.bottom-actual.top);
        shellText(dc,842,460,136,22,label.c_str(),14,fg,FW_SEMIBOLD,DT_CENTER);
        shellText(dc,842,492,136,20,L"Aspect ratio locked",12,muted,FW_NORMAL,DT_CENTER);
        shellText(dc,842,517,136,22,L"Esc exits full screen",12,muted,FW_NORMAL,DT_CENTER);
    }else{
        shellLine(dc,842,475,978,475,0x33333e);
        shellText(dc,842,484,136,20,L"LOCAL BY DESIGN",12,accent,FW_SEMIBOLD);
        shellText(dc,842,507,136,22,L"F2 Room  /  F3 PC",12,muted);
        shellText(dc,842,534,136,22,L"F11 full screen",12,muted);
    }
    shellText(dc,26,591,650,27,L"Interactive native 800 x 480 panel  /  Desktop preview",13,muted);
    shellText(dc,710,591,266,27,L"BOER Studio  /  RC",13,muted,FW_NORMAL,DT_RIGHT);
}
void fitWorkspace(HWND w) {
    RECT old{};GetWindowRect(w,&old);
    RECT work=workArea(w,fullscreen);
    if(fullscreen){SetWindowPos(w,HWND_TOP,work.left,work.top,work.right-work.left,work.bottom-work.top,SWP_NOACTIVATE);InvalidateRect(w,nullptr,FALSE);return;}
    RECT next=fittedWindow(work);
    int ww=next.right-next.left,hh=next.bottom-next.top;
    int x=std::max(work.left,std::min(old.left,work.right-ww)),y=std::max(work.top,std::min(old.top,work.bottom-hh));
    SetWindowPos(w,nullptr,x,y,ww,hh,SWP_NOZORDER|SWP_NOACTIVATE);
    InvalidateRect(w,nullptr,FALSE);
}
void toggleFullscreen(HWND w){
    if(!fullscreen){GetWindowRect(w,&restoreBounds);fullscreen=true;fitWorkspace(w);}
    else{
        fullscreen=false;RECT work=workArea(w),next=fittedWindow(work);
        int ww=next.right-next.left,hh=next.bottom-next.top;
        int x=std::max(work.left,std::min(restoreBounds.left,work.right-ww)),y=std::max(work.top,std::min(restoreBounds.top,work.bottom-hh));
        SetWindowPos(w,nullptr,x,y,ww,hh,SWP_NOZORDER|SWP_NOACTIVATE);InvalidateRect(w,nullptr,FALSE);
    }
}
void chooseWorkspaceScale(HWND w,int scale){
    workspaceScale=DesktopShell::validSize(scale)?scale:100;
    if(fullscreen)toggleFullscreen(w);else fitWorkspace(w);
    saveDesktopPrefs();
}
void toggleDesktopShell(HWND w){
    if(fullscreen)toggleFullscreen(w);
    desktopShell=!desktopShell;displayMenu=false;shellPressed=shellHover=DesktopShell::None;
    saveDesktopPrefs();fitWorkspace(w);
}
void shellAction(HWND w,DesktopShell::Action action){
    switch(action){
    case DesktopShell::Desk:App::desktopShortcut(1);break;
    case DesktopShell::Room:App::desktopShortcut(2);break;
    case DesktopShell::Manager:Device::openIntegrations(false,false);break;
    case DesktopShell::Updates:Device::openIntegrations(false,true);break;
    case DesktopShell::Compact:toggleDesktopShell(w);break;
    case DesktopShell::Display:displayMenu=true;InvalidateRect(w,nullptr,FALSE);break;
    case DesktopShell::Back:displayMenu=false;InvalidateRect(w,nullptr,FALSE);break;
    case DesktopShell::SizeDown:chooseWorkspaceScale(w,DesktopShell::nextSize(workspaceScale,-1));break;
    case DesktopShell::SizeUp:chooseWorkspaceScale(w,DesktopShell::nextSize(workspaceScale,1));break;
    case DesktopShell::Fit:chooseWorkspaceScale(w,0);break;
    case DesktopShell::Fullscreen:toggleFullscreen(w);break;
    case DesktopShell::Minimize:ShowWindow(w,SW_MINIMIZE);break;
    case DesktopShell::Close:PostMessageW(w,WM_CLOSE,0,0);break;
    default:break;
    }
}
// Compose the entire scaled and dimmed frame OFFSCREEN, then present it atomically.
// Screen recorders must never see a cleared dirty rectangle between GDI operations.
void paintClient(HWND w,HDC dc){
    RECT client{};GetClientRect(w,&client);
    int width=client.right,height=client.bottom;
    if(width<=0||height<=0)return;
    // Paint desktop chrome at one logical size, then fit the completed frame.
    // This retains the exact 800×480 LVGL framebuffer and matching pointer geometry.
    int drawW=desktopShell?DesktopShell::Width:width,drawH=desktopShell?DesktopShell::Height:height;
    RECT logical{0,0,drawW,drawH};
    HDC mem=CreateCompatibleDC(dc);if(!mem)return;
    HBITMAP frame=CreateCompatibleBitmap(dc,drawW,drawH);
    if(!frame){DeleteDC(mem);return;}
    HGDIOBJ old=SelectObject(mem,frame);
    if(desktopShell)drawDesktopShell(mem,logical);
    else FillRect(mem,&client,reinterpret_cast<HBRUSH>(GetStockObject(BLACK_BRUSH)));
    auto c=desktopShell?RECT{DesktopShell::PanelX,DesktopShell::PanelY,DesktopShell::PanelX+800,DesktopShell::PanelY+480}:contentRect(w);int dw=c.right-c.left,dh=c.bottom-c.top;
    // Fractional reduction otherwise drops thin strokes from labels. Keep
    // native/integer enlargement pixel-crisp; only smooth smaller outputs.
    SetStretchBltMode(mem,dw<800||dh<480?HALFTONE:COLORONCOLOR);
    if(dw<800||dh<480)SetBrushOrgEx(mem,0,0,nullptr);
    if(dw>0&&dh>0)StretchDIBits(mem,c.left,c.top,dw,dh,0,0,800,480,pixels,
        reinterpret_cast<BITMAPINFO*>(&bitmap),DIB_RGB_COLORS,SRCCOPY);
    if(brightness<100&&dw>0&&dh>0){
        BLENDFUNCTION f{AC_SRC_OVER,0,(BYTE)(255-255*brightness/100),0};
        HDC dim=CreateCompatibleDC(mem);
        auto b=CreateCompatibleBitmap(mem,1,1);
        if(dim&&b){auto prev=SelectObject(dim,b);SetPixel(dim,0,0,0);
            AlphaBlend(mem,c.left,c.top,dw,dh,dim,0,0,1,1,f);SelectObject(dim,prev);}
        if(b)DeleteObject(b);if(dim)DeleteDC(dim);
    }
    if(desktopShell){
        auto v=workspaceRect(w);int vw=v.right-v.left,vh=v.bottom-v.top;
        if(vw==drawW&&vh==drawH&&vw==width&&vh==height)BitBlt(dc,0,0,width,height,mem,0,0,SRCCOPY);
        else if(vw==width&&vh==height){bool smaller=vw<drawW||vh<drawH;SetStretchBltMode(dc,smaller?HALFTONE:COLORONCOLOR);if(smaller)SetBrushOrgEx(dc,0,0,nullptr);StretchBlt(dc,0,0,width,height,mem,0,0,drawW,drawH,SRCCOPY);}
        else {
            // Include letterbox margins in a complete offscreen frame. Never
            // expose a black intermediate rectangle during fullscreen paints.
            HDC composed=CreateCompatibleDC(dc);HBITMAP full=composed?CreateCompatibleBitmap(dc,width,height):nullptr;
            if(composed&&full){auto prev=SelectObject(composed,full);FillRect(composed,&client,reinterpret_cast<HBRUSH>(GetStockObject(BLACK_BRUSH)));
                bool smaller=vw<drawW||vh<drawH;SetStretchBltMode(composed,smaller?HALFTONE:COLORONCOLOR);if(smaller)SetBrushOrgEx(composed,0,0,nullptr);StretchBlt(composed,v.left,v.top,vw,vh,mem,0,0,drawW,drawH,SRCCOPY);
                BitBlt(dc,0,0,width,height,composed,0,0,SRCCOPY);SelectObject(composed,prev);}
            if(full)DeleteObject(full);if(composed)DeleteDC(composed);
        }
    }else BitBlt(dc,0,0,width,height,mem,0,0,SRCCOPY);
    SelectObject(mem,old);DeleteObject(frame);DeleteDC(mem);
}
LRESULT CALLBACK events(HWND w, UINT msg, WPARAM wp, LPARAM lp) {
    switch (msg) {
    case WM_NCHITTEST: {
        POINT point{(short)LOWORD(lp), (short)HIWORD(lp)};
        ScreenToClient(w, &point);
        if(fullscreen)return HTCLIENT;
        if(desktopShell){auto p=shellPoint(w,point.x,point.y);if(DesktopShell::drag(p.x,p.y))return HTCAPTION;}
        else {RECT r=contentRect(w);if(point.x>=r.left&&point.x<r.right&&point.y>=r.top&&point.y<r.bottom&&r.right>r.left&&r.bottom>r.top&&App::canDragWindow(DesktopShell::logical(point.x-r.left,r.right-r.left,800),DesktopShell::logical(point.y-r.top,r.bottom-r.top,480)))return HTCAPTION;}
        return DefWindowProcW(w, msg, wp, lp);
    }
    case WM_LBUTTONDOWN:
        if(desktopShell&&(shellPressed=shellHit(w,lp))!=DesktopShell::None){
            SetCapture(w);InvalidateRect(w,nullptr,FALSE);return 0;
        }
        if (!pointerPosition(w, lp)) return 0;
        SetCapture(w);
        if (App::canCloseWindow(px, py)) {
            // LVGL may rebuild the header while a PC status update arrives.
            // Keep close hit testing stable for the entire pointer gesture.
            closeHeld = true;
            return 0;
        }
        pendingDown = down = true;
        App::activity();
        break;
    case WM_LBUTTONUP:
        if(shellPressed!=DesktopShell::None){
            auto pressed=shellPressed;shellPressed=DesktopShell::None;ReleaseCapture();InvalidateRect(w,nullptr,FALSE);
            if(pressed==shellHit(w,lp))shellAction(w,pressed);
            return 0;
        }
        if (closeHeld) {
            bool close = pointerPosition(w, lp) && App::canCloseWindow(px, py);
            closeHeld = false;
            ReleaseCapture();
            if (close) PostMessageW(w, WM_CLOSE, 0, 0);
            return 0;
        }
        pointerPosition(w, lp);
        down = false;
        ReleaseCapture();
        break;
    case WM_CAPTURECHANGED:
        closeHeld = false;
        shellPressed=DesktopShell::None;
        down = false;
        return 0;
    case WM_MOUSEMOVE:
        if(desktopShell&&!down){auto hit=shellHit(w,lp);if(hit!=shellHover){shellHover=hit;InvalidateRect(w,nullptr,FALSE);}return 0;}
        if (!down)
            return 0;
        pointerPosition(w, lp);
        App::activity();
        break;
    case WM_MOUSEWHEEL: {
        static int wheel=0;
        wheel+=GET_WHEEL_DELTA_WPARAM(wp);
        int steps=wheel/WHEEL_DELTA;wheel%=WHEEL_DELTA;
        App::rotateFocus(steps);
        return 0;
    }
    case WM_SIZE:
        InvalidateRect(w, nullptr, FALSE);
        return 0;
    case WM_GETMINMAXINFO: {
        auto info = reinterpret_cast<MINMAXINFO*>(lp);
        RECT area=workArea(w,fullscreen);
        RECT frame=fullscreen?RECT{0,0,area.right-area.left,area.bottom-area.top}:fittedWindow(area);
        info->ptMinTrackSize = info->ptMaxTrackSize = {frame.right - frame.left, frame.bottom - frame.top};
        return 0;
    }
    case WM_EXITSIZEMOVE:
        fitWorkspace(w);return 0;
    case WM_DISPLAYCHANGE:
        fitWorkspace(w);return 0;
    case WM_DPICHANGED: {
        auto suggested=reinterpret_cast<RECT*>(lp);
        if(suggested&&!fullscreen)SetWindowPos(w,nullptr,suggested->left,suggested->top,suggested->right-suggested->left,suggested->bottom-suggested->top,SWP_NOACTIVATE|SWP_NOZORDER);
        fitWorkspace(w);return 0;
    }
    case WM_SETTINGCHANGE:
        if(wp==SPI_SETWORKAREA){fitWorkspace(w);return 0;}
        return DefWindowProcW(w,msg,wp,lp);
    case WM_SYSKEYDOWN:
        if(wp==VK_F10){if(!(lp&(1L<<30))){chooseWorkspaceScale(w,workspaceScale==100?85:workspaceScale==85?70:100);}return 0;}
        return DefWindowProcW(w,msg,wp,lp);
    case WM_SYSKEYUP:
        if(wp==VK_F10)return 0;
        return DefWindowProcW(w,msg,wp,lp);
    case WM_KEYDOWN:
        suppressEscapeChar=false;
        if(wp==VK_F11){if(!(lp&(1L<<30)))toggleFullscreen(w);return 0;}
        if(wp==VK_F9){if(!(lp&(1L<<30)))toggleDesktopShell(w);return 0;}
        if(wp==VK_ESCAPE&&fullscreen){suppressEscapeChar=true;toggleFullscreen(w);return 0;}
        if(wp==VK_ESCAPE&&displayMenu){suppressEscapeChar=true;displayMenu=false;InvalidateRect(w,nullptr,FALSE);return 0;}
        if(wp==VK_F10){if(!(lp&(1L<<30))){chooseWorkspaceScale(w,workspaceScale==100?85:workspaceScale==85?70:100);}return 0;}
        if(wp==VK_F2){if(!(lp&(1L<<30)))shellAction(w,DesktopShell::Room);return 0;}
        if(wp==VK_F3){if(!(lp&(1L<<30)))shellAction(w,DesktopShell::Manager);return 0;}
        if(wp==VK_F4){if(!(lp&(1L<<30)))shellAction(w,DesktopShell::Desk);return 0;}
        break;
    case WM_CHAR:
        if(wp==27&&suppressEscapeChar){suppressEscapeChar=false;return 0;}
        if (wp == 22 && OpenClipboard(w)) {
            auto data = GetClipboardData(CF_UNICODETEXT);
            if (data) {
                auto s = static_cast<const wchar_t*>(GlobalLock(data));
                if (s) {
                    for (int n = 0; n < 768 && s[n]; n++)
                        if (s[n] >= 32 && s[n] < 127)
                            App::key(s[n]);
                    GlobalUnlock(data);
                }
            }
            CloseClipboard();
        } else
            App::key((uint32_t)wp);
        return 0;
    case WM_DESTROY:
        // Kill only the helper instance launched by this simulator, not other user apps.
        if(companionJob){CloseHandle(companionJob);companionJob=nullptr;}
        if(companionProcess){CloseHandle(companionProcess);companionProcess=nullptr;}
        PostQuitMessage(0);
        return 0;
    case WM_ERASEBKGND:return 1;
    case WM_PAINT: {
        PAINTSTRUCT ps;
        HDC dc = BeginPaint(w, &ps);
        paintClient(w, dc);
        EndPaint(w, &ps);
        return 0;
    }
    case WM_PRINTCLIENT:
        paintClient(w, reinterpret_cast<HDC>(wp));
        return 0;
    default:
        return DefWindowProcW(w, msg, wp, lp);
    }
    return 0;
}
} // namespace
namespace Device {
void closeWindow() { if (window) PostMessageW(window, WM_CLOSE, 0, 0); }
bool chatgptConnect() {
    // Reuse the existing visible helper instead of opening duplicate instances.
    if (auto existing = FindWindowW(nullptr, L"BOER Buddy | ChatGPT connection")) {
        if (IsIconic(existing)) ShowWindow(existing, SW_RESTORE);
        SetForegroundWindow(existing);
        return true;
    }
    if(authProcess){if(WaitForSingleObject(authProcess,0)==WAIT_TIMEOUT)return true;CloseHandle(authProcess);authProcess=nullptr;}
    wchar_t path[32768];
    DWORD n = GetModuleFileNameW(nullptr, path, 32768);
    if (!n || n >= 32768)
        return false;
    std::wstring dir(path, n);
    auto slash = dir.find_last_of(L"\\/");
    if (slash == std::wstring::npos)
        return false;
    dir.resize(slash);
    std::wstring helper = dir + L"\\BOER-ChatGPT.exe";
    SHELLEXECUTEINFOW request{};request.cbSize=sizeof(request);
    request.fMask=SEE_MASK_NOCLOSEPROCESS;request.lpFile=helper.c_str();
    request.lpDirectory=dir.c_str();request.lpVerb=L"open";request.nShow=SW_SHOWNORMAL;
    if(!ShellExecuteExW(&request))return false;
    authProcess=request.hProcess;return true;
}

bool existingPcManager(){
    HINTERNET session=WinHttpOpen(L"BOER-PcCheck/1",WINHTTP_ACCESS_TYPE_NO_PROXY,nullptr,nullptr,0);
    if(!session)return false;
    WinHttpSetTimeouts(session,250,250,250,350);
    auto conn=WinHttpConnect(session,L"127.0.0.1",8768,0);
    auto req=conn?WinHttpOpenRequest(conn,L"GET",L"/pc/status",nullptr,WINHTTP_NO_REFERER,WINHTTP_DEFAULT_ACCEPT_TYPES,0):nullptr;
    bool good=false;
    if(req){
        DWORD policy=WINHTTP_OPTION_REDIRECT_POLICY_NEVER;WinHttpSetOption(req,WINHTTP_OPTION_REDIRECT_POLICY,&policy,sizeof(policy));
        DWORD status=0,len=sizeof(status);
        if(WinHttpSendRequest(req,WINHTTP_NO_ADDITIONAL_HEADERS,0,WINHTTP_NO_REQUEST_DATA,0,0,0)&&
            WinHttpReceiveResponse(req,nullptr)&&WinHttpQueryHeaders(req,WINHTTP_QUERY_STATUS_CODE|WINHTTP_QUERY_FLAG_NUMBER,nullptr,&status,&len,nullptr)&&status==200){
            std::string data;char buffer[256];DWORD count=0;
            while(data.size()<=1024&&WinHttpReadData(req,buffer,sizeof(buffer),&count)&&count)data.append(buffer,count);
            JsonDocument d;good=data.size()<=1024&&!deserializeJson(d,data)&&(d["protocol"]|0)==4;
        }
        WinHttpCloseHandle(req);
    }
    if(conn)WinHttpCloseHandle(conn);WinHttpCloseHandle(session);return good;
}
bool startCompanion() {
    // Use a separate port from an older/voice companion and keep one launch in flight.
    if(companionProcess){
        if(WaitForSingleObject(companionProcess,0)==WAIT_TIMEOUT)return true;
        CloseHandle(companionProcess);companionProcess=nullptr;
    }
    if(companionJob){CloseHandle(companionJob);companionJob=nullptr;}
    // Standalone tray manager may already own this exact version of the helper.
    if(existingPcManager())return true;
    wchar_t path[32768];
    DWORD n=GetModuleFileNameW(nullptr,path,32768);
    if(!n||n>=32768)return false;
    std::wstring dir(path,n);
    auto slash=dir.find_last_of(L"\\/");
    if(slash==std::wstring::npos)return false;
    dir.resize(slash);
    auto exe=dir+L"\\BOER-PC.exe";
    std::wstring args=L"\""+exe+L"\" --port 8768 --windows-voice --deck-apps --parent-pid "+std::to_wstring(GetCurrentProcessId());
    STARTUPINFOW si{};si.cb=sizeof(si);
    PROCESS_INFORMATION pi{};
    if(!CreateProcessW(exe.c_str(),args.data(),nullptr,nullptr,FALSE,CREATE_NO_WINDOW|CREATE_SUSPENDED,
                       nullptr,dir.c_str(),&si,&pi))return false;
    // A job covers PyInstaller's worker process as well as spawned speech processes.
    companionJob=CreateJobObjectW(nullptr,nullptr);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if(companionJob&&(!SetInformationJobObject(companionJob,JobObjectExtendedLimitInformation,&limits,sizeof(limits))
                      ||!AssignProcessToJobObject(companionJob,pi.hProcess))){
        CloseHandle(companionJob);companionJob=nullptr; // parent watchdog is the fallback
    }
    ResumeThread(pi.hThread);
    CloseHandle(pi.hThread);companionProcess=pi.hProcess;
    return true;
}
bool openIntegrations(bool voice, bool updates) {
    wchar_t path[32768];DWORD n=GetModuleFileNameW(nullptr,path,32768);
    if(!n||n>=32768)return false;
    std::wstring dir(path,n);auto slash=dir.find_last_of(L"\\/");
    if(slash==std::wstring::npos)return false;dir.resize(slash);
    auto exe=dir+L"\\BOER-Integrations.exe";
    return reinterpret_cast<INT_PTR>(ShellExecuteW(nullptr,L"open",exe.c_str(),updates?L"--updates":voice?L"--voice":nullptr,dir.c_str(),SW_SHOWNORMAL))>32;
}
bool openRoomEditor(const std::string& url) {
    const std::string prefix="http://127.0.0.1:8766/";
    if(url.size()>240||url.rfind(prefix,0)!=0||!std::all_of(url.begin()+prefix.size(),url.end(),[](unsigned char c){return (c>='0'&&c<='9')||(c>='a'&&c<='z')||(c>='A'&&c<='Z')||c=='/'||c=='?'||c=='='||c=='-'||c=='_'||c=='.'||c=='#'||c=='&';}))return false;
    std::wstring wide(url.begin(),url.end());
    return reinterpret_cast<INT_PTR>(ShellExecuteW(nullptr,L"open",wide.c_str(),nullptr,nullptr,SW_SHOWNORMAL))>32;
}
bool openNetworkSettings() {
    return reinterpret_cast<INT_PTR>(ShellExecuteW(nullptr,L"open",L"ms-settings:network-status",nullptr,nullptr,SW_SHOWNORMAL))>32;
}
bool captureScreen(std::vector<uint16_t>& preview,std::string& image) {
    constexpr int w=640,h=360;
    preview.clear();image.clear();
    HDC dc=GetDC(nullptr);if(!dc)return false;
    HDC memory=CreateCompatibleDC(dc);
    BITMAPINFO bmi{};bmi.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);bmi.bmiHeader.biWidth=w;
    bmi.bmiHeader.biHeight=-h;bmi.bmiHeader.biPlanes=1;bmi.bmiHeader.biBitCount=32;bmi.bmiHeader.biCompression=BI_RGB;
    void* pixels=nullptr;HBITMAP bitmap=CreateDIBSection(dc,&bmi,DIB_RGB_COLORS,&pixels,nullptr,0);
    bool captured=false;std::vector<uint8_t> bgr(w*h*3);
    if(memory&&bitmap&&pixels){
        auto prev=SelectObject(memory,bitmap);
        auto sw=GetSystemMetrics(SM_CXSCREEN),sh=GetSystemMetrics(SM_CYSCREEN);
        RECT area{0,0,w,h};FillRect(memory,&area,reinterpret_cast<HBRUSH>(GetStockObject(BLACK_BRUSH)));
        int dw=w,dh=sw>0?w*sh/sw:0;if(dh>h){dh=h;dw=sh>0?h*sw/sh:0;}
        SetStretchBltMode(memory,HALFTONE);
        captured=sw>0&&sh>0&&dw>0&&dh>0&&StretchBlt(memory,(w-dw)/2,(h-dh)/2,dw,dh,dc,0,0,sw,sh,SRCCOPY)!=FALSE;
        if(captured){
            auto* p=static_cast<uint8_t*>(pixels);
            preview.resize(w*h);
            for(int i=0;i<w*h;i++){
                bgr[i*3]=p[i*4];bgr[i*3+1]=p[i*4+1];bgr[i*3+2]=p[i*4+2];
                preview[i]=uint16_t((p[i*4+2]&0xf8)<<8|(p[i*4+1]&0xfc)<<3|p[i*4]>>3);
            }
        }
        SelectObject(memory,prev);
    }
    if(bitmap)DeleteObject(bitmap);if(memory)DeleteDC(memory);ReleaseDC(nullptr,dc);
    if(!captured)return false;
    HRESULT init=CoInitializeEx(nullptr,COINIT_APARTMENTTHREADED);
    IWICImagingFactory* factory=nullptr;IWICBitmapEncoder* encoder=nullptr;IWICBitmapFrameEncode* frame=nullptr;
    IPropertyBag2* options=nullptr;IStream* output=nullptr;bool ok=false;
    WICPixelFormatGUID format=GUID_WICPixelFormat24bppBGR;
    if(SUCCEEDED(CreateStreamOnHGlobal(nullptr,TRUE,&output))&&
       SUCCEEDED(CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_IWICImagingFactory,(void**)&factory))&&
       SUCCEEDED(factory->CreateEncoder(GUID_ContainerFormatJpeg,nullptr,&encoder))&&
       SUCCEEDED(encoder->Initialize(output,WICBitmapEncoderNoCache))&&
       SUCCEEDED(encoder->CreateNewFrame(&frame,&options))&&SUCCEEDED(frame->Initialize(options))&&
       SUCCEEDED(frame->SetSize(w,h))&&SUCCEEDED(frame->SetPixelFormat(&format))&&IsEqualGUID(format,GUID_WICPixelFormat24bppBGR)&&
       SUCCEEDED(frame->WritePixels(h,w*3,UINT(bgr.size()),bgr.data()))&&SUCCEEDED(frame->Commit())&&SUCCEEDED(encoder->Commit())){
        STATSTG stat{};LARGE_INTEGER start{};
        if(SUCCEEDED(output->Stat(&stat,STATFLAG_NONAME))&&stat.cbSize.QuadPart>0&&stat.cbSize.QuadPart<650000&&
           SUCCEEDED(output->Seek(start,STREAM_SEEK_SET,nullptr))){
            std::vector<uint8_t> jpeg(size_t(stat.cbSize.QuadPart));ULONG n=0;
            if(SUCCEEDED(output->Read(jpeg.data(),ULONG(jpeg.size()),&n))&&n==jpeg.size()){
                image=Vision::base64(jpeg);ok=true;
            }
        }
    }
    if(options)options->Release();if(frame)frame->Release();if(encoder)encoder->Release();if(factory)factory->Release();if(output)output->Release();
    if(SUCCEEDED(init))CoUninitialize();
    if(!ok){preview.clear();image.clear();}
    return ok;
}
std::string chooseApplication() {
    wchar_t path[260]{};
    OPENFILENAMEW dialog{};dialog.lStructSize=sizeof(dialog);dialog.hwndOwner=window;
    dialog.lpstrFilter=L"Windows programs\0*.exe\0\0";dialog.lpstrFile=path;dialog.nMaxFile=260;
    dialog.Flags=OFN_FILEMUSTEXIST|OFN_PATHMUSTEXIST|OFN_NOCHANGEDIR;
    if(!GetOpenFileNameW(&dialog))return {};
    int size=WideCharToMultiByte(CP_UTF8,0,path,-1,nullptr,0,nullptr,nullptr);
    if(size<=1||size>241)return {};
    std::string utf8(size,'\0');WideCharToMultiByte(CP_UTF8,0,path,-1,utf8.data(),size,nullptr,nullptr);
    utf8.pop_back();return utf8;
}
bool launchApplication(const std::string& path) {
    if(path.size()<7||path.size()>240||path[1]!=':'||(path[2]!='\\'&&path[2]!='/'))return false;
    int count=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,path.c_str(),-1,nullptr,0);
    if(count<=1)return false;
    std::wstring file(count,L'\0');MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,path.c_str(),-1,file.data(),count);file.pop_back();
    if(file.size()<4||_wcsicmp(file.c_str()+file.size()-4,L".exe")!=0)return false;
    DWORD attrs=GetFileAttributesW(file.c_str());if(attrs==INVALID_FILE_ATTRIBUTES||(attrs&FILE_ATTRIBUTE_DIRECTORY))return false;
    auto cut=file.find_last_of(L"\\/");auto dir=file.substr(0,cut);
    return reinterpret_cast<INT_PTR>(ShellExecuteW(window,L"open",file.c_str(),nullptr,dir.c_str(),SW_SHOWNORMAL))>32;
}
std::wstring skinPath() {
    auto p=settingsPath();
    if(p.empty()) return {};
    return p.substr(0,p.find_last_of(L'\\'))+L"\\avatar.skin";
}
bool loadSkin() {
    auto p=skinPath();
    HANDLE h=CreateFileW(p.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
    if(h==INVALID_HANDLE_VALUE) {Scene::clearSkin();return false;}
    uint8_t bytes[5+64*64*4];
    DWORD n=0;
    bool ok=ReadFile(h,bytes,sizeof(bytes),&n,nullptr) && n>=5 && !memcmp(bytes,"BSK1",4)
        && (bytes[4]==32||bytes[4]==64) && n==5+64*bytes[4]*4;
    CloseHandle(h);
    if(ok) return Scene::setSkin(bytes+5,64,bytes[4]);
    Scene::clearSkin();return false;
}
bool saveSkin() {
    if(!Scene::hasSkin()) return false;
    auto p=skinPath(); if(p.empty())return false;
    auto t=p+L".tmp";
    HANDLE h=CreateFileW(t.c_str(),GENERIC_WRITE,0,nullptr,CREATE_ALWAYS,0,nullptr);
    if(h==INVALID_HANDLE_VALUE)return false;
    uint8_t header[]={'B','S','K','1',uint8_t(Scene::skinHeight())};
    DWORD n=0, size=64*Scene::skinHeight()*4;
    bool ok=WriteFile(h,header,5,&n,nullptr)&&n==5&&WriteFile(h,Scene::skinData(),size,&n,nullptr)&&n==size;
    CloseHandle(h);
    return ok&&MoveFileExW(t.c_str(),p.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH);
}
int chooseSkin() {
    wchar_t path[32768]{};
    OPENFILENAMEW picker{};
    picker.lStructSize=sizeof(picker);picker.hwndOwner=window;
    picker.lpstrFilter=L"Minecraft skin PNG\0*.png\0\0";picker.lpstrFile=path;picker.nMaxFile=32768;
    picker.Flags=OFN_FILEMUSTEXIST|OFN_PATHMUSTEXIST|OFN_NOCHANGEDIR;
    if(!GetOpenFileNameW(&picker))return CommDlgExtendedError()?-1:0;
    WIN32_FILE_ATTRIBUTE_DATA attr{};
    if(!GetFileAttributesExW(path,GetFileExInfoStandard,&attr)||attr.nFileSizeHigh||attr.nFileSizeLow>8*1024*1024)return -1;
    HRESULT init=CoInitializeEx(nullptr,COINIT_APARTMENTTHREADED);
    IWICImagingFactory* f=nullptr;IWICBitmapDecoder* d=nullptr;IWICBitmapFrameDecode* frame=nullptr;
    IWICFormatConverter* conv=nullptr;GUID format{};UINT w=0,h=0;
    bool ok=false;
    if(SUCCEEDED(CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_IWICImagingFactory,(void**)&f))
        && SUCCEEDED(f->CreateDecoderFromFilename(path,nullptr,GENERIC_READ,WICDecodeMetadataCacheOnDemand,&d))
        && SUCCEEDED(d->GetContainerFormat(&format)) && IsEqualGUID(format,GUID_ContainerFormatPng)
        && SUCCEEDED(d->GetFrame(0,&frame)) && SUCCEEDED(frame->GetSize(&w,&h))
        && w>=64 && w<=1024 && w%64==0 && h<=w && (h==w||h*2==w)
        && SUCCEEDED(f->CreateFormatConverter(&conv))
        && SUCCEEDED(conv->Initialize(frame,GUID_WICPixelFormat32bppRGBA,WICBitmapDitherTypeNone,nullptr,0,WICBitmapPaletteTypeCustom))) {
        std::vector<uint8_t> rgba(w*h*4);
        ok=SUCCEEDED(conv->CopyPixels(nullptr,w*4,(UINT)rgba.size(),rgba.data()))&&Scene::setSkin(rgba.data(),w,h);
    }
    if(conv)conv->Release();if(frame)frame->Release();if(d)d->Release();if(f)f->Release();
    if(SUCCEEDED(init)) CoUninitialize();
    return ok?1:-1;
}
void load(Settings& s) {
    auto path = settingsPath();
    s.brightness = 100;
    HANDLE h =
        CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
    if (h != INVALID_HANDLE_VALUE) {
        LARGE_INTEGER size{};
        // Read the complete bounded file, never a potentially valid prefix
        // of an oversized/truncated settings document. FILE_SHARE_READ also
        // prevents concurrent write/truncate while this handle is open.
        if(GetFileSizeEx(h,&size)&&size.QuadPart>0&&
            size.QuadPart<=static_cast<LONGLONG>(SettingsMaxBytes)){
            std::string data(static_cast<size_t>(size.QuadPart),'\0');
            DWORD n=0;
            if(ReadFile(h,data.data(),static_cast<DWORD>(data.size()),&n,nullptr)&&n==data.size())
                decode(s,data);
        }
        CloseHandle(h);
    }
}
bool save(const Settings& s) {
    auto path = settingsPath();
    if (path.empty())
        return false;
    std::string data = encode(s);
    if(data.empty()||data.size()>SettingsMaxBytes)return false;
    auto tmp = path + L".tmp";
    HANDLE h = CreateFileW(tmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
    if (h == INVALID_HANDLE_VALUE)
        return false;
    DWORD n=0;
    bool ok=WriteFile(h,data.data(),static_cast<DWORD>(data.size()),&n,nullptr)&&n==data.size();
    if(!CloseHandle(h))ok=false;
    // The previous file remains intact until the entire new document has
    // been written and the existing atomic replacement succeeds.
    if(ok&&MoveFileExW(tmp.c_str(),path.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH))return true;
    DeleteFileW(tmp.c_str());
    return false;
}
void join(const std::string&, const std::string&) {} // Windows retains network ownership
bool chime(int percent) {
    if(percent<=0)return true;
    // PlaySound's asynchronous memory must remain alive until playback stops.
    static std::vector<uint8_t> wav;
    PlaySoundW(nullptr,nullptr,0);
    wav=Chime::wave(percent);
    return PlaySoundW(reinterpret_cast<LPCWSTR>(wav.data()),nullptr,SND_MEMORY|SND_ASYNC|SND_NODEFAULT)!=FALSE;
}
void light(int p) {
    brightness = p;
    InvalidateRect(window, nullptr, FALSE);
}
bool linked() {
    return true;
}
std::string info() {
    return "Windows x64   /   Native 800 x 480\nWinHTTP   /   Mouse touch input";
}
} // namespace Device
int WINAPI WinMain(HINSTANCE instance, HINSTANCE, LPSTR cmd, int) {
    // Per-monitor awareness keeps display-size labels, window bounds and input
    // in the same pixel coordinate space when Windows scaling differs by monitor.
    using DpiSetter=BOOL(WINAPI*)(HANDLE);
    auto setDpi=reinterpret_cast<DpiSetter>(GetProcAddress(GetModuleHandleW(L"user32.dll"),"SetProcessDpiAwarenessContext"));
    if(!setDpi||!setDpi(reinterpret_cast<HANDLE>(-4)))SetProcessDPIAware();
    WNDCLASSW w{};
    w.lpfnWndProc = events;
    w.hInstance = instance;
    w.hCursor = LoadCursor(nullptr, IDC_ARROW);
    w.lpszClassName = L"BoerPanel";
    RegisterClassW(&w);
    DWORD style = panelWindowStyle;
    RECT work=workArea();
    loadDesktopPrefs();
    if(std::string(cmd?cmd:"").find("--panel")!=std::string::npos){desktopShell=false;workspaceScale=100;}
    if(std::string(cmd?cmd:"").find("--desktop")!=std::string::npos)desktopShell=true;
    RECT r=fittedWindow(work);
    int ww=r.right-r.left,hh=r.bottom-r.top;
    int sx=std::max<long>(work.left,work.left+(work.right-work.left-ww)/2);
    int sy=std::max<long>(work.top,work.top+(work.bottom-work.top-hh)/2);
    window = CreateWindowExW(WS_EX_APPWINDOW, w.lpszClassName, L"BOER Buddy", style,sx,
                           sy,ww,hh,nullptr,nullptr,instance,
                           nullptr);
    if (!window)
        return 1;
    auto& h = bitmap.bmiHeader;
    h.biSize = sizeof(h);
    h.biWidth = 800;
    h.biHeight = -480;
    h.biPlanes = 1;
    h.biBitCount = 16;
    h.biCompression = BI_BITFIELDS;
    // BITMAPINFO has space for only one color. Supply the three RGB565 masks separately.
    lv_init();
    lv_tick_set_cb([]() -> uint32_t { return GetTickCount(); });
    auto display = lv_display_create(800, 480);
    lv_display_set_flush_cb(display, paint);
    lv_display_set_buffers(display, strip, nullptr, sizeof(strip), LV_DISPLAY_RENDER_MODE_PARTIAL);
    auto pointer = lv_indev_create();
    lv_indev_set_type(pointer, LV_INDEV_TYPE_POINTER);
    lv_indev_set_read_cb(pointer, [](lv_indev_t*, lv_indev_data_t* d) {
        d->point = {px, py};
        d->state = (pendingDown || down) ? LV_INDEV_STATE_PRESSED : LV_INDEV_STATE_RELEASED;
        d->continue_reading = pendingDown && !down;
        pendingDown = false;
    });
    App::start();
    ShowWindow(window, SW_SHOW);
    MSG msg{};
    for (;;) {
        while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE)) {
            if (msg.message == WM_QUIT) {
                Net::shutdown();
                return 0;
            }
            TranslateMessage(&msg);
            DispatchMessageW(&msg);
        }
        App::tick();
        lv_timer_handler();
        Sleep(5);
    }
}
#endif




