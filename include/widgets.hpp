#pragma once
#include <lvgl.h>
#include <functional>
#include <string>
#include "icons.hpp"
namespace UI {
using Obj = lv_obj_t*;
using Fn = std::function<void()>;
using Image = const unsigned char*;
using Color = unsigned;
constexpr Color bg = 0x0d0918, panel = 0x1d162e, soft = 0x2a2141, stroke = 0x382952, accent = 0x8f00ff,
                violet = 0xbf8aff, fg = 0xf9f6ff, dim = 0xb3a8c9, good = 0x60e4bb, bad = 0xff779d,
                clear = 0x1000000;
constexpr int themeCount=12;
// Rainbow presentation only; saved theme IDs and deck selections are stable.
inline constexpr int themeDisplayOrder[themeCount]={3,11,5,4,10,2,6,1,0,9,7,8};
void setTheme(int index);
int themeIndex();
const char* themeName(int index);
Color themeColor(Color c);
Color themeSwatch(int index);
inline lv_color_t col(Color c) { return lv_color_hex(themeColor(c)); }
// Display-only conversion for the small built-in fonts. Raw messages remain unchanged.
std::string displayText(const std::string& s, int size = 16);
Obj reset();
void fill(Obj o, Color c);
void outline(Obj o, Color c);
Obj rect(Obj p, int x, int y, int w, int h, Color c, int r = 0);
Obj label(Obj p, int x, int y, int w, const std::string& s, int size = 16, Color c = fg,
          lv_text_align_t a = LV_TEXT_ALIGN_LEFT, bool wrap = false);
Obj icon(Obj p, int x, int y, Image i, Color c);
void bind(Obj o, Fn f, lv_event_code_t code = LV_EVENT_CLICKED);
Obj button(Obj p, int x, int y, int w, int h, const std::string& s, Fn f, Color c = panel,
           Image i = nullptr, Color text = fg, int size = 16);
Obj list(Obj p, int x, int y, int w, int h);
void logo(Obj p);
} // namespace UI

