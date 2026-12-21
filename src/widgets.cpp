#include "widgets.hpp"
#include <deque>
namespace UI {
namespace {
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
    lv_label_set_text(o, text.c_str());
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
    int width = lv_text_get_width(s.c_str(), s.size(), font(size), 0);
    if (i)
        icon(o, s.empty() ? (w - 24) / 2 : std::max(6, (w - width - 33) / 2), (h - 24) / 2, i, text);
    if (!s.empty()) {
        int offset = i ? 33 : 0;
        label(o, offset + 3, (h - font(size)->line_height) / 2, w - 6 - offset, s, size, text,
              LV_TEXT_ALIGN_CENTER);
    }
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
    static const char* lines[] = {"     ##     ", "      #     ", "  ########  ", " ########## ",
                                  "##        ##", "##  #  #  ##", "##  #  #  ##", " #        # ",
                                  "  ########  ", "    ####    "};
    for (int j = 0; j < 10; j++)
        for (int i = 0; i < 12;) {
            if (lines[j][i] != '#') {
                i++;
                continue;
            }
            int a = i++;
            while (i < 12 && lines[j][i] == '#')
                i++;
            rect(p, 24 + a * 3, 13 + 3 * j, 3 * (i - a), 3, j == 0 ? 0xf39dff : violet);
        }
    auto l = label(p, 72, 13, 0, "BOER", 24);
    lv_obj_set_style_text_letter_space(l, 2, 0);
    label(p, 157, 13, 0, "AI", 24, violet);
}
} // namespace UI
