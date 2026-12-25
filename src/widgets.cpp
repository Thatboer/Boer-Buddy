#include "widgets.hpp"
#include <deque>
#include <algorithm>
#include <cmath>
namespace UI {
namespace {
int activeTheme=0;
// Stable theme IDs: stored settings and deck-color IDs must never be reordered.
constexpr Color primary[]={0x8f00ff,0x2359ee,0x167f50,0xc33342,0x8b6802,0xa84b08,0x006e9d,0xa52e75,0x46546a,0x7954b9,0x507a10,0x8b4329};
constexpr Color bright[]={0xbf8aff,0x72a1ff,0x88e5af,0xff6673,0xffdc24,0xffa12c,0x26dcff,0xff82cf,0xaeb9ca,0xe8c7ff,0xcaeb38,0xd39a70};
constexpr float hues[]={274,221,148,354,49,29,194,326,220,285,83,18};
const char* themeNames[]={"Electric Violet","Blue","Green","Red","Yellow","Orange","Cyan","Rose","Slate","Lavender","Lime","Copper"};
// Each material family has intentionally distinct dark surfaces.  This is
// especially important for the three adjacent cool choices: Green is leaf,
// Cyan is blue-cyan, and Blue is navy. Slate remains neutral and copper muted.
constexpr Color surfaces[themeCount][4]={
    {bg,panel,soft,stroke},
    {0x071120,0x101e3a,0x1b2c4c,0x2c3c65},
    {0x08180f,0x14261e,0x1e3829,0x2a4a39},
    {0x190b11,0x2a171d,0x3d2028,0x542d36},
    {0x181406,0x2b2412,0x3d3219,0x534425},
    {0x190d06,0x2d1a10,0x402819,0x593b25},
    {0x06151e,0x0c2534,0x13384a,0x205267},
    {0x1a0b1a,0x2e1730,0x422241,0x5b3157},
    {0x0d1218,0x20262e,0x2f3741,0x434c59},
    {0x171122,0x2d233b,0x40334f,0x57436a},
    {0x111906,0x222b13,0x33401c,0x47582a},
    {0x1a100c,0x2a1c16,0x3a2a21,0x4c382c},
};
std::deque<Fn> actions;
std::deque<lv_image_dsc_t> images;
const lv_font_t* font(int n) {
    switch (n) {
    case 14:
        return &lv_font_montserrat_14;
    case 20:
        return &lv_font_montserrat_20;
    case 24:
        return &lv_font_montserrat_24;
    case 32:
        return &lv_font_montserrat_32;
    case 48:
        return &lv_font_montserrat_48;
    default:
        return &lv_font_montserrat_16;
    }
}
} // namespace
void setTheme(int index){activeTheme=std::clamp(index,0,themeCount-1);}
int themeIndex(){return activeTheme;}
const char* themeName(int index){return themeNames[std::clamp(index,0,themeCount-1)];}
Color themeSwatch(int index){return bright[std::clamp(index,0,themeCount-1)];}
Color themeColor(Color c) {
    if(!activeTheme || c>0xffffff || c==good || c==bad || c==fg || c==dim) return c;
    if(c==accent) return primary[activeTheme];
    if(c==violet) return bright[activeTheme];
    if(c==bg) return surfaces[activeTheme][0];
    if(c==panel) return surfaces[activeTheme][1];
    if(c==soft) return surfaces[activeTheme][2];
    if(c==stroke) return surfaces[activeTheme][3];
    // Recolour the purple surfaces and accents, not actual status colours or artwork.
    float r=((c>>16)&255)/255.f,g=((c>>8)&255)/255.f,b=(c&255)/255.f;
    float high=std::max({r,g,b}),low=std::min({r,g,b}),d=high-low;
    if(d<.025f || high<=0) return c;
    float h=high==r?60.f*fmodf((g-b)/d,6.f):high==g?60.f*((b-r)/d+2):60.f*((r-g)/d+4);
    if(h<0)h+=360;
    if(h<239||h>321) return c;
    h=hues[activeTheme]+(h-274)*.22f;
    if(h>=360)h-=360;if(h<0)h+=360;
    // Slate is intentionally neutral steel, lavender soft and light, copper earthy and subdued.
    float chroma=activeTheme==8?d*.20f:activeTheme==9?d*.50f:activeTheme==11?d*.64f:d;
    if(activeTheme==9){low=std::min(1.f-chroma,low+(d-chroma)*.46f);}
    else if(activeTheme==8||activeTheme==11){low=std::min(1.f-chroma,low+(d-chroma)*.28f);}
    d=chroma;
    float x=d*(1-fabsf(fmodf(h/60.f,2.f)-1));float nr=0,ng=0,nb=0;
    switch(int(h/60)){case 0:nr=d;ng=x;break;case 1:nr=x;ng=d;break;case 2:ng=d;nb=x;break;
    case 3:ng=x;nb=d;break;case 4:nr=x;nb=d;break;default:nr=d;nb=x;}
    return (Color((nr+low)*255+.5f)<<16)|(Color((ng+low)*255+.5f)<<8)|Color((nb+low)*255+.5f);
}
std::string displayText(const std::string& s, int size) {
    std::string result;
    result.reserve(s.size());
    auto f = font(size);
    for (size_t i=0; i<s.size();) {
        unsigned char first = static_cast<unsigned char>(s[i]);
        if (first < 128) {
            if (first == '\t') result += "    ";
            else if (first == '\n' || first >= 32) result += static_cast<char>(first);
            ++i;
            continue;
        }
        unsigned count = first >= 0xf0 && first <= 0xf4 ? 4 : first >= 0xe0 && first < 0xf0 ? 3 :
                         first >= 0xc2 && first < 0xe0 ? 2 : 0;
        if (!count) { result += '?'; ++i; continue; }
        // A streamed response can end in the middle of a codepoint. Wait for the next fragment.
        if (i+count > s.size()) break;
        uint32_t cp = first & (count==2 ? 0x1f : count==3 ? 0x0f : 0x07);
        bool valid=true;
        for (unsigned k=1;k<count;k++) {
            unsigned char part=static_cast<unsigned char>(s[i+k]);
            if ((part & 0xc0) != 0x80) {valid=false; break;}
            cp=(cp<<6)|(part&0x3f);
        }
        if (!valid || (count==3 && cp<0x800) || (count==4 && cp<0x10000) ||
            (cp>=0xd800 && cp<=0xdfff) || cp>0x10ffff) {result+='?';++i;continue;}
        const size_t start=i; i+=count;
        if (cp==0x2018 || cp==0x2019 || cp==0x201b || cp==0x2032) result += "'";
        else if (cp==0x201c || cp==0x201d || cp==0x201e || cp==0x2033) result += '"';
        else if ((cp>=0x2010 && cp<=0x2015) || cp==0x2212) result+='-';
        else if (cp==0x2026) result+="...";
        else if (cp==0x2022) result+="*";
        else if (cp==0xa0 || (cp>=0x2000 && cp<=0x200a) || cp==0x202f || cp==0x205f || cp==0x3000) result+=' ';
        else if ((cp>=0x200b && cp<=0x200f) || cp==0x2060 || cp==0xfe0e || cp==0xfe0f || cp==0xfeff) continue;
        else {
            lv_font_glyph_dsc_t glyph{};
            if (lv_font_get_glyph_dsc(f,&glyph,cp,0) && !glyph.is_placeholder)
                result.append(s,start,count);
            else {
                // Preserve common Latin words when the display font lacks an accent.
                const char* replacement=nullptr;
                if (cp>=0xc0 && cp<=0xc5) replacement="A";
                else if (cp>=0xe0 && cp<=0xe5) replacement="a";
                else if (cp==0xc7) replacement="C"; else if (cp==0xe7) replacement="c";
                else if (cp>=0xc8 && cp<=0xcb) replacement="E"; else if (cp>=0xe8 && cp<=0xeb) replacement="e";
                else if (cp>=0xcc && cp<=0xcf) replacement="I"; else if (cp>=0xec && cp<=0xef) replacement="i";
                else if (cp==0xd1) replacement="N"; else if (cp==0xf1) replacement="n";
                else if ((cp>=0xd2 && cp<=0xd6)||cp==0xd8) replacement="O";
                else if ((cp>=0xf2 && cp<=0xf6)||cp==0xf8) replacement="o";
                else if (cp>=0xd9 && cp<=0xdc) replacement="U"; else if (cp>=0xf9 && cp<=0xfc) replacement="u";
                else if (cp==0xdd || cp==0x178) replacement="Y"; else if (cp==0xfd || cp==0xff) replacement="y";
                else if (cp==0xc6) replacement="AE"; else if (cp==0xe6) replacement="ae";
                else if (cp==0xdf) replacement="ss";
                else if (cp>=0x300 && cp<=0x36f) continue; // unsupported combining mark
                result += replacement ? replacement : "?";
            }
        }
    }
    return result;
}
Obj reset() {
    auto p = lv_screen_active();
    lv_obj_clean(p);
    actions.clear();
    images.clear();
    lv_obj_remove_style_all(p);
    lv_obj_remove_flag(p, LV_OBJ_FLAG_SCROLLABLE);
    fill(p, bg);
    return p;
}
void fill(Obj o, Color c) {
    lv_obj_set_style_bg_color(o, col(c), 0);
    lv_obj_set_style_bg_opa(o, c == clear ? 0 : 255, 0);
}
void outline(Obj o, Color c) {
    lv_obj_set_style_border_width(o, 1, 0);
    lv_obj_set_style_border_color(o, col(c), 0);
}
Obj rect(Obj p, int x, int y, int w, int h, Color c, int r) {
    auto o = lv_obj_create(p);
    lv_obj_remove_style_all(o);
    lv_obj_remove_flag(o, lv_obj_flag_t(LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE));
    lv_obj_set_pos(o, x, y);
    lv_obj_set_size(o, w, h);
    fill(o, c);
    if (r)
        lv_obj_set_style_radius(o, r, 0);
    return o;
}
Obj label(Obj p, int x, int y, int w, const std::string& text, int size, Color c, lv_text_align_t a,
          bool wrap) {
    auto o = lv_label_create(p);
    lv_obj_remove_flag(o, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_style_text_font(o, font(size), 0);
    lv_obj_set_style_text_color(o, col(c), 0);
    lv_obj_set_style_text_align(o, a, 0);
    lv_obj_set_pos(o, x, y);
    lv_obj_set_width(o, w ? w : LV_SIZE_CONTENT);
    lv_label_set_long_mode(o, wrap ? LV_LABEL_LONG_WRAP : LV_LABEL_LONG_DOT);
    if (!wrap)
        lv_obj_set_height(o, font(size)->line_height);
    lv_label_set_text(o, displayText(text,size).c_str());
    return o;
}
Obj icon(Obj p, int x, int y, Image src, Color c) {
    auto& d = images.emplace_back();
    d.header.magic = LV_IMAGE_HEADER_MAGIC;
    d.header.cf = LV_COLOR_FORMAT_A8;
    d.header.w = 24;
    d.header.h = 24;
    d.header.stride = 24;
    d.data_size = 576;
    d.data = src;
    auto o = lv_image_create(p);
    lv_image_set_src(o, &d);
    lv_obj_set_pos(o, x, y);
    lv_obj_set_style_image_recolor(o, col(c), 0);
    lv_obj_set_style_image_recolor_opa(o, 255, 0);
    return o;
}
void bind(Obj o, Fn f, lv_event_code_t code) {
    lv_obj_add_flag(o, LV_OBJ_FLAG_CLICKABLE);
    auto& a = actions.emplace_back(std::move(f));
    lv_obj_add_event_cb(
        o, [](lv_event_t* e) { (*static_cast<Fn*>(lv_event_get_user_data(e)))(); }, code, &a);
}
Obj button(Obj p, int x, int y, int w, int h, const std::string& s, Fn f, Color c, Image i, Color text,
           int size) {
    auto o = rect(p, x, y, w, h, c, 13);
    lv_obj_set_style_bg_opa(o, 255, LV_STATE_PRESSED);
    lv_obj_set_style_bg_color(o, col(c == accent ? 0xa94aff : 0x493469), LV_STATE_PRESSED);
    if (f)
        bind(o, std::move(f));
    auto visible = displayText(s,size);
    int width = lv_text_get_width(visible.c_str(), visible.size(), font(size), 0);
    // Treat glyph and copy as one centered group. Reserve the icon gap only
    // when needed and clamp long copy to the available button interior.
    const int gap = 8, pad = 8, glyphWidth = i ? 24 : 0;
    const int reserve = i && !s.empty() ? glyphWidth + gap : glyphWidth;
    const int textWidth = s.empty() ? 0 : std::clamp(width, 1, std::max(1, w - 2 * pad - reserve));
    const int groupWidth = reserve + textWidth;
    const int left = std::max(0, (w - groupWidth) / 2);
    if (i) icon(o, left, (h - 24) / 2, i, text);
    if (!s.empty())
        label(o, left + reserve, (h - font(size)->line_height) / 2, textWidth, s, size, text,
              LV_TEXT_ALIGN_CENTER);
    return o;
}
Obj list(Obj p, int x, int y, int w, int h) {
    auto o = rect(p, x, y, w, h, clear);
    lv_obj_add_flag(o, lv_obj_flag_t(LV_OBJ_FLAG_SCROLLABLE | LV_OBJ_FLAG_CLICKABLE));
    lv_obj_set_scroll_dir(o, LV_DIR_VER);
    lv_obj_set_scrollbar_mode(o, LV_SCROLLBAR_MODE_AUTO);
    lv_obj_set_style_width(o, 4, LV_PART_SCROLLBAR);
    lv_obj_set_style_bg_color(o, col(violet), LV_PART_SCROLLBAR);
    lv_obj_set_style_bg_opa(o, 190, LV_PART_SCROLLBAR);
    return o;
}
void logo(Obj p) {
    label(p,24,15,0,"BOER Buddy",24,fg);
}
} // namespace UI

