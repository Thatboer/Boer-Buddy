#include "assistant.hpp"
#include "widgets.hpp"
#include <algorithm>
#include <cstdio>
#include <ctime>
#include <cmath>
namespace App {
namespace {
using namespace UI;
using std::string;
using std::to_string;
enum Page {
    Desk,
    Chat,
    Focus,
    Music,
    System,
    SettingsPage,
    Server,
    Companion,
    Wireless,
    Display,
    Diagnostics,
    History,
    Models,
    States,
    Editor,
    Asleep,
    Saver,
    Appearance,
    Backends,
    SkinEditor, ThemePage, DeckPage, DeckEdit
};
const char* names[] = {"Desk",    "Chat",      "Focus",  "Music",   "System",      "Settings",
                       "AI connections", "Companion", "Wi-Fi",  "Display", "Diagnostics", "History",
                       "Models",  "States",    "Editor", "Sleep",   "Saver", "Characters", "AI backends", "Skin preview", "Theme", "Deck", "Edit deck"};
const char* characters[] = {"BOER Robot", "Yellow Duck", "Moon Cat", "Custom skin"};
const char* moods[] = {"Idle", "Listening", "Processing", "Speaking", "Disconnected", "Error"};
Image tabs[] = {Icon::desk, Icon::chat, Icon::focus, Icon::music, Icon::monitor};
Assistant ai;
Settings& cfg = ai.cfg;
Page current = Desk, back = Desk, resume = Desk, stateReturn = Diagnostics;
Mood preview = Mood::Idle;
bool dirty = true;
Obj focusProgress=nullptr;
#ifndef ARDUINO
bool draftSlim = false, skinApplied = false, skinDirty = false;
string draftSkinName;
#endif
int previousTab = -1;
int deckSlot=-1;
Obj saverDigits[4][7]{}, saverDate=nullptr,saverInfo=nullptr;
unsigned lastTouch = 0, lastFrame = 0, lastSec = 0, frames = 0, fps = 0;
string draft, fieldName, initial, ssid, password;
bool secret = false;
std::function<bool(string)> accept;
Obj root = nullptr, mini = nullptr, art = nullptr, ta = nullptr, toast = nullptr, toastLabel = nullptr,
    chatList = nullptr, reply = nullptr, countdown = nullptr, stateLabel = nullptr, dateLabel = nullptr,
    clockLabel = nullptr, frameLabel = nullptr;
Obj bars[3]{}, percents[3]{};
struct Timer {
    int minutes[2] = {25, 5};
    int mode = 0;
    bool running = false;
    unsigned remaining = 1500000, anchor = 0;
    void reset() {
        running = false;
        remaining = minutes[mode] * 60000;
    }
    unsigned left() const {
        auto elapsed = lv_tick_get() - anchor;
        return running ? (elapsed < remaining ? remaining - elapsed : 0) : remaining;
    }
    void adjust(int delta) {
        unsigned before = left();
        int nextMinutes = std::clamp(minutes[mode] + delta, 1, 95);
        int appliedDelta = nextMinutes - minutes[mode];
        minutes[mode] = nextMinutes;
        remaining = unsigned(std::clamp<int64_t>(
            int64_t(before) + int64_t(appliedDelta) * 60000, 1000,
            int64_t(nextMinutes) * 60000));
        anchor = lv_tick_get();
    }
    void toggle(){
        if(running){remaining=left();running=false;}
        else {if(!remaining)reset();running=true;anchor=lv_tick_get();}
    }
    string value() const {
        unsigned seconds = (left() + 999) / 1000;
        char b[16];
        snprintf(b, sizeof(b), "%02u:%02u", seconds / 60, seconds % 60);
        return b;
    }
} timer;
void go(Page p) {
#ifndef ARDUINO
    bool discardedSkin=false;
    if (current == SkinEditor && p != SkinEditor && !(p == Editor && back == SkinEditor) && !skinApplied) {
        discardedSkin=skinDirty; skinDirty=false;
        Device::loadSkin();
        Scene::setSlim(cfg.skinSlim);
        if(cfg.character == 3 && !Scene::hasSkin()) cfg.character=0;
        Scene::setCharacter(cfg.character);
    }
#endif
    if (current != p)
        ai.notice.clear();
    current = p;
#ifndef ARDUINO
    if(discardedSkin)ai.notify("Unsaved avatar edits discarded");
#endif
#ifdef _WIN32
    if((p==Music||p==System||p==Companion||p==DeckPage)&&!ai.hostOnline){
        if(Device::startCompanion()){ai.hostAt=lv_tick_get();}
        else ai.notify("PC link missing: extract the full ZIP");
    }
#endif
    dirty = true;
    lastTouch = lv_tick_get();
}
string avatarName(int i) { return i==3 ? cfg.skinName : characters[std::clamp(i,0,2)]; }
void save() {
    if (!Device::save(cfg))
        ai.notify("Settings could not be saved");
}
void refresh() {
    dirty = true;
}
void clockText(string& clock, string& day, int& hour, int& minute) {
    time_t now = time(nullptr);
    if (now < 1600000000) {
        clock = "--:--";
        day = "Waiting for time";
        hour = minute = 0;
        return;
    }
    if (!cfg.localTime)
        now += cfg.utcMinutes * 60;
    std::tm t = cfg.localTime ? *localtime(&now) : *gmtime(&now);
    char b[64];
    strftime(b, sizeof(b), "%H:%M", &t);
    clock = b;
    strftime(b, sizeof(b), "%a, %d %b", &t);
    day = b;
    hour = t.tm_hour;
    minute = t.tm_min;
}
void updateClock(bool paint) {
    static string last;
    string clock, date;
    int h, m;
    clockText(clock, date, h, m);
    if (!paint && clock == last)
        return;
    last = clock;
    if (art) {
        auto img =
            Scene::render(lv_tick_get(), current == States ? preview : ai.mood, h, m, clock != "--:--");
        if (img)
            lv_image_set_src(art, img);
        lv_obj_invalidate(art);
    }
    if (dateLabel)
        lv_label_set_text(dateLabel, date.c_str());
    if (clockLabel)
        lv_label_set_text(clockLabel, clock.c_str());
}
void scene() {
    art = lv_image_create(root);
    lv_obj_set_pos(art, 0, 56);
    dateLabel = label(root, 32, 169, 201, "", 20, 0xe7d9ff);
}
void sleep(bool saver = false) {
    if (ai.recording)
        return;
    resume = current == Editor ? back : current;
    go(saver ? Saver : Asleep);
    Device::light(saver ? std::min(48, cfg.brightness) : 0);
}
void wake() {
    if (current == Asleep || current == Saver) {
        Device::light(cfg.brightness);
        go(resume);
    }
}
void header() {
    logo(root);
    if (current != Desk && current != States)
        clockLabel = label(root, 216, 18, 78, "", 16, dim);
    auto status = rect(root, 384, 6, 206, 44, clear, 10);
    label(status, 2, 13, 184, !cfg.demo && cfg.provider == "ChatGPT" && ai.connected ? "Using ChatGPT plan" : ai.status, 14,
          cfg.demo       ? 0xd5b7ff
          : ai.connected ? good
                         : bad,
          LV_TEXT_ALIGN_RIGHT);
    rect(status, 194, 18, 8, 8, cfg.demo ? violet : ai.connected ? good : bad, 4);
    bind(status, [] { go(Server); });
    button(
        root, 601, 4, 48, 48, "", [] { go(Wireless); }, clear, Icon::wifi, Device::linked() ? fg : bad);
    button(root, 657, 4, 48, 48, "", [] { sleep(true); }, clear, Icon::moon);
    rect(root, 716, 17, 1, 22, stroke);
    button(
        root, 731, 4, 48, 48, "", [] { go(SettingsPage); }, clear, Icon::settings,
        current >= SettingsPage ? violet : fg);
    rect(root, 0, 55, 800, 1, 0x25193c);
}
void nav() {
    rect(root,0,413,800,67,0x100c1f);
    rect(root,0,413,800,1,stroke);
    const Page pages[]={Desk,Chat,Focus,Music,System,DeckPage};
    const Image icons[]={Icon::desk,Icon::chat,Icon::focus,Icon::music,Icon::monitor,Icon::spark};
    for(int i=0;i<6;i++){
        int x=7+i*132;Page p=pages[i];
        bool on=current==p||(current==History&&p==Chat)||(current==DeckEdit&&p==DeckPage);
        auto b=button(root,x,419,126,55,names[p],[p]{go(p);},on?0x281443:clear,icons[i],on?0xd3abff:dim,14);
        if(on){rect(root,x+30,413,66,3,accent,1);lv_obj_set_style_bg_grad_color(b,col(0x1a102d),0);lv_obj_set_style_bg_grad_dir(b,LV_GRAD_DIR_VER,0);}
    }
}
void title(const string& text, Page from = Desk, bool arrow = false) {
    if (arrow)
        button(root, 22, 67, 48, 48, "", [from] { go(from); }, panel, Icon::back);
    label(root, arrow ? 86 : 28, 76, 370, text, 24);
}
void edit(string name, string value, std::function<bool(string)> cb, bool mask = false) {
    if (ai.busy && name != "Message") {
        ai.notify("Wait for the current reply");
        return;
    }
    fieldName = name;
    initial = value;
    secret = mask;
    accept = std::move(cb);
    back = current;
    go(Editor);
}
void compose() {
    if (ai.busy) {
        ai.notify("Wait for the current reply");
        return;
    }
    edit("Message", draft, [](string s) {
        if (s.find_first_not_of(" \t\r\n") == string::npos) {
            ai.notify("Enter a message");
            return false;
        }
        if (!cfg.demo && cfg.provider == "ChatGPT" && !ai.connected) {
            draft = s;
            ai.notify("Connect your ChatGPT account first");
            return false;
        }
        draft.clear();
        ai.ask(s);
        go(Chat);
        return true;
    });
}
void sendEdit() {
    if (!ta || current != Editor)
        return;
    string text = lv_textarea_get_text(ta);
    if (accept(text) && current == Editor)
        go(back);
}
void cancelEdit() {
    if (fieldName == "Message" && ta)
        draft = lv_textarea_get_text(ta);
    go(back);
}
void keyboard() {
    button(root, 22, 15, 48, 48, "", cancelEdit, panel, Icon::close);
    label(root, 86, 24, 450, fieldName == "Message" ? "Ask BOER" : fieldName, 24);
    button(root, 615, 15, 160, 48, fieldName == "Message" ? "Send" : "Apply", sendEdit, accent,
           Icon::send);
    ta = lv_textarea_create(root);
    lv_obj_set_pos(ta, 24, 81);
    lv_obj_set_size(ta, 752, 82);
    lv_textarea_set_max_length(ta, fieldName == "Message" ? 768
                                   : fieldName == "SSID"  ? 32
                                   : secret               ? 63
                                                          : 192);
    lv_textarea_set_password_mode(ta, secret);
    lv_textarea_set_password_show_time(ta, 0);
    lv_textarea_set_one_line(ta, fieldName != "Message");
    lv_obj_set_height(ta, 82);
    lv_obj_set_style_pad_all(ta, 15, 0);
    lv_obj_set_style_radius(ta, 12, 0);
    lv_obj_set_style_text_font(ta, &lv_font_montserrat_20, 0);
    lv_obj_set_style_text_color(ta, col(fg), 0);
    fill(ta, panel);
    outline(ta, violet);
    lv_obj_set_style_border_width(ta, 2, LV_PART_CURSOR);
    lv_obj_set_style_border_side(ta, LV_BORDER_SIDE_LEFT, LV_PART_CURSOR);
    lv_obj_set_style_border_color(ta, col(violet), LV_PART_CURSOR);
    lv_obj_add_state(ta, LV_STATE_FOCUSED);
    lv_textarea_set_text(ta, initial.c_str());
    initial.clear();
    auto kb = lv_keyboard_create(root);
    lv_obj_set_size(kb, 800, 298);
    lv_obj_align(kb, LV_ALIGN_BOTTOM_MID, 0, 0);
    lv_obj_set_style_pad_all(kb, 12, 0);
    lv_obj_set_style_pad_gap(kb, 6, 0);
    lv_obj_set_style_text_font(kb, &lv_font_montserrat_20, LV_PART_ITEMS);
    lv_obj_set_style_bg_opa(kb, 255, LV_PART_ITEMS);
    lv_obj_set_style_radius(kb, 8, LV_PART_ITEMS);
    lv_obj_set_style_text_color(kb, col(fg), LV_PART_ITEMS);
    lv_obj_set_style_bg_color(kb, col(soft), LV_PART_ITEMS);
    lv_obj_set_style_bg_color(kb, col(accent), LV_PART_ITEMS | LV_STATE_PRESSED);
    lv_obj_set_style_bg_color(kb, col(0x432269), LV_PART_ITEMS | LV_STATE_CHECKED);
    lv_keyboard_set_textarea(kb, ta);
    bind(kb, sendEdit, LV_EVENT_READY);
    bind(kb, cancelEdit, LV_EVENT_CANCEL);
    bind(ta, sendEdit, LV_EVENT_READY);
}
void command() {
    auto ask = rect(root, 24, 348, 536, 53, panel, 15);
    outline(ask, 0x483361);
    icon(ask, 17, 13, Icon::keyboard, violet);
    stateLabel = label(ask, 56, 15, 413,
                       ai.busy         ? moods[int(ai.mood)]
                       : draft.empty() ? std::string("Ask ") + avatarName(cfg.character) + "..."
                                       : draft,
                       16, ai.busy ? violet : dim);
    icon(ask, 488, 13, Icon::send, dim);
    bind(ask, compose);
    auto ptt = button(root, 574, 348, 202, 53, "Hold to talk", {}, accent, Icon::mic);
    lv_obj_set_style_bg_grad_color(ptt, col(0x7013df), 0);
    lv_obj_set_style_bg_grad_dir(ptt, LV_GRAD_DIR_HOR, 0);
    lv_obj_add_flag(ptt, LV_OBJ_FLAG_PRESS_LOCK);
    bind(
        ptt,
        [] {
            ai.press();
            if (ai.recording && stateLabel)
                lv_label_set_text(stateLabel, ai.recordingReady ? "Listening" : "Starting microphone...");
        },
        LV_EVENT_PRESSED);
    auto stop = [] {
        if (!ai.recording)
            return;
        ai.release();
        if (cfg.demo)
            go(Chat);
        else
            refresh();
    };
    bind(ptt, stop, LV_EVENT_RELEASED);
    bind(ptt, stop, LV_EVENT_PRESS_LOST);
}
void desk() {
    scene();
    auto hit = rect(root, 291, 91, 228, 224, clear);
    bind(hit, [] { go(Chat); });
    if (ai.mood != Mood::Idle && !ai.busy) {
        auto tag = rect(root, 607, 65, 166, 32, 0x241442, 10);
        label(tag, 4, 8, 158, moods[int(ai.mood)], 14, ai.mood == Mood::Error ? bad : violet,
              LV_TEXT_ALIGN_CENTER);
    }
    command();
}
void chat() {
    auto avatar = lv_image_create(root);
    lv_image_set_src(avatar, Scene::avatar(lv_tick_get(), ai.mood));
    lv_obj_set_pos(avatar, 23, 62);
    mini = avatar;
    label(root, 98, 76, 310, "Conversation", 24);
    button(root, 438, 68, 159, 46, "History", [] { go(History); }, panel, Icon::history);
    button(root, 608, 68, 168, 46, "New chat", [] { ai.newChat(); }, soft, Icon::plus);
    if (ai.chat().empty()) {
        icon(root, 388, 138, Icon::spark, violet);
        label(root, 40, 173, 720, "How can I help?", 24, fg, LV_TEXT_ALIGN_CENTER);
        label(root, 40, 211, 720,
              cfg.demo ? "Simulation mode / Sample replies"
              : !ai.connected ? ai.status
              : cfg.provider + " / " + ai.modelLabel(cfg.model),
              16, dim, LV_TEXT_ALIGN_CENTER);
        if (!cfg.demo && !ai.connected)
            button(root, 242, 270, 316, 48, "Check AI connection", [] { go(Server); }, accent, Icon::right);
        else {
            button(root, 119, 269, 270, 46, "Help me focus", [] {
                draft = "Help me focus";
                compose();
            }, panel, Icon::spark);
            button(root, 411, 269, 270, 46, "Explain a topic", [] {
                draft = "Explain ";
                compose();
            }, panel, Icon::chat);
        }
    } else {
        chatList = list(root, 24, 126, 752, 209);
        int y = 2;
        for (auto& m : ai.chat()) {
            auto b = rect(chatList, m.user ? 120 : 2, y, 618, 48, m.user ? 0x412070 : panel, 14);
            auto l = label(b, 16, 13, 586, m.text.empty() ? "Thinking..." : m.text, 16, fg,
                           LV_TEXT_ALIGN_LEFT, true);
            lv_obj_set_style_text_line_space(l, 4, 0);
            lv_obj_update_layout(l);
            int h = lv_obj_get_height(l) + 26;
            lv_obj_set_height(b, h);
            y += h + 10;
            if (!m.user)
                reply = l;
        }
        lv_obj_update_layout(chatList);
        lv_obj_scroll_to_y(chatList, y, LV_ANIM_OFF);
    }
    command();
}
void history() {
    title("Recent chats", Chat, true);
    auto l = list(root, 24, 126, 752, 270);
    int i = 0;
    for (auto& c : ai.chats) {
        auto b = rect(l, 0, 58 * i, 738, 50, panel, 12);
        label(b, 16, 15, 634, c.empty() ? "New conversation" : c.front().text, 16, !i ? violet : fg);
        icon(b, 686, 13, Icon::right, violet);
        bind(b, [i] {
            if (ai.busy) {
                ai.notify("Chat is active");
                return;
            }
            std::swap(ai.chats[0], ai.chats[i]);
            go(Chat);
        });
        i++;
    }
}
void focus() {
    title("Focus timer");
    for(int i=0;i<2;i++) button(root,500+140*i,68,136,46,i?"Break":"Focus",[i]{
        if(timer.mode!=i){timer.mode=i;timer.reset();refresh();}
    },timer.mode==i?soft:panel,nullptr,timer.mode==i?violet:dim);
    auto card=rect(root,24,131,752,264,panel,18);
    outline(card,stroke);
    countdown=label(card,100,20,552,timer.value(),48,fg,LV_TEXT_ALIGN_CENTER);
    label(card,100,78,552,timer.running?"Session running":timer.mode?"Break duration":"Focus duration",16,dim,LV_TEXT_ALIGN_CENTER);
    auto progress=rect(card,120,106,512,5,soft,3);
    unsigned max=unsigned(timer.minutes[timer.mode])*60000;
    focusProgress=rect(progress,0,0,std::max(1,int(std::min<uint64_t>(512,(uint64_t(timer.left())*512/max)))),5,violet,3);
    const int amounts[]={-10,-5,-1,1,5,10};
    for(int i=0;i<6;i++){
        int delta=amounts[i];string caption=(delta>0?"+":"")+to_string(delta)+" min";
        button(card,17+i*120,126,116,48,caption,[delta]{timer.adjust(delta);refresh();},delta>0?soft:0x21192f,nullptr,delta>0?violet:dim);
    }
    button(card,151,190,284,56,timer.running?"Pause":timer.remaining?"Start":"Restart",[]{timer.toggle();refresh();},accent,timer.running?Icon::pause:Icon::play);
    button(card,451,190,150,56,"Reset",[]{timer.reset();refresh();},soft);
}
string playerName(string source) {
    // Display recognizable player names while keeping the original Windows ID for switching.
    auto slash = source.find_last_of("/\\");
    if (slash != string::npos) source.erase(0, slash + 1);
    string lower = source;
    for (char& c : lower) if (c >= 'A' && c <= 'Z') c += 'a' - 'A';
    if (lower.find("spotify") != string::npos) return "Spotify";
    if (lower.find("zunemusic") != string::npos) return "Media Player";
    if (lower == "chrome.exe") return "Chrome";
    if (lower == "msedge.exe") return "Microsoft Edge";
    if (lower == "firefox.exe") return "Firefox";
    if (lower == "vlc.exe") return "VLC";
    auto package = source.find('_');
    if (package != string::npos) source.resize(package);
    if (lower.size() > 4 && lower.substr(lower.size()-4) == ".exe" && source.size() > 4)
        source.resize(source.size()-4);
    return source.empty() ? "PC media" : source;
}
void music() {
    title("Music");
#ifdef _WIN32
    if(!ai.hostOnline) {
        button(root,516,66,260,48,"Reconnect PC link",[]{
            if(Device::startCompanion()){ai.hostAt=lv_tick_get();ai.notify("Starting PC music link");}
            else ai.notify("BOER-PC.exe is missing");
        },accent,Icon::music);
    } else
#endif
    button(
        root, 516, 66, 260, 48, ai.companion, [] { go(Companion); }, panel, Icon::right,
        ai.hostOnline ? violet : dim);
    auto card = rect(root, 24, 131, 752, 264, panel, 18);
    outline(card, stroke);
    auto cover = rect(card, 22, 22, 220, 220, 0x301662, 16);
    lv_obj_set_style_bg_grad_color(cover, col(0x7500c4), 0);
    lv_obj_set_style_bg_grad_dir(cover, LV_GRAD_DIR_VER, 0);
    const bool active = ai.hostOnline && ai.mediaReady && !ai.track.empty() &&
        ai.track != "Nothing playing" && ai.track != "No player" && ai.track != "Player offline";
    const char* state = !ai.hostOnline ? "Connecting" : !ai.mediaReady ? "Limited controls" :
        !active ? "No active player" : ai.playing ? "Playing" : "Paused";
    bool hasArtwork=false;
    hasArtwork=ai.artwork.size()==Net::artworkBytes;
    if (hasArtwork) {
        // The companion supplies an exact 220x220 RGB565 frame; no display-side image decode.
        static lv_image_dsc_t desc{};
        lv_image_cache_drop(&desc);
        desc.header.magic=LV_IMAGE_HEADER_MAGIC;
        desc.header.cf=LV_COLOR_FORMAT_RGB565;
        desc.header.w=220;desc.header.h=220;desc.header.stride=440;
        desc.data_size=Net::artworkBytes;
        desc.data=reinterpret_cast<const uint8_t*>(ai.artwork.data());
        lv_obj_set_style_clip_corner(cover,true,0);
        auto photo=lv_image_create(cover);
        lv_image_set_src(photo,&desc);
        lv_obj_set_pos(photo,0,0);
        lv_obj_remove_flag(photo,LV_OBJ_FLAG_CLICKABLE);
    }
    if (!hasArtwork) {
        for (int j = 0; j < 17; j++) {
            int n = 10 + int(50 * fabs(sin(j * .72)) * sin((j + 1) * .172)) * 2;
            rect(cover, 19 + 11 * j, 99 - n / 2, 6, n,
                 active && ai.playing ? (j % 3 ? 0xe4caff : 0xffb2ef) : 0xb698db, 3);
        }
    }
    string titleText = !ai.hostOnline ? "Connect your PC" : ai.track;
    string visibleTitle = displayText(titleText,24);
    bool longTitle = lv_text_get_width(visibleTitle.c_str(), visibleTitle.size(), &lv_font_montserrat_24, 0) > 459;
    auto track = label(card,266,longTitle?12:24,459,titleText,24,fg,LV_TEXT_ALIGN_CENTER);
    if(longTitle)lv_obj_set_height(track,58);
    label(card,266,76,459,!ai.hostOnline?"Open Voice & PC link":ai.artist,16,dim,LV_TEXT_ALIGN_CENTER);
    string source=ai.mediaSource.empty()?string(state):playerName(ai.mediaSource)+"  /  "+state;
    if(ai.sources>1){
        string player=playerName(ai.mediaSource);
        if(player.size()>13)player=player.substr(0,12)+".";
        button(root,290,66,216,48,player+" ("+to_string(ai.sources)+")",[]{ai.media("source");},soft,Icon::right,fg,14);
    }
    else label(root,190,82,315,source,14,dim,LV_TEXT_ALIGN_RIGHT);
    const char* cmd[]={"previous","toggle","next"};
    Image glyphs[]={Icon::prev,ai.playing?Icon::pause:Icon::play,Icon::next};
    for(int i=0;i<3;i++)
        button(card,300+136*i,109,124,54,i==0?"Previous":i==1?(ai.playing?"Pause":"Play"):"Next",
            [c=string(cmd[i])]{ai.media(c);},i==1?accent:soft,glyphs[i],fg,14);
    auto volumeCard=rect(card,266,178,459,64,0x251b38,12);
    bool available=ai.hostOnline&&ai.volume>=0;
    button(volumeCard,8,9,55,46,"",[]{if(ai.volume>=0)ai.media("quieter");else ai.notify("App volume unavailable");},soft,Icon::minus,available?fg:dim);
    button(volumeCard,396,9,55,46,"",[]{if(ai.volume>=0)ai.media("louder");else ai.notify("App volume unavailable");},soft,Icon::plus,available?fg:dim);
    string v=available?"App volume  "+to_string(ai.volume)+"%":"App volume unavailable";
    label(volumeCard,70,9,319,v,16,available?fg:dim,LV_TEXT_ALIGN_CENTER);
    auto meter=rect(volumeCard,79,40,301,8,soft,4);
    if(available&&ai.volume>0)rect(meter,0,0,std::max(1,301*ai.volume/100),8,violet,4);

}
void systemPage() {
    title("PC monitor");
    button(
        root, 516, 66, 260, 48, ai.companion, [] { go(Companion); }, panel, Icon::right,
        ai.hostOnline ? violet : dim);
    const char* items[] = {"CPU", "Memory", "Storage"};
    for (int i = 0; i < 3; i++) {
        auto card = rect(root, 24 + i * 255, 131, 242, 202, panel, 16);
        label(card, 20, 25, 200, items[i], 20, dim);
        percents[i] = label(card, 19, 71, 204, "", 32);
        auto bar = rect(card, 20, 151, 202, 12, soft, 6);
        bars[i] = rect(bar, 0, 0, 1, 12, i == 0 ? 0xad51ff : i == 1 ? 0x68def1 : 0xf096cc, 6);
    }
    button(root, 24, 349, 364, 49, "Device information", [] { go(Diagnostics); }, panel, Icon::monitor);
    button(root, 402, 349, 374, 49, "Settings", [] { go(SettingsPage); }, soft, Icon::settings);
}
void row(int i, string name, string value, Fn fn, Color color = violet) {
    auto o = rect(root, 24, 126 + 56 * i, 752, 50, panel, 12);
    label(o, 18, 15, 202, name);
    label(o, 224, 15, 468, value, 16, color, LV_TEXT_ALIGN_RIGHT);
    icon(o, 709, 13, Icon::right, dim);
    bind(o, std::move(fn));
}
void settings() {
    title("Settings", Desk, true);
    button(root,490,68,286,46,"Theme: "+string(themeName(cfg.theme)),[]{go(ThemePage);},soft,Icon::spark);
    const char* headings[]={"AI connections","Avatars","Voice & PC link","Network","Display & clock","Diagnostics"};
    string values[]={cfg.demo?"Demo mode":ai.status,avatarName(cfg.character),
        cfg.wake?"Wake word: "+cfg.wakeWord:"Wake word, music and voice",
        cfg.ssid.empty()?"Wi-Fi and connection":cfg.ssid,
        to_string(cfg.brightness)+"% brightness","Device and animation tests"};
    Image icons[]={Icon::chat,Icon::spark,Icon::music,Icon::wifi,Icon::monitor,Icon::settings};
    Page pages[]={Server,Appearance,Companion,Wireless,Display,Diagnostics};
    for(int i=0;i<6;i++){
        auto tile=rect(root,24+(i%2)*382,124+(i/2)*93,370,83,panel,14);
        outline(tile,stroke);
        auto chip=rect(tile,14,19,46,46,soft,12);
        icon(chip,11,11,icons[i],violet);
        label(tile,76,15,252,headings[i],20);
        label(tile,76,47,252,values[i],14,dim);
        icon(tile,337,30,Icon::right,dim);
        bind(tile,[page=pages[i]]{go(page);});
    }
}
void themePage(){
    title("Color theme",SettingsPage,true);
    label(root,460,80,310,"Applied across your Buddy",14,dim,LV_TEXT_ALIGN_RIGHT);
    for(int i=0;i<7;i++){
        int x=24+(i%4)*191,y=126+(i/4)*126;
        auto tile=rect(root,x,y,179,112,panel,14);outline(tile,cfg.theme==i?violet:stroke);
        // Swatches are the actual color choices, never remapped by the current theme.
        auto sw=rect(tile,14,13,151,47,0,10);
        lv_obj_set_style_bg_color(sw,lv_color_hex(themeSwatch(i)),0);
        label(tile,6,68,167,string(themeName(i))+(cfg.theme==i?"  *":""),16,fg,LV_TEXT_ALIGN_CENTER);
        bind(tile,[i]{cfg.theme=i;UI::setTheme(i);Scene::setTheme(i);save();refresh();});
    }
    
}
const char* deckNames[]={"Play / pause","Previous track","Next track","App volume -","App volume +","Focus timer","Add 5 minutes","Screensaver","Open calculator","Open Notepad","Music page","PC monitor"};
const Image deckIcons[]={Icon::play,Icon::prev,Icon::next,Icon::minus,Icon::plus,Icon::focus,Icon::plus,Icon::moon,Icon::keyboard,Icon::chat,Icon::music,Icon::monitor};
void deckAction(int action){
    switch(action){
    case 0:ai.media("toggle");break;case 1:ai.media("previous");break;case 2:ai.media("next");break;
    case 3:ai.media("quieter");break;case 4:ai.media("louder");break;
    case 5:timer.toggle();go(Focus);break;case 6:timer.adjust(5);go(Focus);break;
    case 7:sleep(true);break;
    case 8:ai.media("calculator");break;case 9:ai.media("notepad");break;
    case 10:go(Music);break;case 11:go(System);break;
    }
}
void deckPage(){
    title("Quick deck");
    button(root,516,68,260,46,deckSlot==-2?"Done editing":"Edit tiles",[]{deckSlot=deckSlot==-2?-1:-2;refresh();},soft,Icon::settings);
    for(int i=0;i<8;i++){
        int a=cfg.deck[i],x=24+(i%4)*191,y=129+(i/4)*137;
        auto tile=rect(root,x,y,179,123,panel,16);outline(tile,stroke);
        auto badge=rect(tile,14,13,48,48,soft,12);icon(badge,12,12,deckIcons[a],violet);
        label(tile,12,72,155,deckNames[a],16,fg,LV_TEXT_ALIGN_LEFT);
        label(tile,12,97,155,deckSlot==-2?"Tap to assign":a<=4||a==8||a==9?"PC link":"On device",14,dim);
        bind(tile,[i,a]{if(deckSlot==-2){deckSlot=i;go(DeckEdit);}else deckAction(a);});
    }
}
void deckEdit(){
    title("Assign tile "+to_string(deckSlot+1),DeckPage,true);
    for(int a=0;a<12;a++){
        int x=24+(a%3)*254,y=126+(a/3)*65;
        button(root,x,y,242,55,deckNames[a],[a]{
            if(deckSlot>=0&&deckSlot<8){cfg.deck[deckSlot]=a;save();}
            deckSlot=-2;go(DeckPage);
        },cfg.deck[std::clamp(deckSlot,0,7)]==a?soft:panel,deckIcons[a],fg,14);
    }
}
void setEndpoint(bool host, string initialValue = "", string provider = "Custom") {
    edit(host ? "Companion address" : "AI API base", initialValue.empty() ? (host ? cfg.host : cfg.server) : initialValue,
         [host, provider](string value) {
             while (!value.empty() && value.back() == '/')
                 value.pop_back();
             if (!Net::validBase(value)) {
                 ai.notify("Enter a base URL without credentials");
                 return false;
             }
#ifdef ARDUINO
             if (value.rfind("https:", 0) == 0) {
                 ai.notify("Firmware needs a trusted local HTTP bridge");
                 return false;
             }
#endif
             if (host) {
#ifdef ARDUINO
                 if (!Net::validPanelBase(value)) {
                     ai.notify("Enter http://PRIVATE-IP:PORT"); return false;
                 }
#endif
                 if (cfg.host != value) cfg.panelKey.clear();
                 cfg.host = value;
                 cfg.localVoice=false;
                 cfg.voice = cfg.wake = false;
             } else {
                 if (cfg.server != value || cfg.provider != provider) {
                     cfg.server = value;
                     cfg.model.clear();
                     ai.chats = {{}};
                     draft.clear();
                 }
                 cfg.provider = provider;
             }
             save();
             ai.resetLink();
             return true;
         });
}
#ifndef ARDUINO
void skinEditor() {
    title("Skin preview", Appearance, true);
    auto stage=rect(root,24,124,340,273,0x0d0918,16);
    outline(stage,stroke);
    if(Scene::hasSkin()){
        auto face=lv_image_create(stage);
        lv_image_set_src(face,Scene::portrait(3));
        lv_image_set_scale(face,512);
        lv_obj_set_pos(face,42,46);
        lv_image_set_antialias(face,false);
        label(stage,10,232,320,skinDirty?"Unsaved: tap Save & use":"Skin stored on this PC",16,skinDirty?violet:dim,LV_TEXT_ALIGN_CENTER);
    } else {
        label(stage,14,92,312,"Import a skin PNG",24,fg,LV_TEXT_ALIGN_CENTER);
        label(stage,14,131,312,"64 x 64 or legacy 64 x 32",16,dim,LV_TEXT_ALIGN_CENTER);
    }
    button(root,382,124,394,62,"Choose skin PNG",[]{
        int result=Device::chooseSkin();
        if(result<0) ai.notify("Choose a valid Minecraft PNG skin");
        if(result>0){skinDirty=true;Scene::setSlim(draftSlim);refresh();}
    },soft,Icon::spark);
    label(root,388,203,370,"Arm style",16,dim);
    button(root,382,230,190,51,"Classic",[]{skinDirty|=draftSlim;draftSlim=false;Scene::setSlim(false);refresh();},draftSlim?soft:accent);
    button(root,584,230,192,51,"Slim",[]{skinDirty|=!draftSlim;draftSlim=true;Scene::setSlim(true);refresh();},draftSlim?accent:soft);
    button(root,382,291,394,44,"Name: "+draftSkinName,[]{
        edit("Avatar name",draftSkinName,[](string name){
            if(name.empty()||name.size()>24||name.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _-")!=string::npos||name.find_first_not_of(' ')==string::npos){
                ai.notify("Use 1-24 letters, numbers or spaces");return false;
            }
            skinDirty|=draftSkinName!=name;draftSkinName=name;return true;
        });
    },panel,Icon::keyboard);
    button(root,382,346,394,51,"Save & use avatar",[]{
        if(!Scene::hasSkin()){ai.notify("Choose a skin first");return;}
        if(!Device::saveSkin()){ai.notify("Skin could not be saved");return;}
        cfg.skinSlim=draftSlim;cfg.skinName=draftSkinName;cfg.character=3;Scene::setCharacter(3);skinApplied=true;save();go(Appearance);
    },Scene::hasSkin()?accent:soft,Icon::spark);
}
#endif
void appearance() {
    title("Characters", SettingsPage, true);
    const Color accents[] = {0xb38aff, 0xffd34e, 0xd7abff,0x65e3cd};
#ifdef ARDUINO
    const int count=3,width=244,step=254;
#else
    const int count=4,width=179,step=191;
#endif
    for (int i = 0; i < count; i++) {
        const bool selected = cfg.character == i;
        auto card = rect(root, 24 + i * step, 124, width, 218, selected ? 0x30204b : panel, 16);
        outline(card, selected ? accents[i] : stroke);
        auto artBox = rect(card, (width-134)/2, 14, 134, 112, 0x0d0918, 15);
        bool ready=true;
#ifndef ARDUINO
        ready=i!=3||Scene::hasSkin();
#endif
        if(ready){
            auto face = lv_image_create(artBox);
            lv_image_set_src(face, Scene::portrait(i));
            lv_obj_set_pos(face,3,0);
            lv_image_set_scale(face,256);
            lv_image_set_antialias(face,false);
            lv_obj_remove_flag(face, LV_OBJ_FLAG_CLICKABLE);
        }else{
            label(artBox,0,26,134,"+",48,violet,LV_TEXT_ALIGN_CENTER);
        }
        label(card, 4, 141, width-8, avatarName(i), 16, fg, LV_TEXT_ALIGN_CENTER);
        auto tag = rect(card, 10, 177, width-20, 30, selected ? 0x432961 : 0x21182f, 9);
        label(tag, 4, 7, width-28, selected ? "Selected" : i==3?(ready?"Edit skin":"Import PNG"):"Tap to select",
              14, selected ? accents[i] : dim, LV_TEXT_ALIGN_CENTER);
        bind(card, [i] {
#ifndef ARDUINO
            if(i==3){draftSlim=cfg.skinSlim;draftSkinName=cfg.skinName;skinApplied=false;skinDirty=false;Scene::setSlim(draftSlim);go(SkinEditor);return;}
#endif
            cfg.character = i;
            Scene::setCharacter(i);
            save();
            refresh();
        });
    }
    button(root, 24, 352, 366, 48, "Preview expressions", [] {
        stateReturn = Appearance;
        preview = Mood::Idle;
        go(States);
    }, soft, Icon::spark);
    button(root, 404, 352, 372, 48, "Back to desk", [] { go(Desk); }, accent, Icon::desk);
}
void backends() {
    title("AI backends", Server, true);
#ifdef _WIN32
    button(root, 480, 68, 296, 46, "Continue with ChatGPT", [] {
        if (ai.busy) {
            ai.notify("Wait for the current reply");
            return;
        }
        if (!Device::chatgptConnect()) {
            ai.notify("Keep BOER-ChatGPT.exe beside BOER-AI.exe");
            return;
        }
        if (cfg.provider != "ChatGPT" || cfg.server != "http://127.0.0.1:8766/v1") {
            cfg.server = "http://127.0.0.1:8766/v1";
            cfg.provider = "ChatGPT";
            cfg.model.clear();
            ai.chats = {{}};
            draft.clear();
        }
        cfg.demo = false;
        save();
        ai.resetLink();
        go(Server);
        ai.notify("Authorize in the connection window");
    }, soft);
#endif
#ifndef ARDUINO
    const string host = "http://127.0.0.1";
#else
    const string host = "http://192.168.1.20"; // editable placeholder; use the server LAN IP
#endif
    row(0, "BoerGPT / Local", "OpenAI-compatible", [host] { setEndpoint(false, host + ":1234/v1", "BoerGPT"); });
    row(1, "LM Studio", "Port 1234", [host] { setEndpoint(false, host + ":1234/v1", "LM Studio"); });
    row(2, "Ollama", "Port 11434", [host] { setEndpoint(false, host + ":11434/v1", "Ollama"); });
    row(3, "PC relay", "Existing companion", [] { setEndpoint(false, cfg.host + "/v1", "PC relay"); });
    row(4, "Custom endpoint", "Enter the address", [] { setEndpoint(false); });
}
void server() {
    title("AI connections", SettingsPage, true);
    row(0, "Connection mode", cfg.demo ? "Simulation" : "Live", [] {
        if (ai.busy) {
            ai.notify("Wait for the current reply");
            return;
        }
        cfg.demo = !cfg.demo;
        ai.chats = {{}};
        draft.clear();
        save();
        ai.resetLink();
        refresh();
    });
    row(1, "Backend", cfg.provider, [] { go(Backends); });
#ifdef _WIN32
    if (cfg.provider == "ChatGPT")
        row(2, "ChatGPT account", "Connect / Manage usage", [] {
            if (!Device::chatgptConnect()) ai.notify("Connection helper not found");
        });
    else
#endif
        row(2, "API base", cfg.server, [] { setEndpoint(false, cfg.server, cfg.provider); });
    row(3, "Model", cfg.model.empty() ? "Automatic" : ai.modelLabel(cfg.model), [] { go(Models); });
    row(4, "Connection", ai.status, [] {
        if (cfg.demo)
            ai.notify("Choose Live to check the server");
        else {
            ai.probe();
            refresh();
        }
    });
}
void modelList() {
    title("Models", Server, true);
    if (cfg.provider != "ChatGPT") button(
        root, 536, 68, 240, 46, "Enter model ID",
        [] {
            edit("Model ID", cfg.model, [](string id) {
                cfg.model = id;
                save();
                go(Server);
                return true;
            });
        },
        soft, Icon::keyboard);
    auto l = list(root, 24, 126, 752, 270);
    int i = 0;
    if (ai.models.empty())
        label(l, 8, 25, 730, cfg.provider == "ChatGPT" ? "Connect your ChatGPT account to load eligible models." : "No models listed. Enter a model ID or connect to your AI.", 16, dim);
    for (auto model : ai.models) {
        button(
            l, 0, i * 58, 730, 50, ai.modelLabel(model),
            [model] {
                cfg.model = model;
                save();
                go(Server);
            },
            panel, nullptr, model == cfg.model ? violet : fg);
        i++;
    }
}
void companion() {
    title("Companion", SettingsPage, true);
#ifdef _WIN32
    row(0, "Voice source", cfg.localVoice?"Windows microphone (offline)":cfg.host, [] {
        if(ai.busy)return;
        if(cfg.localVoice) {setEndpoint(true);return;}
        cfg.localVoice=true;cfg.wake=false;cfg.voice=false;save();
        ai.hostAt=lv_tick_get();Device::startCompanion();refresh();
    });
#else
    row(0, "Address", cfg.host, [] { setEndpoint(true); });
#endif
#ifdef ARDUINO
    label(root,460,80,310,ai.hostOnline ? "PC connected" : "PC not connected",16,ai.hostOnline ? violet : dim,LV_TEXT_ALIGN_RIGHT);
    row(1, "Pairing key", cfg.panelKey.empty() ? "Enter PC pairing key" : "Configured (tap to change)", [] {
        edit("Pairing key", "", [](string key) {
            if (!Net::validPanelKey(key)) {ai.notify("Enter 32 lowercase hex characters"); return false;}
            if (!Net::validPanelBase(cfg.host)) {ai.notify("Set PC address first");return false;}
            cfg.panelKey=key;save();ai.resetLink();return true;
        },true);
    });
    constexpr int offset=1;
#else
    constexpr int offset=0;
#endif
    row(1+offset, "Push to talk", cfg.voice ? "On" : "Off", [] {
        if (ai.busy)
            return;
        cfg.voice = !cfg.voice;
#ifdef _WIN32
        if(cfg.voice&&cfg.localVoice){Device::startCompanion();ai.hostAt=lv_tick_get();}
#endif
        if (!cfg.voice)
            cfg.wake = false;
        save();
        refresh();
    });
    row(2+offset, "Wake detection",
#ifdef _WIN32
        cfg.localVoice ? "Needs custom speech companion" :
#endif
        cfg.wake ? "On" : "Off", [] {
#ifdef _WIN32
        if(cfg.localVoice){ai.notify("Wake words need a custom speech companion");return;}
#endif
#ifdef ARDUINO
        if (!cfg.wake && !ai.wakeReady) {
            ai.notify("Wake detection requires an external wake model");return;
        }
#endif
        if (!cfg.voice) {
            ai.notify("Enable push to talk first");
            return;
        }
        cfg.wake = !cfg.wake;
        save();
        refresh();
    });
    row(3+offset, "Wake word", cfg.wakeWord, [] {
        edit("Wake word", cfg.wakeWord, [](string word) {
            if (!Net::validWakeWord(word)) {
                ai.notify("Use 1-32 letters and single spaces");
                return false;
            }
            cfg.wakeWord = word;
            save();
            ai.resetLink();
            return true;
        });
    });
#ifndef ARDUINO
    row(4, "PC link", ai.companion
#ifdef _WIN32
        + (ai.hostOnline && cfg.localVoice ? (ai.voiceReady ? " / Voice configured" : " / Voice unavailable") : "")
#endif
        , [] {
#ifdef _WIN32
            Device::startCompanion();
#endif
            ai.hostAt = lv_tick_get();
    });
#endif
}
void wireless() {
    title("Wi-Fi", SettingsPage, true);
#ifdef _WIN32
    auto card=rect(root,24,126,752,178,panel,16);
    icon(card,22,20,Icon::wifi,violet);
    label(card,64,19,660,"Windows network",24,fg);
    label(card,24,65,704,"The simulator uses your PC's existing network connection.",20,dim);
    label(card,24,107,704,"Manage Wi-Fi and Ethernet in Windows Settings.",16,dim);
    button(root,24,325,752,58,"Open Windows network settings",[]{
        if(!Device::openNetworkSettings())ai.notify("Unable to open Windows Settings");
    },accent,Icon::wifi);
    return;
#endif
    label(root, 400, 81, 375,
#ifdef ARDUINO
          Device::linked() ? "Connected" : "Offline",
#else
          "Simulator  /  Windows network",
#endif
          16, dim, LV_TEXT_ALIGN_RIGHT);
    row(0, "SSID", ssid.empty() ? "Tap to enter" : ssid, [] {
        edit("SSID", ssid, [](string s) {
            ssid = s;
            return true;
        });
    });
    row(1, "Wi-Fi password", password.empty() ? "Tap to enter" : "********", [] {
        edit(
            "Password", "",
            [](string s) {
                password = s;
                return true;
            },
            true);
    });
    button(
        root, 24, 254, 364, 52, "Forget",
        [] {
            ssid.clear();
            cfg.ssid.clear();
            password.clear();
            Device::join("", "");
            save();
            refresh();
        },
        soft);
    button(
        root, 402, 254, 374, 52, "Connect",
        [] {
            if (ssid.empty() || ssid.size() > 32 || password.size() > 63 ||
                (!password.empty() && password.size() < 8)) {
                ai.notify("Check network name and password");
                return;
            }
            cfg.ssid = ssid;
            Device::join(ssid, password);
            password.clear();
            save();
            refresh();
#ifdef ARDUINO
            ai.notify("Connecting to Wi-Fi");
#else
            ai.notify("Simulated connection saved");
#endif
        },
        accent, Icon::wifi);
    label(root, 29, 335, 740, "2.4 GHz  /  Enter the password again when reconnecting.", 16, dim);
}
string offset() {
    if (cfg.localTime)
        return "Local time";
    int m = abs(cfg.utcMinutes);
    char b[24];
    snprintf(b, sizeof(b), "UTC %c%02d:%02d", cfg.utcMinutes < 0 ? '-' : '+', m / 60, m % 60);
    return b;
}
void display() {
    title("Display and clock", SettingsPage, true);
    string captions[] = {"Brightness", "Screensaver", "Time zone"};
    string values[] = {to_string(cfg.brightness) + "%",
                       cfg.saver ? to_string(cfg.saver) + " min" : "Off", offset()};
    for (int i = 0; i < 3; i++) {
        auto o = rect(root, 24, 126 + 70 * i, 752, 62, panel, 12);
        label(o, 19, 20, 268, captions[i], 16);
        label(o, 345, 20, 272, values[i], 16, violet, LV_TEXT_ALIGN_CENTER);
        for (int sign : {-1, 1})
            button(
                o, sign < 0 ? 300 : 610, 6, 124, 50, "",
                [i, sign] {
                    if (i == 0) {
                        cfg.brightness = std::clamp(cfg.brightness + sign * 10, 10, 100);
                        Device::light(cfg.brightness);
                    }
                    if (i == 1)
                        cfg.saver = std::clamp(cfg.saver + sign, 0, 60);
                    if (i == 2) {
                        cfg.localTime = false;
                        cfg.utcMinutes = std::clamp(cfg.utcMinutes + sign * 15, -720, 840);
                    }
                    save();
                    refresh();
                },
                soft, sign < 0 ? Icon::minus : Icon::plus);
    }
    button(root, 24, 342, 240, 51, "Preview saver", [] { sleep(true); }, soft, Icon::moon);
    button(
        root, 278, 342, 240, 51, "Reset clock",
        [] {
#ifdef ARDUINO
            cfg.localTime = false;
#else
            cfg.localTime = true;
#endif
            cfg.utcMinutes = 0;
            save();
            refresh();
        },
        panel, Icon::focus);
    button(root,532,342,244,51,"Screen off",[]{sleep(false);},soft,Icon::moon);
}
void diagnostics() {
    title("Diagnostics", SettingsPage, true);
    auto o = rect(root, 24, 126, 752, 190, panel, 14);
    label(o, 20, 18, 712, "BOER Buddy   /   LVGL 9.2.2   /   800 x 480 RGB565", 20, violet);
    label(o, 20, 59, 712, Device::info(), 16, fg, LV_TEXT_ALIGN_LEFT, true);
    label(o, 20, 145, 712, cfg.provider + "   /   " + ai.status + "       Companion   /   " + ai.companion, 14,
          dim);
    button(root, 24, 334, 752, 60, "Test assistant states", [] { stateReturn = Diagnostics; go(States); }, soft, Icon::spark);
}
void states() {
    scene();
    button(root, 24, 232, 159, 46, "Back", [] { go(stateReturn); }, panel, Icon::back);
    auto meter = rect(root, 24, 286, 159, 35, bg, 9);
    frameLabel = label(meter, 3, 9, 153, "", 14, fg, LV_TEXT_ALIGN_CENTER);
    int x = 10;
    for (int i = 0; i < 6; i++) {
        int widths[] = {88, 133, 146, 128, 171, 84};
        button(
            root, x, 347, widths[i], 54, moods[i],
            [i] {
                preview = Mood(i);
                refresh();
            },
            preview == Mood(i) ? accent : panel, nullptr, fg, 14);
        x += widths[i] + 6;
    }
}
void update() {
    updateClock(false);
    if (countdown)
        lv_label_set_text(countdown, timer.value().c_str());
    if(focusProgress)lv_obj_set_width(focusProgress,std::max(1,int(std::min<uint64_t>(512,uint64_t(timer.left())*512/(unsigned(timer.minutes[timer.mode])*60000)))));
    if (frameLabel)
        lv_label_set_text(frameLabel, fps ? (to_string(fps) + " frames/s").c_str() : "Measuring...");
    if (current == System) {
        int values[] = {ai.cpu, ai.ram, ai.disk};
        for (int i = 0; i < 3; i++) {
            lv_label_set_text(percents[i], ai.hostOnline ? (to_string(values[i]) + "%").c_str() : "--");
            lv_obj_set_width(bars[i], ai.hostOnline ? values[i] * 202 / 100 : 0);
        }
    }
    if (current == Saver) {
        string c,date;int h,m;clockText(c,date,h,m);
        int values[]={h/10,h%10,m/10,m%10};
        static const unsigned masks[]={0x3f,0x06,0x5b,0x4f,0x66,0x6d,0x7d,0x07,0x7f,0x6f};
        for(int d=0;d<4;d++)for(int s=0;s<7;s++)if(saverDigits[d][s])
            fill(saverDigits[d][s],c=="--:--"?(s==6?violet:0x251b38):((masks[values[d]]&(1u<<s))?fg:0x251b38));
        if(saverDate)lv_label_set_text(saverDate,UI::displayText(date,20).c_str());
        if(saverInfo)lv_label_set_text(saverInfo,timer.running?("Focus   "+timer.value()).c_str():"Tap anywhere to return");
    }
}
void saverView(Obj cover){
    lv_obj_set_style_bg_color(cover,col(0x090713),0);
    lv_obj_set_style_bg_grad_color(cover,col(0x201037),0);
    lv_obj_set_style_bg_grad_dir(cover,LV_GRAD_DIR_VER,0);
    // Calm geometric night sky. Static decoration, readable clock and no moving blackout.
    for(int i=0;i<28;i++){
        int x=28+(i*137)%746,y=24+(i*61)%409;
        if(x>175&&x<625&&y>99&&y<365)continue;
        rect(cover,x,y,i%5==0?3:2,i%5==0?3:2,i%5==0?violet:0x4b3864,2);
    }
    auto arc=rect(cover,52,50,696,380,clear,34);outline(arc,0x392653);
    label(cover,100,75,600,"BOER Buddy",20,dim,LV_TEXT_ALIGN_CENTER);
    auto clock=rect(cover,146,122,508,216,0x171025,30);outline(clock,0x3d2858);
    const int sx[]={5,64,64,5,0,0,5},sy[]={0,5,67,128,67,5,64};
    const int sw[]={58,10,10,58,10,10,58},sh[]={10,58,58,10,58,58,10};
    for(int d=0;d<4;d++){
        int x=47+d*88+(d>=2?35:0);
        for(int s=0;s<7;s++)saverDigits[d][s]=rect(clock,x+sx[s],25+sy[s],sw[s],sh[s],fg,5);
    }
    rect(clock,244,73,10,10,violet,4);rect(clock,244,113,10,10,violet,4);
    saverDate=label(clock,15,179,478,"",20,dim,LV_TEXT_ALIGN_CENTER);
    saverInfo=label(cover,150,364,500,"Tap anywhere to return",16,dim,LV_TEXT_ALIGN_CENTER);
}
void draw() {
    root = reset();
    focusProgress=nullptr;
    dirty = false;
    mini = art = ta = toast = toastLabel = chatList = reply = countdown = stateLabel = dateLabel =
        clockLabel = frameLabel = nullptr;
    saverDate=saverInfo=nullptr;for(auto& row:saverDigits)for(auto& p:row)p=nullptr;
    if (current == Asleep || current == Saver) {
        fill(root, 0);
        auto cover = rect(root, 0, 0, 800, 480, 0);
        bind(cover, wake);
        if (current == Saver) saverView(cover);
        // Force the first clock draw even if this minute is unchanged since Desk.
        updateClock(true);
        update();
        return;
    }
    if (current == Editor)
        keyboard();
    else {
        header();
        switch (current) {
        case Desk:
            desk();
            break;
        case Chat:
            chat();
            break;
        case Focus:
            focus();
            break;
        case Music:
            music();
            break;
        case System:
            systemPage();
            break;
        case SettingsPage:
            settings();
            break;
        case Server:
            server();
            break;
        case Companion:
            companion();
            break;
        case Wireless:
            wireless();
            break;
        case Display:
            display();
            break;
        case Diagnostics:
            diagnostics();
            break;
        case History:
            history();
            break;
        case Models:
            modelList();
            break;
        case States:
            states();
            break;
        case Appearance:
            appearance();
            break;
        case Backends:
            backends();
            break;
        case ThemePage:themePage();break;
        case DeckPage:deckPage();break;
        case DeckEdit:deckEdit();break;
#ifndef ARDUINO
        case SkinEditor:
            skinEditor();
            break;
#endif
        default:
            break;
        }
        nav();
    }
    // Keep Music notifications out of the playback controls and source selector.
    bool settingsToast = current==Appearance || current==SkinEditor || current==Companion || current==Wireless;
    int toastWidth = current == Music ? 256 : settingsToast ? 416 : 444;
    toast = rect(root, current == Music ? 260 : settingsToast ? 360 : 178,
                 current == Editor ? 166 : (current == Music || settingsToast) ? 67 : 290,
                 toastWidth, 46, 0x392056, 12);
    outline(toast, violet);
    toastLabel = label(toast, 8, 12, toastWidth - 18, "", 16, fg, LV_TEXT_ALIGN_CENTER);
    lv_obj_add_flag(toast, LV_OBJ_FLAG_HIDDEN);
    updateClock(true);
    update();
}
} // namespace
void start() {
    Device::load(cfg);
    UI::setTheme(cfg.theme);Scene::setTheme(cfg.theme);
#ifndef ARDUINO
    Device::loadSkin();
    Scene::setSlim(cfg.skinSlim);
    if(cfg.character==3&&!Scene::hasSkin())cfg.character=0;
#endif
    Scene::setCharacter(cfg.character);
    Device::light(cfg.brightness);
#ifdef _WIN32
    if (!cfg.demo && cfg.provider == "ChatGPT") Device::chatgptConnect();
#endif
    ssid = cfg.ssid;
    Net::start();
    ai.resetLink();
#ifdef _WIN32
    if(cfg.localVoice&&cfg.voice)Device::startCompanion();
#endif
    lastTouch = lastSec = lv_tick_get();
    draw();
}
const char* page() {
    return names[current];
}
void activity() {
    lastTouch = lv_tick_get();
}
void key(uint32_t code) {
    activity();
    if (current == Saver || current == Asleep) {
        wake();
        return;
    }
    if (current != Editor) {
        if (code == 27)
            go(Desk);
        else if (code == 13 && (current == Desk || current == Chat))
            compose();
        return;
    }
    if (!ta)
        return;
    if (code == 27)
        cancelEdit();
    else if (code == 13)
        sendEdit();
    else if (code == 8)
        lv_textarea_delete_char(ta);
    else if (code >= 32 && code <= 126)
        lv_textarea_add_char(ta, code);
}
void tick() {
    auto now = lv_tick_get();
    ai.tick(current == System || current == Music || current == Companion || current == DeckPage
#ifdef _WIN32
        || (!cfg.demo && cfg.localVoice && cfg.voice && !ai.hostOnline)
#elif defined(ARDUINO)
        || (!cfg.demo && cfg.voice)
#endif
    );
    if(ai.recording&&stateLabel){
        const char* state=ai.recordingReady?"Listening":"Starting microphone...";
        if(string(lv_label_get_text(stateLabel))!=state)lv_label_set_text(stateLabel,state);
    }
    if (ai.accountChanged) {
        ai.accountChanged = false;
        draft.clear();
        if (current == Editor && fieldName == "Message" && ta) {
            lv_textarea_set_text(ta, "");
            ai.notify("Account changed. Start a new chat.");
        } else refresh();
    }
    if (ai.openChat) {
        ai.openChat = false;
        wake();
        if (current != Editor)
            go(Chat);
    }
    if (ai.changed) {
        if (current != Editor && !ai.recording && current != Asleep && current != Saver)
            refresh();
        ai.changed = false;
    }
    if (timer.running && !timer.left()) {
        timer.running = false;
        timer.remaining = 0;
        ai.notify(timer.mode ? "Break finished" : "Focus session complete");
        wake();
        if (current == Focus)
            refresh();
    }
    if (current != Asleep && current != Saver && current != Editor && cfg.saver && !ai.busy &&
        now - lastTouch >= unsigned(cfg.saver) * 60000)
        sleep(true);
    if (dirty)
        draw();
    if (ai.textChanged && current == Chat && reply && chatList && !ai.chat().empty()) {
        lv_label_set_text(reply, displayText(ai.chat().back().text).c_str());
        lv_obj_update_layout(reply);
        lv_obj_set_height(lv_obj_get_parent(reply), lv_obj_get_height(reply) + 26);
        lv_obj_update_layout(chatList);
        lv_obj_scroll_to_y(chatList, 100000, LV_ANIM_OFF);
    }
    ai.textChanged = false;
    if (toast) {
        if (ai.notice.empty())
            lv_obj_add_flag(toast, LV_OBJ_FLAG_HIDDEN);
        else if (lv_obj_has_flag(toast, LV_OBJ_FLAG_HIDDEN) ||
                 displayText(ai.notice) != lv_label_get_text(toastLabel)) {
            lv_label_set_text(toastLabel, displayText(ai.notice).c_str());
            lv_obj_remove_flag(toast, LV_OBJ_FLAG_HIDDEN);
        }
    }
    if (mini && now - lastFrame >= 65) {
        Scene::avatar(now, ai.mood);
        lv_obj_invalidate(mini);
        lastFrame = now;
    }
    if (art && now - lastFrame >= 50) {
        Scene::animate(art, now, current == States ? preview : ai.mood);
        lastFrame = now;
        frames++;
    }
    if (now - lastSec >= 1000) {
        fps = frames * 1000 / (now - lastSec);
        frames = 0;
        lastSec = now;
        update();
    }
}
} // namespace App





