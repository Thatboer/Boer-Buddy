#include "assistant.hpp"
#include "pc_awareness.hpp"
#include "widgets.hpp"
#ifdef ARDUINO
#include "usb_link.hpp"
#endif
#include <algorithm>
#include <cstdio>
#include <ctime>
#include <cmath>
#ifdef _WIN32
namespace Device { void closeWindow(); }
#endif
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
    SkinEditor, ThemePage, DeckPage, DeckEdit, DeskStyle, ScreenPreview, DeskClockStyle, SaverStyle, RoomStyle, ChimeSettings, VoiceChoices, DeskDecorPage, RoomEditorPage, UpdatesPage
};
const char* names[] = {"Desk",    "Chat",      "Focus",  "Music",   "System",      "Settings",
                       "AI connections", "Companion", "Wi-Fi",  "Display", "Diagnostics", "History",
                       "Models",  "States",    "Editor", "Sleep",   "Saver", "Characters", "AI backends", "Skin preview", "Theme", "Deck", "Edit deck", "Desk & clock", "Screen preview", "Desk clock", "Screensaver style", "Room style", "Focus sounds", "Voices", "Desk details", "Room creator","Updates"};
const char* characters[] = {"BOER Robot", "Yellow Duck", "Moon Cat", "Custom skin", "Copper Fox", "Mint Frog", "Honey Bear", "Night Owl", "Pearl Bunny", "Indigo Penguin", "Ember Red Panda", "Ocean Turtle"};
const char* moods[] = {"Idle", "Listening", "Processing", "Speaking", "Disconnected", "Error"};
Image tabs[] = {Icon::desk, Icon::chat, Icon::focus, Icon::music, Icon::monitor};
Assistant ai;
Settings& cfg = ai.cfg;
Page current = Desk, back = Desk, resume = Desk, stateReturn = Diagnostics, deskDetailsReturn=DeskStyle;
Mood preview = Mood::Idle;
Presence::Tracker presence;
unsigned lastDeskPoll = 0;
bool dirty = true;
// Active direct drag owns the canvas until release; asynchronous PC status
// refreshes must not rebuild the input object mid-gesture.
bool roomDragActive=false,roomDragChanged=false;
int roomDragIndex=-1,roomGrabX=0,roomGrabY=0,roomPointerX=0,roomPointerY=0;
uint32_t roomDragPaint=0;
RoomEditor::Layout roomDragExpected{},roomDragOriginal{};
int roomDragSlot=-1;
void finishRoomDrag(bool repaint);
Obj gallery=nullptr,volumeSlider=nullptr,weatherList=nullptr,roomWeatherArt=nullptr;
Obj dialTicks[64]{};bool dialHeld=false;int dialStartX=0,dialSteps=0,dialPhase=0,weatherScroll=0;
Obj focusProgress=nullptr,focusDial=nullptr,focusMinutes=nullptr,focusStatus=nullptr;
#ifndef ARDUINO
bool draftSlim = false, skinApplied = false, skinDirty = false;
string draftSkinName;
#endif
#if defined(_WIN32)||defined(ARDUINO)
std::string screenQuestion="What is on my screen? Help me understand it.";
lv_image_dsc_t screenDesc{};
#endif
int previousTab = -1;
int deckSlot=-1,deckActionPage=0,avatarScroll=0,voiceCandidate=-1,voiceRetries=0;
unsigned voiceRetryAt=0;
#ifdef ARDUINO
unsigned skinAutoAt=0;
int skinAutoAttempts=0;
bool skinAutoLinked=false;
#endif
int scrubStart=0;
unsigned updatesPoll=0;bool updatesPreview=false,updatesConfirm=false;
Obj deskClockHour=nullptr,deskClockMinute=nullptr,deskClockShadow=nullptr,deskDateShadow=nullptr,deskContextLabel=nullptr;
Obj saverDigits[4][7]{}, saverDate=nullptr,saverInfo=nullptr,saverText=nullptr,saverHour=nullptr,saverMinute=nullptr;
unsigned lastTouch = 0, lastFrame = 0, lastSec = 0, frames = 0, fps = 0;
string draft, fieldName, initial, ssid, password;
bool secret = false;
std::function<bool(string)> accept;
Obj root = nullptr, mini = nullptr, art = nullptr, ta = nullptr, toast = nullptr, toastLabel = nullptr,
    chatList = nullptr, reply = nullptr, countdown = nullptr, stateLabel = nullptr, dateLabel = nullptr,
    clockLabel = nullptr, frameLabel = nullptr;
Obj bars[3]{}, percents[3]{};
struct Timer {
    int seconds[2] = {1500, 300};
    int mode = 0;
    bool running = false, savePending = false;
    unsigned remaining = 1500000, anchor = 0, changedAt = 0;
    void load() {
        seconds[0]=cfg.focusSeconds[0];seconds[1]=cfg.focusSeconds[1];
        mode=0;savePending=false;reset();
    }
    bool started() const {
        return running || remaining!=unsigned(seconds[mode])*1000u;
    }
    void reset() {
        running = false;
        remaining = seconds[mode] * 1000;
    }
    unsigned left() const {
        auto elapsed = lv_tick_get() - anchor;
        return running ? (elapsed < remaining ? remaining - elapsed : 0) : remaining;
    }
    void adjustSeconds(int delta) {
        unsigned before=left();
        if(!running&&!before)before=unsigned(seconds[mode])*1000u;
        int next=std::clamp(seconds[mode]+delta,10,5700);
        int applied=next-seconds[mode];
        if(!applied)return;
        seconds[mode]=next;cfg.focusSeconds[mode]=next;
        savePending=true;changedAt=lv_tick_get();
        remaining=unsigned(std::clamp<int64_t>(int64_t(before)+int64_t(applied)*1000,
            1000,int64_t(next)*1000));
        anchor=lv_tick_get();
    }
    void adjust(int minutes){adjustSeconds(minutes*60);}
    void toggle(){
        if(running){auto value=left();if(!value)return;remaining=value;running=false;}
        else {if(!remaining)reset();running=true;anchor=lv_tick_get();}
    }
    string value() const {
        unsigned seconds = (left() + 999) / 1000;
        char b[16];
        snprintf(b, sizeof(b), "%02u:%02u", seconds / 60, seconds % 60);
        return b;
    }
} timer;
const char* backgroundNames[]={"Midnight","Daytime","Rain (auto)","Sunset","Follow clock","Live weather","Snow (auto)","Rainy day","Rainy night","Snowy day","Snowy night","Fog","Thunderstorm","Sunrise","Cloudy (auto)","Foggy day","Foggy night","Stormy day","Stormy night","Cloudy day","Cloudy night"};
const char* roomNames[]={"City loft","Woodland studio","Neon arcade","Coastal study","Space observatory"};
const char* clockNames[]={"Retro digital","Minimal digital","Analog","Modern digital"};
const char* deskClockNames[]={"Pixel digital","Minimal digital","Analog","Hide clock","Modern digital"};
void playFocusChime(){
    if(!cfg.chimeVolume)return;
#ifdef ARDUINO
    if(!ai.submit({Net::Chime,ai.generation,cfg.host+"/focus/chime","{\"volume\":"+to_string(cfg.chimeVolume)+"}"}))
        ai.notify("Chime needs paired PC link");
#else
    if(!Device::chime(cfg.chimeVolume))ai.notify("Chime audio unavailable");
#endif
}
void go(Page p) {
    if(current==RoomEditorPage&&p!=RoomEditorPage&&roomDragActive)finishRoomDrag(false);
#if defined(_WIN32)||defined(ARDUINO)
    if((current==ScreenPreview&&p!=ScreenPreview&&p!=Editor)||(current==Editor&&back==ScreenPreview&&p!=ScreenPreview))ai.screenDiscard();
#endif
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
    if((p==Music||p==System||p==Companion||p==DeckPage||p==ScreenPreview||p==VoiceChoices)&&!ai.hostOnline){
        if(Device::startCompanion()){ai.hostAt=lv_tick_get();}
        else ai.notify("PC link missing: extract the full ZIP");
    }
#endif
    if(p==UpdatesPage){
        updatesPreview=false;updatesConfirm=false;updatesPoll=lv_tick_get();
#ifdef _WIN32
        Device::startCompanion();
#endif
        ai.updateAction();
    }
    if(p==VoiceChoices){voiceCandidate=-1;voiceRetries=3;voiceRetryAt=lv_tick_get()+1500u;ai.loadVoicePreferences();}
    dirty = true;
    lastTouch = lv_tick_get();
}
string avatarName(int i) { return i==3 ? cfg.skinName : characters[std::clamp(i,0,11)]; }
bool save() {
    if (!Device::save(cfg)) {
        ai.notify("Settings could not be saved");
        return false;
    }
    return true;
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
#ifdef ARDUINO
    now += ai.pcClock.effective(cfg.followPcClock,cfg.utcMinutes)*60;
    std::tm t = *gmtime(&now);
#else
    if (!cfg.localTime)
        now += cfg.utcMinutes * 60;
    std::tm t = cfg.localTime ? *localtime(&now) : *gmtime(&now);
#endif
    char b[64];
    strftime(b, sizeof(b), "%H:%M", &t);
    clock = b;
    strftime(b, sizeof(b), "%a, %d %b", &t);
    day = b;
    hour = t.tm_hour;
    minute = t.tm_min;
}
Mood sceneMood() {
    if(current==States)return preview;
    // Connectivity still appears honestly in the header; a local companion
    // need not look powered off just because the language backend is offline.
    return ai.mood==Mood::Disconnected ? Mood::Idle : ai.mood;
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
            Scene::render(lv_tick_get(), sceneMood(), h, m, clock != "--:--" && cfg.deskClockStyle==0);
        if (img)
            lv_image_set_src(art, img);
        lv_obj_invalidate(art);
    }
    if (dateLabel)
        lv_label_set_text(dateLabel, date.c_str());
    if(deskDateShadow)lv_label_set_text(deskDateShadow,date.c_str());
    if (clockLabel) lv_label_set_text(clockLabel, clock.c_str());
    if(deskClockShadow)lv_label_set_text(deskClockShadow,clock.c_str());
    if(deskClockHour&&deskClockMinute){
        lv_obj_set_style_transform_rotation(deskClockHour,(h%12)*300+m*5,0);
        lv_obj_set_style_transform_rotation(deskClockMinute,m*60,0);
        lv_obj_set_style_opa(deskClockHour,clock=="--:--"?LV_OPA_TRANSP:LV_OPA_COVER,0);
        lv_obj_set_style_opa(deskClockMinute,clock=="--:--"?LV_OPA_TRANSP:LV_OPA_COVER,0);
    }
}
void scene() {
    Scene::setCustomRoom(cfg.customRoom,cfg.rooms[cfg.roomSlot]);
    Scene::setRoomStyle(cfg.roomStyle);
    Scene::setDeskDecor(cfg.deskDecor);
    Scene::setBackground(cfg.background==5?ai.weatherBackground:cfg.background);
    art = lv_image_create(root);
    lv_obj_set_pos(art, 0, 56);
    if(cfg.deskClockStyle==1||cfg.deskClockStyle==4){
        // No opaque plate; subtle text shadow keeps a fully lit window readable.
        int x=30,y=96,w=212;
        deskClockShadow=label(root,x+2,y+2,w,"--:--",48,0x171526,LV_TEXT_ALIGN_LEFT);
        clockLabel=label(root,x,y,w,"--:--",48,fg,LV_TEXT_ALIGN_LEFT);
        if(cfg.deskClockStyle==4){
            for(auto o:{clockLabel,deskClockShadow}){lv_obj_set_style_text_letter_space(o,3,0);lv_obj_set_style_transform_scale_x(o,300,0);lv_obj_set_style_transform_pivot_x(o,0,0);}
            rect(root,32,157,104,3,violet,2);
        }
    }else if(cfg.deskClockStyle==2){
        auto face=rect(root,65,73,111,111,0x151025,56);outline(face,violet);
        for(int i=0;i<12;i++){float a=i*3.14159265f/6;rect(face,54+int(46*sinf(a)),54-int(46*cosf(a)),3,3,i%3?violet:fg,2);}
        deskClockHour=rect(face,52,23,7,32,fg,4);deskClockMinute=rect(face,54,13,4,42,violet,2);
        lv_obj_set_style_transform_pivot_x(deskClockHour,3,0);lv_obj_set_style_transform_pivot_y(deskClockHour,32,0);
        lv_obj_set_style_transform_pivot_x(deskClockMinute,2,0);lv_obj_set_style_transform_pivot_y(deskClockMinute,42,0);
        rect(face,52,52,7,7,fg,4);
    }
    if(cfg.deskClockStyle!=3){
        int y=cfg.deskClockStyle==2?188:169;
        deskDateShadow=label(root,33,y+1,201,"",20,0x151225);
        dateLabel=label(root,32,y,201,"",20,0xf9f6ff);
    }
    int wy=cfg.deskClockStyle==3?93:cfg.deskClockStyle==2?218:200;
    string weather=cfg.customRoom?("Custom room "+to_string(cfg.roomSlot+1)):cfg.background==5?(ai.weatherReady?ai.weatherLabel:"Weather pending / clock fallback"):backgroundNames[cfg.background];
    label(root,33,wy+1,250,weather,14,0x151225);
    label(root,32,wy,250,weather,14,0xf9f6ff);
}
void sleep(bool saver = false) {
    if (ai.recording)
        return;
    resume = current == Editor ? back : current;
    go(saver ? Saver : Asleep);
    Device::light(saver ? std::min(cfg.saverBrightness, cfg.brightness) : 0);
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
        clockLabel = label(root, 208, 19, 88, "", 16, dim,LV_TEXT_ALIGN_CENTER);
#ifdef _WIN32
    // A quiet Windows-only close control: keep the full 48px click area, but
    // render only a compact 28px surface and a thin, muted close glyph.
    auto closeControl = button(root, 316, 4, 48, 48, "", [] { Device::closeWindow(); }, clear);
    rect(closeControl, 10, 10, 28, 28, panel, 8);
    auto closeGlyph = icon(closeControl, 12, 12, Icon::close, dim);
    lv_image_set_pivot(closeGlyph, 12, 12);
    lv_image_set_scale(closeGlyph, 160);
#endif
    auto status = rect(root, 366, 4, 224, 48, clear, 10);
    label(status, 2, 5, 204, "AI: "+(!cfg.demo && cfg.provider == "ChatGPT" && ai.connected ? string("ChatGPT connected") : ai.status), 14,
          cfg.demo       ? 0xd5b7ff
          : ai.connected ? good
                         : bad,
          LV_TEXT_ALIGN_RIGHT);
    label(status,2,25,204, string("PC: ")+(
#ifdef ARDUINO
        UsbLink::connected()?"USB":
#endif
        ai.hostOnline?"linked":"offline")+"  Mic: "+(cfg.demo?"demo":!cfg.voice?"off":ai.voiceReady?"ready":"check"),14,dim,LV_TEXT_ALIGN_RIGHT);
    rect(status, 214, 9, 8, 8, cfg.demo ? violet : ai.connected ? good : bad, 4);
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
    const Page pages[]={Desk,Chat,Focus,Music,System};
    const Image icons[]={Icon::desk,Icon::chat,Icon::focus,Icon::music,Icon::monitor};
    for(int i=0;i<5;i++){
        int x=7+i*158;Page p=pages[i];
        bool on=current==p||(current==History&&p==Chat);
        auto b=button(root,x,419,154,55,names[p],[p]{go(p);},on?0x281443:clear,icons[i],on?0xd3abff:dim,16);
        if(on){rect(root,x+37,413,80,3,accent,1);lv_obj_set_style_bg_grad_color(b,col(0x1a102d),0);lv_obj_set_style_bg_grad_dir(b,LV_GRAD_DIR_VER,0);}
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
        if (!cfg.demo && cfg.provider == "ChatGPT" && !ai.connected && ::PcAwareness::intent(s).empty()) {
            draft = s;
            ai.notify("Connect your ChatGPT account first");
            return false;
        }
        draft.clear();
        ai.ask(s);
#if defined(_WIN32)||defined(ARDUINO)
        if(ai.openScreen){
            ai.openScreen=false;ai.openChat=false;
            if(!ai.screenQuestionDraft.empty())screenQuestion=std::move(ai.screenQuestionDraft);
            ai.screenDiscard();go(ScreenPreview);return true;
        }
#endif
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
    label(root,28,166,744,secret?"Hidden input / Apply to save":fieldName=="Message"?"Type a message / Send when ready":"Edit value / Apply to save",14,dim,LV_TEXT_ALIGN_LEFT);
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
bool mediaPlaying() {
#if defined(_WIN32)||defined(ARDUINO)
    return ai.hostOnline && ai.playing;
#else
    return (cfg.demo||ai.hostOnline)&&ai.playing;
#endif
}
bool actualPCLinked() {
#if defined(_WIN32)||defined(ARDUINO)
    return ai.hostOnline;
#else
    return !cfg.demo && ai.hostOnline;
#endif
}
void desk() {
    scene();
    auto hit = rect(root, 291, 91, 228, 224, clear);
    bind(hit, [] { go(Chat); });
    // One contextual shortcut rather than several permanent controls.
    // AI errors take priority; the connection indicator remains in the header.
    if (ai.mood==Mood::Error) {
        auto tag=rect(root,607,65,166,32,0x241442,10);
        label(tag,4,8,158,"AI error",14,bad,LV_TEXT_ALIGN_CENTER);
        bind(tag,[]{go(Chat);});
    } else if (timer.started()) {
        auto card=rect(root,572,65,204,43,0x241442,12);
        outline(card,0x4b3766);icon(card,11,11,Icon::focus,violet);
        deskContextLabel=label(card,43,13,152,"",16,fg);
        bind(card,[]{go(Focus);});
    } else if (mediaPlaying()) {
        auto card=rect(root,552,65,224,43,0x241442,12);
        outline(card,0x4b3766);icon(card,11,11,Icon::music,violet);
        label(card,43,13,170,ai.track.empty()?"Now playing":ai.track,14,fg);
        bind(card,[]{go(Music);});
#ifdef ARDUINO
    } else if(cfg.character==3&&!Scene::hasSkin()){
        button(root,572,65,204,43,ai.skinSyncPending?"Syncing skin...":"Sync PC skin",[]{go(SkinEditor);},panel,Icon::spark);
#endif
    } else if (ai.mood != Mood::Idle && !ai.busy) {
        auto tag = rect(root, 607, 65, 166, 32, 0x241442, 10);
        label(tag, 4, 8, 158, moods[int(ai.mood)], 14, violet, LV_TEXT_ALIGN_CENTER);
    }
    command();
}
void chat() {
    auto avatar = lv_image_create(root);
    lv_image_set_src(avatar, Scene::avatar(lv_tick_get(), sceneMood()));
    lv_obj_set_pos(avatar, 23, 62);
    mini = avatar;
    label(root, 98, 76, 208, "Conversation", 24);
#if defined(_WIN32)||defined(ARDUINO)
    button(root,310,68,118,46,"Screen",[]{go(ScreenPreview);},soft,Icon::monitor,fg,14);
#endif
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
#if defined(_WIN32)||defined(ARDUINO)
void screenPreview(){
    title("Ask about my screen",Chat,true);
    auto displayLabel=[](const string& target){return target=="active"?"Active display":target=="all"?"All displays":"Primary display";};
    auto canvas=rect(root,24,126,430,270,panel,14);outline(canvas,stroke);
    bool ready=ai.screenPreviewData.size()==Net::screenPreviewBytes;
    if(ready){
        screenDesc.header.magic=LV_IMAGE_HEADER_MAGIC;screenDesc.header.cf=LV_COLOR_FORMAT_RGB565;
        screenDesc.header.w=220;screenDesc.header.h=124;screenDesc.header.stride=440;
        screenDesc.data_size=Net::screenPreviewBytes;
        screenDesc.data=reinterpret_cast<const uint8_t*>(ai.screenPreviewData.data());
        lv_image_cache_drop(&screenDesc);
        auto img=lv_image_create(canvas);lv_image_set_src(img,&screenDesc);lv_image_set_scale(img,460);
        lv_obj_set_pos(img,(430-220)/2,(270-124)/2);
        label(canvas,8,242,414,string("Review: ")+displayLabel(ai.screenCapturedTarget),14,dim,LV_TEXT_ALIGN_CENTER);
    }else if(!ai.screenAnswer.empty()){
        auto scroll=list(canvas,14,14,400,240);label(scroll,0,1,390,ai.screenAnswer,16,fg,LV_TEXT_ALIGN_LEFT,true);
    }else{
        label(canvas,12,68,406,ai.screenPending?"Working on your PC...":displayLabel(ai.screenTarget),24,fg,LV_TEXT_ALIGN_CENTER);
        label(canvas,36,114,358,ai.screenIssue.empty()?"Review one frame. Sends only these preview pixels to local vision. For fine text use PC Manager detailed review.":ai.screenIssue,16,dim,LV_TEXT_ALIGN_CENTER,true);
    }
#ifdef _WIN32
    button(root,470,125,306,46,"PC manager / vision setup",[]{if(!Device::openIntegrations())ai.notify("PC manager missing");},panel,Icon::settings,fg,14);
#else
    label(root,470,131,306,"Enable in PC manager",20,violet);
    label(root,470,164,306,"USB or paired Wi-Fi",14,dim);
#endif
    button(root,470,176,306,39,string("Display: ")+displayLabel(ai.screenTarget),[]{
        if(ai.screenPending)return;
        ai.screenDiscard();ai.screenTarget=ai.screenTarget=="primary"?"active":ai.screenTarget=="active"?"all":"primary";
        ai.changed=true;
    },panel,Icon::monitor,fg,14);
    button(root,470,220,306,40,ready?"Capture again":"Capture display",[]{if(!ai.screenPending)ai.screenCapture();},soft,Icon::monitor,fg,14);
    button(root,470,265,306,38,"Edit question",[]{
        edit("Screen question",screenQuestion,[](string q){if(q.empty()||q.size()>1500)return false;screenQuestion=q;return true;});
    },panel,Icon::keyboard,fg,14);
    button(root,470,308,306,45,"Send reviewed frame",[]{ai.screenAsk(screenQuestion);},ready&&!ai.screenPending?accent:soft,Icon::send);
    button(root,470,362,306,34,"Discard",[]{ai.screenDiscard();},panel,nullptr,dim,14);
}

#endif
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
        if(timer.mode!=i){
            // Prevent a stray tap from throwing away a running session.
            if(timer.running){ai.notify("Pause the timer before switching");return;}
            timer.mode=i;timer.reset();refresh();
        }
    },timer.mode==i?accent:panel,nullptr,timer.mode==i?fg:dim);
    auto card=rect(root,24,126,752,273,panel,20);outline(card,stroke);
    countdown=label(card,160,14,432,timer.value(),48,fg,LV_TEXT_ALIGN_CENTER);
    focusStatus=label(card,160,70,432,timer.running?"Session running":!timer.remaining?"Session complete":timer.started()?"Session paused":timer.mode?"Break duration":"Focus duration",16,dim,LV_TEXT_ALIGN_CENTER);
    auto progress=rect(card,22,102,708,6,stroke,3);
    unsigned max=unsigned(timer.seconds[timer.mode])*1000;
    focusProgress=rect(progress,0,0,std::max(1,int(std::min<uint64_t>(708,uint64_t(timer.left())*708/max))),6,violet,3);
    button(card,22,125,117,47,"-5 min",[]{timer.adjust(-5);refresh();},soft);
    button(card,150,125,290,47,timer.running?"Pause":timer.remaining?"Start":"Restart",[]{timer.toggle();refresh();},accent,timer.running?Icon::pause:Icon::play);
    button(card,451,125,149,47,"Reset",[]{timer.reset();refresh();},soft);
    button(card,611,125,119,47,"+5 min",[]{timer.adjust(5);refresh();},soft);
    label(card,20,181,712,"Drag dial  /  10 seconds per step",16,dim,LV_TEXT_ALIGN_CENTER);
    // Full-surface relative dial. Any touch starts at the current value, moving
    // actual alternating tick marks; never jump to an absolute thumb position.
    auto recess=rect(card,32,211,688,40,0x0b0814,11);outline(recess,0x49375f);
    auto face=rect(recess,5,4,678,32,0x332b43,7);
    lv_obj_set_style_bg_grad_color(face,col(0x120f1f),0);lv_obj_set_style_bg_grad_dir(face,LV_GRAD_DIR_VER,0);
    lv_obj_remove_flag(face,LV_OBJ_FLAG_OVERFLOW_VISIBLE);
    lv_obj_set_style_clip_corner(face,true,0);
    for(int k=0;k<64;k++){
        int h=k%6==0?24:k%3==0?18:10;
        dialTicks[k]=rect(face,6+k*11,(32-h)/2,k%6==0?2:1,h,k%6==0?0x917aa8:0x56476e,1);
    }
    auto positionTicks=[](int shift){
        // Six detents make one major division. Keep the visual phase across swipes.
        shift=((shift%66)+66)%66;
        for(int k=0;k<64;k++){
            int xx=6+k*11+shift;
            if(xx>=678)xx-=704;
            lv_obj_set_x(dialTicks[k],xx);
        }
    };
    positionTicks(dialPhase);
    focusDial=rect(card,32,207,688,49,clear);lv_obj_add_flag(focusDial,LV_OBJ_FLAG_PRESS_LOCK);
    lv_obj_set_ext_click_area(focusDial,5);dialHeld=false;
    bind(focusDial,[]{auto in=lv_indev_active();if(!in)return;lv_point_t p{};lv_indev_get_point(in,&p);
        dialHeld=true;dialStartX=p.x;dialSteps=0;},LV_EVENT_PRESSED);
    bind(focusDial,[positionTicks]{
        if(!dialHeld)return;auto in=lv_indev_active();if(!in)return;lv_point_t p{};lv_indev_get_point(in,&p);
        int drag=std::clamp(int(p.x)-dialStartX,-720,720);
        int step=drag/11,delta=step-dialSteps;
        if(delta){timer.adjustSeconds(delta*10);dialSteps=step;
            lv_label_set_text(countdown,timer.value().c_str());
            lv_label_set_text(focusStatus,timer.running?"Session running":"Duration adjusted");
        }
        positionTicks(dialPhase+drag);
    },LV_EVENT_PRESSING);
    auto release=[positionTicks]{if(dialHeld){dialPhase=((dialPhase+dialSteps*11)%66+66)%66;positionTicks(dialPhase);}dialHeld=false;};
    bind(focusDial,release,LV_EVENT_RELEASED);bind(focusDial,release,LV_EVENT_PRESS_LOST);
    label(card,32,252,120,"Decrease",14,dim);label(card,600,252,120,"Increase",14,dim,LV_TEXT_ALIGN_RIGHT);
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
    auto cover = rect(card, 22, 22, 220, 220, 0x211737, 16);
    lv_obj_set_style_bg_grad_color(cover, col(0x382451), 0);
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
        // Neutral artwork placeholder rather than a fake playback waveform.
        auto disk=rect(cover,54,44,112,112,0x332348,56);
        outline(disk,stroke);
        auto glyph=icon(disk,44,44,Icon::music,active?violet:dim);
        lv_image_set_scale(glyph,512);
        label(cover,12,176,196,active?"No album artwork":"Music",14,dim,LV_TEXT_ALIGN_CENTER);
    }
    string titleText = !ai.hostOnline ? "Connect your PC" : ai.track;
    string visibleTitle = displayText(titleText,24);
    bool longTitle = lv_text_get_width(visibleTitle.c_str(), visibleTitle.size(), &lv_font_montserrat_24, 0) > 459;
    auto track = label(card,266,longTitle?18:26,459,titleText,24,fg,LV_TEXT_ALIGN_CENTER,longTitle);
    if(longTitle){lv_obj_set_height(track,56);lv_label_set_long_mode(track,LV_LABEL_LONG_DOT);}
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
    bool spotify=ai.volumeKind=="spotify",available=ai.hostOnline&&ai.volume>=0&&spotify;
    if(available){
        button(volumeCard,8,9,49,46,"",[]{ai.media("quieter");},soft,Icon::minus);
        button(volumeCard,402,9,49,46,"",[]{ai.media("louder");},soft,Icon::plus);
        auto level=label(volumeCard,66,5,327,"Spotify volume  "+to_string(ai.volume)+"%",16,fg,LV_TEXT_ALIGN_CENTER);
        volumeSlider=lv_slider_create(volumeCard);lv_obj_set_pos(volumeSlider,77,38);lv_obj_set_size(volumeSlider,305,9);
        lv_slider_set_range(volumeSlider,0,100);lv_slider_set_value(volumeSlider,ai.volume,LV_ANIM_OFF);
        lv_obj_set_style_bg_color(volumeSlider,col(soft),LV_PART_MAIN);
        lv_obj_set_style_bg_color(volumeSlider,col(violet),LV_PART_INDICATOR);
        lv_obj_set_style_bg_color(volumeSlider,col(fg),LV_PART_KNOB);
        lv_obj_set_style_pad_all(volumeSlider,5,LV_PART_KNOB);
        lv_obj_set_ext_click_area(volumeSlider,12);lv_obj_add_flag(volumeSlider,LV_OBJ_FLAG_PRESS_LOCK);
        bind(volumeSlider,[level]{lv_label_set_text(level,("Spotify volume  "+to_string(lv_slider_get_value(volumeSlider))+"%").c_str());},LV_EVENT_VALUE_CHANGED);
        bind(volumeSlider,[]{ai.media("volume",lv_slider_get_value(volumeSlider));},LV_EVENT_RELEASED);
    }else{
        label(volumeCard,12,9,435,"Spotify volume",16,fg,LV_TEXT_ALIGN_CENTER);
        label(volumeCard,12,35,435,ai.volumeError.empty()?"Connect Spotify in Integrations (Premium)":ai.volumeError,14,dim,LV_TEXT_ALIGN_CENTER);
#ifdef _WIN32
        bind(volumeCard,[]{Device::openIntegrations();});
#endif
    }


}
void systemPage() {
    title("PC monitor");
    button(
        root, 516, 66, 260, 48, ai.companion, [] { go(Companion); }, panel, Icon::right,
        ai.hostOnline ? violet : dim);
    const char* items[] = {"CPU", "Memory", "Storage"};
    for (int i = 0; i < 3; i++) {
        auto card = rect(root, 24 + i * 255, 131, 242, 202, panel, 16);
        outline(card,stroke);
        label(card, 20, 24, 202, items[i], 20, dim,LV_TEXT_ALIGN_CENTER);
        percents[i] = label(card, 20, 68, 202, "", 48,fg,LV_TEXT_ALIGN_CENTER);
        auto bar = rect(card, 20, 148, 202, 12, soft, 6);
        label(card,20,174,202,"Used capacity",14,dim,LV_TEXT_ALIGN_CENTER);
        bars[i] = rect(bar, 0, 0, 1, 12, i == 0 ? 0xad51ff : i == 1 ? 0x68def1 : 0xf096cc, 6);
    }
    button(root, 24, 349, 370, 49, "Device information", [] { go(Diagnostics); }, panel, Icon::monitor);
    button(root, 406, 349, 370, 49, "Settings", [] { go(SettingsPage); }, soft, Icon::settings);
}
void row(int i, string name, string value, Fn fn, Color color = violet) {
    auto o = rect(root, 24, 126 + 56 * i, 752, 50, panel, 12);
    outline(o,stroke);
    label(o, 20, 15, 246, name);
    label(o, 280, 15, 408, value, 16, color, LV_TEXT_ALIGN_RIGHT);
    icon(o, 708, 13, Icon::right, dim);
    bind(o, std::move(fn));
}
void updatesPage(){
    title("Updates",SettingsPage,true);
    auto card=rect(root,24,65,752,100,panel,14);outline(card,stroke);
    label(card,16,9,720,"Installed version: "+(ai.updatesCurrent.empty()?string("Connecting..."):ai.updatesCurrent),18);
    label(card,16,34,720,"Latest: "+(ai.updatesLatest.empty()?string("Not checked"):ai.updatesLatest+" ("+ai.updatesChannel+")"),16,dim);
    label(card,16,60,720,ai.updatesMessage.empty()?"Connecting to local PC helper...":ai.updatesMessage,14,fg,LV_TEXT_ALIGN_LEFT,true);
    if(ai.updatesPhase=="mismatch"){
        label(root,24,191,752,"Restart Buddy with its matching PC helper.",18);
        return;
    }
    if(ai.updatesPhase=="store"){
        label(root,24,191,752,"Open Microsoft Store > Library > Get updates.",18);
        return;
    }
    button(root,24,176,236,44,updatesPreview?"Channel: Preview / RC":"Channel: Stable",[]{
        if(ai.updatesPending||ai.updatesBusy)return;
        updatesPreview=!updatesPreview;updatesConfirm=false;dirty=true;
    },soft,Icon::settings);
    button(root,272,176,244,44,"Check for updates",[]{
        if(ai.updatesBusy||ai.updatesPending)return;updatesConfirm=false;
        ai.updateAction("check",updatesPreview?"rc":"stable");
    },ai.updatesBusy?soft:accent,Icon::right);
    button(root,528,176,248,44,"Cancel operation",[]{
        if(ai.updatesBusy&&!ai.updatesPending)ai.updateAction("cancel",ai.updatesChannel);
        updatesConfirm=false;
    },soft,Icon::close);
    auto rail=rect(root,24,231,752,12,soft,6);
    if(ai.updatesProgress>0)rect(rail,0,0,752*ai.updatesProgress/100,12,accent,6);
    auto notes=rect(root,24,253,752,94,panel,12);
    lv_obj_add_flag(notes,LV_OBJ_FLAG_SCROLLABLE);
    label(notes,12,8,728,ai.updatesNotes.empty()?"Release notes appear here after checking.":ai.updatesNotes,14,dim,LV_TEXT_ALIGN_LEFT,true);
    if(updatesConfirm&&ai.updatesInstall){
        label(root,24,353,752,"Keep a backup. Windows installer prompts remain required.",14,dim);
        button(root,24,378,370,42,"Confirm trusted install",[]{updatesConfirm=false;ai.updateAction("install",ai.updatesChannel);dirty=true;},accent,Icon::right);
        button(root,406,378,370,42,"Go back",[]{updatesConfirm=false;dirty=true;},soft,Icon::close);
    }else{
        button(root,24,360,370,48,"Verify installer",[]{if(ai.updatesVerify&&!ai.updatesPending&&ai.updatesChannel==(updatesPreview?"rc":"stable"))ai.updateAction("verify",ai.updatesChannel);},ai.updatesVerify&&ai.updatesChannel==(updatesPreview?"rc":"stable")?accent:soft,Icon::monitor);
        button(root,406,360,370,48,"Install verified update",[]{if(ai.updatesInstall&&!ai.updatesPending&&ai.updatesChannel==(updatesPreview?"rc":"stable")){updatesConfirm=true;dirty=true;}},ai.updatesInstall&&ai.updatesChannel==(updatesPreview?"rc":"stable")?accent:soft,Icon::right);
    }
}
void settings() {
    title("Settings", Desk, true);
#ifdef _WIN32
    button(root,270,68,208,46,"Updates",[]{go(UpdatesPage);},panel,Icon::settings);
#elif defined(ARDUINO)
    label(root,270,83,208,"Updates on paired PC",16,dim,LV_TEXT_ALIGN_CENTER);
#endif
    button(root,490,68,286,46,"Theme: "+string(themeName(cfg.theme)),[]{go(ThemePage);},soft,Icon::palette);
    const char* headings[]={"AI connections","Companions","Voice & PC link","Network","Display & clock","Diagnostics"};
    string values[]={cfg.demo?"Demo mode":ai.status,avatarName(cfg.character),
        cfg.voice?"Microphone enabled":"Microphone & wake word",
        cfg.ssid.empty()?"Wi-Fi and connection":cfg.ssid,
        to_string(cfg.brightness)+"% brightness","Device info & tests"};
    Image icons[]={Icon::chat,Icon::robot,Icon::mic,Icon::wifi,Icon::monitor,Icon::settings};
    Page pages[]={Server,Appearance,Companion,Wireless,Display,Diagnostics};
    for(int i=0;i<6;i++){
        auto tile=rect(root,24+(i%2)*382,124+(i/2)*93,370,83,panel,14);
        outline(tile,stroke);
        auto chip=rect(tile,16,19,46,46,soft,12);
        icon(chip,11,11,icons[i],violet);
        label(tile,78,16,241,headings[i],20);
        label(tile,78,47,241,values[i],14,dim);
        icon(tile,332,30,Icon::right,dim);
        bind(tile,[page=pages[i]]{go(page);});
    }
}
void themePage(){
    title("Color theme",SettingsPage,true);
    label(root,460,80,310,"Rainbow palette / all screens",14,dim,LV_TEXT_ALIGN_RIGHT);
    for(int slot=0;slot<themeCount;slot++){
        const int i=themeDisplayOrder[slot];
        int x=24+(slot%4)*191,y=126+(slot/4)*91;
        auto tile=rect(root,x,y,179,83,panel,14);outline(tile,cfg.theme==i?violet:stroke);
        if(cfg.theme==i)lv_obj_set_style_border_width(tile,2,0);
        // Swatches are the actual color choices, never remapped by the current theme.
        auto sw=rect(tile,14,9,151,35,0,10);
        lv_obj_set_style_bg_color(sw,lv_color_hex(themeSwatch(i)),0);
        label(tile,6,51,167,string(themeName(i))+(cfg.theme==i?"  *":""),16,fg,LV_TEXT_ALIGN_CENTER);
        bind(tile,[i]{cfg.theme=i;UI::setTheme(i);Scene::setTheme(i);save();refresh();});
    }
    
}
const char* deckNames[]={"Play / pause","Previous track","Next track","Spotify volume -","Spotify volume +","Focus timer","Add 5 minutes","Screensaver","Open calculator","Open Notepad","Music page","PC monitor","Open selected app","Open OBS","Start stream","Stop stream","Start recording","Stop recording"};
const Image deckIcons[]={Icon::play,Icon::prev,Icon::next,Icon::minus,Icon::plus,Icon::focus,Icon::plus,Icon::moon,Icon::keyboard,Icon::chat,Icon::music,Icon::monitor,Icon::monitor,Icon::monitor,Icon::play,Icon::pause,Icon::play,Icon::pause};
void deckAction(int action,int slot){
    if(action==12&&ai.deckManaged){if(slot>=0&&slot<8&&ai.managedApps[slot])ai.media("deck_launch",slot);else ai.notify("Choose an app in PC manager");return;}
    switch(action){
    case 0:ai.media("toggle");break;case 1:ai.media("previous");break;case 2:ai.media("next");break;
    case 3:case 4:if(ai.volumeKind=="spotify")ai.media(action==3?"quieter":"louder");else ai.notify("Connect Spotify in Integrations");break;
    case 5:timer.toggle();go(Focus);break;case 6:timer.adjust(5);go(Focus);break;
    case 7:sleep(true);break;
    case 8:ai.media("calculator");break;case 9:ai.media("notepad");break;
    case 10:go(Music);break;case 11:go(System);break;
    case 13:ai.media("obs_open");break;case 14:ai.media("obs_start_stream");break;
    case 15:ai.media("obs_stop_stream");break;case 16:ai.media("obs_start_record");break;
    case 17:ai.media("obs_stop_record");break;
#ifdef _WIN32
    case 12:
        if(slot<0||slot>=8||!Device::launchApplication(cfg.deckApps[slot]))ai.notify("App unavailable - edit tile");
        else ai.notify("Opened selected app");
        break;
#endif
    }
}
void deckPage(){
    title("Quick deck");
#ifdef _WIN32
    button(root,280,68,224,46,"PC manager",[]{if(!Device::openIntegrations())ai.notify("Integration helper missing");},panel,Icon::settings);
#endif
    if(ai.deckManaged){
        deckSlot=-1;
        button(root,516,68,260,46,"PC-managed tiles",[]{
#ifdef _WIN32
            Device::openIntegrations();
#else
            ai.notify("Edit these tiles in the BOER PC manager");
#endif
        },soft,Icon::settings);
    }else button(root,516,68,260,46,deckSlot==-2?"Done editing":"Edit tiles",[]{deckSlot=deckSlot==-2?-1:-2;refresh();},soft,Icon::settings);
    for(int i=0;i<8;i++){
        int a=ai.deckManaged?ai.managedDeck[i]:cfg.deck[i],x=24+(i%4)*191,y=129+(i/4)*137;
        int tileColor=ai.deckManaged?ai.managedColors[i]:cfg.deckColors[i];string tileLabel=ai.deckManaged?ai.managedLabels[i]:cfg.deckLabels[i];
        auto tile=rect(root,x,y,179,123,0x1a1429,16);outline(tile,deckSlot==-2?violet:stroke);
        auto badge=rect(tile,65,12,49,49,0x332348,12);outline(badge,0x4c3769);
        icon(badge,12,12,deckIcons[a],violet);
        if(tileColor)lv_obj_set_style_bg_color(badge,lv_color_hex(themeSwatch(tileColor-1)),0);
        label(tile,7,70,165,tileLabel.empty()?deckNames[a]:tileLabel,16,fg,LV_TEXT_ALIGN_CENTER);
        label(tile,7,98,165,deckSlot==-2?"Tap to assign":a>=13?"OBS Studio":a<=4||a==8||a==9?"PC":"On device",14,dim,LV_TEXT_ALIGN_CENTER);
        bind(tile,[i,a]{if(deckSlot==-2){deckSlot=i;deckActionPage=0;go(DeckEdit);}else deckAction(a,i);});
    }
}
void deckEdit(){
    title("Assign tile "+to_string(deckSlot+1),DeckPage,true);
    int selected=std::clamp(deckSlot,0,7);
    button(root,294,68,113,46,"Name", [selected]{
        edit("Tile name",cfg.deckLabels[selected], [selected](string value){
            if(value.size()>24||value.find_first_of("\r\n")!=string::npos){ai.notify("Name: up to 24 characters");return false;}
            cfg.deckLabels[selected]=value;save();return true;
        });
    },soft,nullptr,fg,14);
    button(root,412,68,113,46,"Color", [selected]{cfg.deckColors[selected]=(cfg.deckColors[selected]+1)%(UI::themeCount+1);save();refresh();},soft,nullptr,fg,14);
    button(root,530,68,113,46,"Move >",[selected]{
        int next=(selected+1)%8;std::swap(cfg.deck[selected],cfg.deck[next]);
        std::swap(cfg.deckLabels[selected],cfg.deckLabels[next]);std::swap(cfg.deckApps[selected],cfg.deckApps[next]);std::swap(cfg.deckColors[selected],cfg.deckColors[next]);
        deckSlot=next;save();refresh();
    },soft,nullptr,fg,14);
#ifdef _WIN32
    button(root,648,68,128,46,"Choose app",[selected]{
        auto path=Device::chooseApplication();if(path.empty())return;
        cfg.deckApps[selected]=path;cfg.deck[selected]=12;
        auto pos=path.find_last_of("/\\");string name=pos==string::npos?path:path.substr(pos+1);
        if(name.size()>4)name.resize(name.size()-4);
        cfg.deckLabels[selected]=name.substr(0,24);save();deckSlot=-2;go(DeckPage);
    },accent,nullptr,fg,14);
#endif
    button(root,24,126,366,38,"Media & device",[]{deckActionPage=0;refresh();},deckActionPage==0?accent:soft);
    button(root,404,126,372,38,"OBS Studio & apps",[]{deckActionPage=1;refresh();},deckActionPage==1?accent:soft);
    int actions=deckActionPage?5:12;
    for(int i=0;i<actions;i++){
        int a=deckActionPage?13+i:i;
        int x=24+(i%3)*254,y=171+(i/3)*56;
        button(root,x,y,242,49,deckNames[a],[a]{
            if(deckSlot>=0&&deckSlot<8){cfg.deck[deckSlot]=a;save();}
            deckSlot=-2;go(DeckPage);
        },cfg.deck[std::clamp(deckSlot,0,7)]==a?accent:panel,deckIcons[a],fg,14);
    }
    if(deckActionPage){
        label(root,26,294,746,"OBS: enable WebSocket in OBS and configure the local integration.",14,dim,LV_TEXT_ALIGN_CENTER,true);
#ifdef _WIN32
        button(root,259,332,282,49,"Configure integrations",[]{if(!Device::openIntegrations())ai.notify("Integration helper missing");},soft,Icon::settings);
#endif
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
#ifdef ARDUINO
                 if(cfg.provider=="Gemini"||cfg.provider=="Claude"||cfg.provider=="PC relay")
                     cfg.server=cfg.host+(cfg.provider=="Gemini"?"/gemini/v1":cfg.provider=="Claude"?"/claude/v1":"/v1");
#endif
                 cfg.localVoice=false;cfg.voiceSelectionExplicit=true;
                 cfg.wake=false;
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
        lv_image_set_scale(face,405);
        lv_obj_set_pos(face,106,44);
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
#else
void skinEditor() {
    title("Custom skin",Appearance,true);
    auto preview=rect(root,24,124,340,273,0x0d0918,16);outline(preview,stroke);
    if(Scene::hasSkin()){
        auto face=lv_image_create(preview);lv_image_set_src(face,Scene::portrait(3));
        lv_image_set_scale(face,405);lv_obj_set_pos(face,106,44);lv_image_set_antialias(face,false);
        label(preview,10,232,320,cfg.skinName,16,fg,LV_TEXT_ALIGN_CENTER);
    }else{
        label(preview,14,92,312,"Sync your PC skin",24,fg,LV_TEXT_ALIGN_CENTER);
        label(preview,14,132,312,"Minecraft Drops style",16,dim,LV_TEXT_ALIGN_CENTER);
    }
    label(root,388,132,370,"Import and save a skin in the Windows app first.",18,fg,LV_TEXT_ALIGN_LEFT,true);
    button(root,382,205,394,60,ai.skinSyncPending?"Syncing...":"Sync skin from PC",[]{ai.requestSkin();},soft,Icon::spark);
    label(root,388,278,370,ai.skinSyncNote.empty()?"USB or paired Wi-Fi required.":ai.skinSyncNote,16,dim,LV_TEXT_ALIGN_LEFT,true);
    button(root,382,346,394,51,"Use this skin",[]{
        if(!Scene::hasSkin()){ai.notify("Sync the saved PC skin first");return;}
        cfg.character=3;Scene::setCharacter(3);save();go(Appearance);
    },Scene::hasSkin()?accent:panel,Icon::spark,Scene::hasSkin()?fg:dim);
}
#endif
void appearance() {
    title("Characters", SettingsPage, true);
    const Color accents[] = {0xb38aff,0xffd34e,0xd7abff,0x65e3cd,0xffa46d,0x83efba,0xf4c37a,0x9baeff,0xf0b5ed,0x9ecbff,0xff976b,0x8ae2cf};
    label(root,404,87,166,"Swipe for more",14,dim,LV_TEXT_ALIGN_RIGHT);
    button(root,584,68,192,46,"Desk aura",[]{deskDetailsReturn=Appearance;go(DeskDecorPage);},panel,Icon::spark,fg,16);
    gallery=rect(root,24,124,752,218,clear);
    lv_obj_add_flag(gallery,lv_obj_flag_t(LV_OBJ_FLAG_SCROLLABLE|LV_OBJ_FLAG_CLICKABLE));
    lv_obj_set_scroll_dir(gallery,LV_DIR_VER);
    lv_obj_set_scrollbar_mode(gallery,LV_SCROLLBAR_MODE_AUTO);
    lv_obj_set_style_bg_color(gallery,col(violet),LV_PART_SCROLLBAR);
    lv_obj_set_style_bg_opa(gallery,LV_OPA_60,LV_PART_SCROLLBAR);
    lv_obj_set_style_width(gallery,4,LV_PART_SCROLLBAR);
    int j=0;
    for (int i=0;i<12;i++){
        const bool selected=cfg.character==i;
        auto card=rect(gallery,(j%4)*190,(j/4)*227,178,216,selected?0x30204b:panel,16);
        outline(card,selected?accents[i]:stroke);
        auto artBox=rect(card,22,14,134,132,0x0d0918,15);
        bool ready=i!=3||Scene::hasSkin();
        if(ready){
            auto face=lv_image_create(artBox);
            lv_image_set_src(face,Scene::portrait(i));lv_obj_set_pos(face,3,0);
            lv_image_set_scale(face,256);lv_image_set_antialias(face,false);
            lv_obj_remove_flag(face,LV_OBJ_FLAG_CLICKABLE);
        }else label(artBox,0,26,134,"+",48,violet,LV_TEXT_ALIGN_CENTER);
        label(card,4,151,170,avatarName(i),16,fg,LV_TEXT_ALIGN_CENTER);
        auto tag=rect(card,10,177,158,30,selected?0x432961:0x21182f,9);
        label(tag,4,7,150,selected?"Selected":i==3?(ready?"Edit skin":
#ifdef ARDUINO
        "Sync PC skin"
#else
        "Import PNG"
#endif
        ):"Tap to select",14,selected?accents[i]:dim,LV_TEXT_ALIGN_CENTER);
        bind(card,[i]{
            avatarScroll=lv_obj_get_scroll_y(gallery);
#ifndef ARDUINO
            if(i==3){draftSlim=cfg.skinSlim;draftSkinName=cfg.skinName;skinApplied=false;skinDirty=false;Scene::setSlim(draftSlim);go(SkinEditor);return;}
#else
            if(i==3){go(SkinEditor);return;}
#endif
            cfg.character=i;Scene::setCharacter(i);save();refresh();
        });
        j++;
    }
    lv_obj_update_layout(gallery);lv_obj_scroll_to_y(gallery,avatarScroll,LV_ANIM_OFF);
    button(root,24,352,366,48,"Preview expressions",[]{stateReturn=Appearance;preview=Mood::Idle;go(States);},soft,Icon::spark);
    button(root,404,352,372,48,"Back to desk",[]{avatarScroll=0;go(Desk);},accent,Icon::desk);
}
void selectCloud(string provider){
    if(ai.busy){ai.notify("Wait for the current reply");return;}
    string route=provider=="Gemini"?"/gemini/v1":"/claude/v1";
#ifdef _WIN32
    string base="http://127.0.0.1:8768"+route;
    Device::startCompanion();Device::openIntegrations();
#else
    string base=cfg.host+route;
#endif
    if(cfg.server!=base||cfg.provider!=provider){cfg.server=base;cfg.provider=provider;cfg.model.clear();ai.chats={{}};draft.clear();}
    cfg.demo=false;save();ai.resetLink();go(Server);
    ai.notify("Configure "+provider+" API key in BOER PC manager");
}
void backends() {
    title("AI backends",Server,true);
#ifdef _WIN32
    button(root,480,68,296,46,"Continue with ChatGPT",[]{
        if(ai.busy){ai.notify("Wait for the current reply");return;}
        if(!Device::chatgptConnect()){ai.notify("Keep BOER-ChatGPT.exe beside BOER-AI.exe");return;}
        if(cfg.provider!="ChatGPT"||cfg.server!="http://127.0.0.1:8766/v1"){
            cfg.server="http://127.0.0.1:8766/v1";cfg.provider="ChatGPT";cfg.model.clear();ai.chats={{}};draft.clear();
        }
        cfg.demo=false;save();ai.resetLink();go(Server);ai.notify("Authorize in the connection window");
    },soft);
#endif
#ifndef ARDUINO
    const string host="http://127.0.0.1";
#else
    const string host="http://192.168.1.20";
#endif
    // All providers are visible at once. Paid cloud APIs and local options stay distinct.
    const char* names[]={"BoerGPT / Local","LM Studio","Ollama","PC relay","Custom endpoint","Gemini","Claude"};
    const char* hints[]={"OpenAI-compatible","Port 1234","Port 11434","Existing PC helper","Enter the address","Google API key on PC","Anthropic API key on PC"};
    const int order[]={0,1,2,3,4,5,6};
    for(int pos=0;pos<7;pos++){
        int i=order[pos];auto o=rect(root,24+(pos%2)*382,124+(pos/2)*68,370,60,panel,12);
        outline(o,cfg.provider==names[i]?violet:stroke);
        label(o,15,8,320,names[i],20,fg);label(o,15,35,320,hints[i],14,dim);icon(o,337,18,Icon::right,dim);
        bind(o,[i,host]{switch(i){case 0:setEndpoint(false,host+":1234/v1","BoerGPT");break;case 1:setEndpoint(false,host+":1234/v1","LM Studio");break;
            case 2:setEndpoint(false,host+":11434/v1","Ollama");break;case 3:setEndpoint(false,cfg.host+"/v1","PC relay");break;case 4:setEndpoint(false);break;
            case 5:selectCloud("Gemini");break;case 6:selectCloud("Claude");break;}});
    }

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
    else if(cfg.provider=="Gemini"||cfg.provider=="Claude")
        row(2,"PC manager","Configure provider key",[]{Device::openIntegrations();});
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
    button(root,568,68,208,46,"Voices",[]{go(VoiceChoices);},soft,Icon::music);
#ifdef _WIN32
    row(0,"Microphone",cfg.localVoice?(ai.sttEngine.empty()?"Windows default (automatic)":ai.sttEngine):"External - tap for Windows default",[]{
        if(ai.busy)return;
        cfg.localVoice=true;cfg.voiceSelectionExplicit=true;cfg.voice=true;cfg.wake=false;save();
        ai.resetLink();ai.hostAt=lv_tick_get();Device::startCompanion();refresh();
    });
#else
    row(0, "Address", cfg.host, [] { setEndpoint(true); });
#endif
#ifdef ARDUINO
    label(root,355,80,194,ai.hostOnline ? "PC connected" : "PC not connected",14,ai.hostOnline ? violet : dim,LV_TEXT_ALIGN_RIGHT);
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
        ai.resetLink();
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
        cfg.localVoice ? "Optional external service" :
#endif
        cfg.wake ? "On" : "Off", [] {
#ifdef _WIN32
        if(cfg.localVoice){setEndpoint(true);return;}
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
    row(4,
#ifdef _WIN32
        "PC Manager / Voice",cfg.voice?(ai.voiceReady?(!ai.voicePackIssue.empty()?ai.voicePackIssue:ai.ttsEngine.empty()?"Mic ready":ai.ttsEngine):ai.voiceIssue):"Voice setup and PC link"
#else
        "PC link", ai.companion
#endif
        , [] {
#ifdef _WIN32
            Device::startCompanion();ai.voiceAt=lv_tick_get();Device::openIntegrations(true);
#endif
            ai.hostAt = lv_tick_get();
    });
#endif
}
void voiceChoices() {
    title("Voices",Companion,true);
    button(root,590,68,186,46,"Refresh",[]{ai.loadVoicePreferences();},panel,Icon::right);
    const int chosen=voiceCandidate>=0?voiceCandidate:std::max(0,ai.voiceSelected);
    string currentVoice=ai.voicePrefsReady?(ai.voiceSelected>=0?VoiceCatalog::names[ai.voiceSelected]:"Other PC voice"):"Not connected";
    label(root,24,119,752,"Current voice: "+currentVoice,16,dim,LV_TEXT_ALIGN_CENTER);
    for(int i=0;i<VoiceCatalog::count;i++){
        int x=(i<4?24:119)+(i%4)*190,y=150+(i/4)*68;
        bool available=ai.voicePrefsReady&&(ai.voiceChoiceMask&(1u<<i));
        bool on=i==chosen;
        auto card=rect(root,x,y,180,60,on&&available?accent:panel,12);
        outline(card,on&&available?violet:stroke);
        label(card,11,7,158,VoiceCatalog::names[i],20,available?fg:dim,LV_TEXT_ALIGN_CENTER);
        string subtitle=!available?"Unavailable":i==ai.voiceSelected?"In use":i==0?"Recommended":"Conversational";
        label(card,11,36,158,subtitle,14,available?(on?fg:dim):dim,LV_TEXT_ALIGN_CENTER);
        bind(card,[i]{if(!ai.voicePrefsPending&&(ai.voiceChoiceMask&(1u<<i))){voiceCandidate=i;refresh();}});
    }
    label(root,24,292,752,ai.voicePrefsNote.empty()?"Connect the PC to check the included voices":ai.voicePrefsNote,16,dim,LV_TEXT_ALIGN_CENTER,true);
    bool ready=ai.voicePrefsReady&&!ai.voicePrefsPending&&(ai.voiceChoiceMask&(1u<<chosen));
    button(root,24,343,370,53,"Preview",[]{ai.chooseVoice(voiceCandidate>=0?voiceCandidate:std::max(0,ai.voiceSelected),true);},ready?soft:panel,Icon::play,ready?fg:dim);
    button(root,406,343,370,53,"Use selected voice",[]{ai.chooseVoice(voiceCandidate>=0?voiceCandidate:std::max(0,ai.voiceSelected),false);},ready?accent:panel,Icon::right,ready?fg:dim);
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
#ifdef ARDUINO
    if(cfg.followPcClock){
        if(ai.pcClock.known)return "PC timezone (auto)";
        return "PC timezone (waiting)";
    }
#endif
    if (cfg.localTime)
        return "Local time";
    int m = abs(cfg.utcMinutes);
    char b[24];
    snprintf(b, sizeof(b), "UTC %c%02d:%02d", cfg.utcMinutes < 0 ? '-' : '+', m / 60, m % 60);
    return b;
}
void display() {
    title("Display and clock", SettingsPage, true);
    button(root,490,68,286,46,"Desk & clock style",[]{go(DeskStyle);},soft,Icon::spark);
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
#ifdef ARDUINO
                        cfg.utcMinutes=ai.pcClock.effective(cfg.followPcClock,cfg.utcMinutes);
                        cfg.followPcClock=false;
#endif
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
        root, 278, 342, 240, 51,
#ifdef ARDUINO
        "Use PC time",
#else
        "Reset clock",
#endif
        [] {
#ifdef ARDUINO
            cfg.localTime = false;cfg.followPcClock=true;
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
void beginRoomEdit();
void deskStyle(){
    title("Desk & clock",Display,true);
    label(root,475,87,300,"Make Buddy yours",14,dim,LV_TEXT_ALIGN_RIGHT);
    const char* titles[]={"Room & weather","Desk clock","Screensaver","Focus sounds"};
    string values[]={string(roomNames[cfg.roomStyle])+" / "+backgroundNames[cfg.background],
        deskClockNames[cfg.deskClockStyle],clockNames[cfg.clockStyle],
        cfg.chimeVolume?to_string(cfg.chimeVolume)+"% bell":"Muted"};
    Page pages[]={RoomStyle,DeskClockStyle,SaverStyle,ChimeSettings};
    Image icons[]={Icon::desk,Icon::focus,Icon::moon,Icon::music};
    for(int i=0;i<4;i++){
        auto tile=rect(root,24+(i%2)*382,128+(i/2)*126,370,110,panel,16);outline(tile,stroke);
        icon(tile,18,19,icons[i],violet);label(tile,62,18,280,titles[i],24,fg);
        label(tile,62,60,290,values[i],16,dim);icon(tile,336,79,Icon::right,dim);
        bind(tile,[p=pages[i]]{go(p);});
    }
    button(root,24,369,370,42,"Room creator",[]{beginRoomEdit();},accent,Icon::desk,fg,16);
    button(root,406,369,370,42,"Desk details / aura",[]{deskDetailsReturn=DeskStyle;go(DeskDecorPage);},panel,Icon::spark,fg,16);
}
int roomSelected=-1, roomCatalog=0;
bool roomMoving=false,roomPresetOpen=false;
int roomPresetPick=0;
RoomEditor::Undo roomUndo{};
RoomEditor::Layout& activeRoom(){return cfg.rooms[cfg.roomSlot];}
void beginRoomEdit(){if(roomDragActive)finishRoomDrag(false);roomSelected=-1;roomMoving=false;roomUndo.clear();roomPresetOpen=false;go(RoomEditorPage);}
void roomChange(){roomUndo.clear();roomUndo.before=activeRoom();}
void roomSave(){activeRoom()=RoomEditor::sanitize(activeRoom());roomUndo.remember(cfg.roomSlot,roomUndo.before,activeRoom());save();refresh();}
void finishRoomDrag(bool repaint){
    bool changed=roomDragChanged&&cfg.roomSlot==roomDragSlot&&activeRoom()==roomDragExpected&&activeRoom()!=roomDragOriginal;
    roomDragActive=false;roomDragChanged=false;roomDragIndex=-1;
    if(changed){activeRoom()=RoomEditor::sanitize(activeRoom());roomUndo.remember(roomDragSlot,roomDragOriginal,activeRoom());save();}
    if(repaint)refresh();
}
bool roomPointer(int& x,int& y){
    auto in=lv_indev_active();if(!in)return false;lv_point_t p{};lv_indev_get_point(in,&p);
    // Pixel scene coordinates. Pointer remains clamped through a slide that
    // leaves the canvas so a dragged item's grab offset stays stable.
    x=std::clamp((p.x-24)*5/7,0,399);y=std::clamp((p.y-122)*5/7,0,139);return true;
}
void roomEditor(){
    if(roomPresetOpen){
        button(root,22,67,48,48,"",[]{roomPresetOpen=false;refresh();},panel,Icon::back);
        label(root,86,76,370,"Room layouts",24);
        auto candidate=RoomEditor::preset(roomPresetPick);candidate.weather=activeRoom().weather;
        Scene::setRoomStyle(cfg.roomStyle);Scene::setDeskDecor(cfg.deskDecor);
        Scene::setCustomRoom(true,candidate);
        auto canvas=rect(root,24,122,560,196,0x1e1830,0);
        auto image=lv_image_create(canvas);lv_image_set_src(image,Scene::render(lv_tick_get(),Mood::Idle,12,0,false));
        if(RoomEditor::movingWeather(candidate))roomWeatherArt=image;
        lv_image_set_pivot(image,0,0);lv_image_set_scale(image,179);lv_obj_set_pos(image,0,0);
        for(int i=0;i<RoomEditor::presetCount;i++)
            button(root,594,122+i*33,182,30,RoomEditor::presetNames[i],[i]{roomPresetPick=i;refresh();},roomPresetPick==i?accent:panel,nullptr,fg,14);
        label(root,24,323,752,"Preview only. Every object can be moved, resized or repainted.",14,dim);
        button(root,24,348,180,40,"Cancel",[]{roomPresetOpen=false;refresh();},panel);
        button(root,214,348,180,40,"Clear room",[]{
            if(activeRoom()!=RoomEditor::Layout{}){roomChange();activeRoom()={};roomSave();}
            roomPresetOpen=false;roomSelected=-1;roomMoving=false;refresh();
        },panel);
        button(root,404,348,372,40,"Replace Room "+to_string(cfg.roomSlot+1),[]{
            auto next=RoomEditor::preset(roomPresetPick);next.weather=activeRoom().weather;
            if(activeRoom()!=next){roomChange();activeRoom()=next;roomSave();}
            roomPresetOpen=false;roomSelected=-1;roomMoving=false;refresh();
        },accent);
        label(root,24,393,752,"Only this room changes. Undo restores your previous layout.",12,dim);
        return;
    }
    title("Room creator",DeskStyle,true);
#if defined(_WIN32)||defined(ARDUINO)
    button(root,300,68,92,46,"Web edit",[]{ai.openRoomEditor();},panel,nullptr,fg,14);
#endif
    button(root,400,68,116,46,"Room "+to_string(cfg.roomSlot+1),[]{
        cfg.roomSlot=(cfg.roomSlot+1)%RoomEditor::slots;roomSelected=-1;roomMoving=false;roomUndo.clear();save();refresh();
    },panel,nullptr,fg,14);
    button(root,526,68,132,46,cfg.customRoom?"Room active":"Preview only",[]{cfg.customRoom=!cfg.customRoom;save();refresh();},cfg.customRoom?accent:panel,nullptr,fg,14);
    button(root,668,68,108,46,"Apply & exit",[]{
        const bool previouslyActive=cfg.customRoom;
        cfg.customRoom=true;
        if(save()){go(Desk);return;}
        // Keep the draft, undo history and failure notice for an explicit retry.
        // Do not claim that a preview is active when its settings were not saved.
        cfg.customRoom=previouslyActive;refresh();
    },soft,nullptr,fg,14);
    auto& room=activeRoom();
    // 800x280 room image is scaled to 560x196 with a touch overlay.
    Scene::setRoomStyle(cfg.roomStyle);Scene::setDeskDecor(cfg.deskDecor);
    Scene::setCustomRoom(true,room);
    auto canvas=rect(root,24,122,560,196,0x1e1830,0);
    auto image=lv_image_create(canvas);lv_image_set_src(image,Scene::render(lv_tick_get(),Mood::Idle,12,0,false));
    if(RoomEditor::movingWeather(room))roomWeatherArt=image;
    lv_image_set_pivot(image,0,0);lv_image_set_scale(image,179);lv_obj_set_pos(image,0,0);
    lv_obj_clear_flag(image,LV_OBJ_FLAG_CLICKABLE);
    if(roomSelected>=room.count)roomSelected=-1;
    auto marker=rect(canvas,0,0,1,1,clear,2);
    lv_obj_set_style_bg_opa(marker,LV_OPA_TRANSP,0);
    lv_obj_set_style_border_width(marker,2,0);
    lv_obj_set_style_border_color(marker,col(0xe6d5ff),0);
    lv_obj_clear_flag(marker,LV_OBJ_FLAG_CLICKABLE);
    auto selection=[marker]{
        auto& r=activeRoom();
        if(roomSelected<0||roomSelected>=r.count){lv_obj_add_flag(marker,LV_OBJ_FLAG_HIDDEN);return;}
        auto b=RoomEditor::footprint(r.items[roomSelected]);lv_obj_remove_flag(marker,LV_OBJ_FLAG_HIDDEN);
        lv_obj_set_pos(marker,(b.left-2)*7/5,(b.top-2)*7/5);
        lv_obj_set_size(marker,(b.right-b.left+4)*7/5,(b.bottom-b.top+4)*7/5);
    };
    selection();
    lv_obj_add_flag(canvas,LV_OBJ_FLAG_PRESS_LOCK);
    bind(canvas,[selection]{
        if(roomMoving)return;
        int x,y;if(!roomPointer(x,y))return;
        auto& r=activeRoom();
        roomSelected=RoomEditor::hit(r,x,y);roomDragIndex=roomSelected;
        roomDragActive=true;roomDragChanged=false;roomPointerX=x;roomPointerY=y;roomDragPaint=0;
        roomDragExpected=roomDragOriginal=r;roomDragSlot=cfg.roomSlot;
        if(roomDragIndex>=0){
            auto o=r.items[roomDragIndex];roomGrabX=x-o.x;roomGrabY=y-o.y;
        }
        selection();
    },LV_EVENT_PRESSED);
    bind(canvas,[image,selection]{
        if(!roomDragActive||roomMoving||roomDragIndex<0||roomDragIndex>=activeRoom().count)return;
        if(cfg.roomSlot!=roomDragSlot||activeRoom()!=roomDragExpected){finishRoomDrag(true);return;}
        int x,y;if(!roomPointer(x,y))return;
        if(!roomDragChanged&&std::abs(x-roomPointerX)+std::abs(y-roomPointerY)<4)return;
        auto& room=activeRoom();auto& o=room.items[roomDragIndex];auto next=o;
        next.x=x-roomGrabX;next.y=y-roomGrabY;next=RoomEditor::sanitize(next);
        if(next==o)return;
        if(!roomDragChanged)roomDragChanged=true;
        o=next;roomDragExpected=room;
        // One shared framebuffer and existing cache, no extra image allocations
        // or flash writes during drag. Limit live preview paint to ~30 Hz.
        uint32_t now=lv_tick_get();
        if(!roomDragPaint||now-roomDragPaint>=34u){
            Scene::setCustomRoom(true,room);
            const auto* scene=Scene::render(now,Mood::Idle,12,0,false);
            if(scene){lv_image_cache_drop(scene);lv_image_set_src(image,scene);}
            lv_obj_invalidate(image);selection();roomDragPaint=now;
        }
    },LV_EVENT_PRESSING);
    bind(canvas,[]{
        if(roomMoving&&roomSelected>=0&&roomSelected<activeRoom().count){
            int x,y;if(roomPointer(x,y)){
                auto& o=activeRoom().items[roomSelected];auto next=RoomEditor::moveAtCenter(o,x,y);
                roomMoving=false;if(next==o){refresh();return;}roomChange();o=next;roomSave();return;
            }
        }
        if(roomDragActive)finishRoomDrag(true);
    },LV_EVENT_RELEASED);
    bind(canvas,[]{if(roomDragActive)finishRoomDrag(true);},LV_EVENT_PRESS_LOST);
    label(root,594,124,180,"Furniture catalog",16,fg);
    button(root,594,148,49,43,"<",[]{roomCatalog=(roomCatalog+RoomEditor::types-1)%RoomEditor::types;refresh();},panel);
    button(root,727,148,49,43,">",[]{roomCatalog=(roomCatalog+1)%RoomEditor::types;refresh();},panel);
    label(root,645,152,80,RoomEditor::furniture[roomCatalog],14,violet,LV_TEXT_ALIGN_CENTER,true);
    button(root,594,199,182,42,"+ Add ("+to_string(room.count)+"/10)",[]{
        auto& r=activeRoom();if(r.count>=RoomEditor::capacity){ai.notify("Room is full. Remove an object first.");return;}
        roomChange();auto item=RoomEditor::spawn(r,roomCatalog);roomSelected=r.count++;r.items[roomSelected]=item;roomMoving=false;roomSave();
    },accent,nullptr,fg,16);
    button(root,594,247,182,32,string("Wall: ")+RoomEditor::walls[room.wall],[]{roomChange();activeRoom().wall=(activeRoom().wall+1)%RoomEditor::surfaces;roomSave();},panel,nullptr,fg,14);
    button(root,594,284,182,34,string("Floor: ")+RoomEditor::floors[room.floor],[]{roomChange();activeRoom().floor=(activeRoom().floor+1)%RoomEditor::surfaces;roomSave();},panel,nullptr,fg,14);
    auto selected=roomSelected>=0;
    string status=roomMoving?"Tap where the selected item should move":selected?string(RoomEditor::furniture[room.items[roomSelected].type])+" selected - drag to move, or tap Next":room.count?"Tap furniture to select, then drag or edit":"Choose furniture from the catalog, then tap Add";
    label(root,24,323,560,status,14,roomMoving?0xf0cc87:dim);
    button(root,594,320,182,27,string("Window: ")+RoomEditor::weatherNames[room.weather],[]{
        roomChange();auto& r=activeRoom();r.weather=(r.weather+1)%RoomEditor::weatherModes;roomSave();
        if(r.weather&&!RoomEditor::movingWeather(r))ai.notify("Add a Window to see weather");
    },room.weather?soft:panel,nullptr,fg,14);
    const int y=348,h=40;
    auto change=[selected](int action){
        if(!selected||roomSelected<0||roomSelected>=activeRoom().count||(action==2&&roomSelected+1>=activeRoom().count))return;
        roomChange();auto& r=activeRoom();auto& o=r.items[roomSelected];
        if(action==0)o.color=(o.color+1)%RoomEditor::colors;
        if(action==1)o.size=(o.size+1)%3;
        if(action==2&&roomSelected+1<r.count){std::swap(o,r.items[roomSelected+1]);roomSelected++;}
        if(action==3){for(int i=roomSelected;i<r.count-1;i++)r.items[i]=r.items[i+1];r.items[--r.count]={};roomSelected=-1;roomMoving=false;}
        roomSave();
    };
    button(root,24,y,94,h,roomMoving?"Cancel":"Move",[selected]{if(selected){roomMoving=!roomMoving;refresh();}},roomMoving?accent:panel,nullptr,selected?fg:dim,14);
    button(root,124,y,94,h,selected?RoomEditor::palette[room.items[roomSelected].color]:"Color",[change]{change(0);},panel,nullptr,selected?fg:dim,14);
    button(root,224,y,80,h,selected?string("Size ")+to_string(room.items[roomSelected].size+1):"Size",[change]{change(1);},panel,nullptr,selected?fg:dim,14);
    button(root,310,y,76,h,"Front",[change]{change(2);},panel,nullptr,selected&&roomSelected+1<room.count?fg:dim,14);
    button(root,392,y,70,h,"Next",[]{if(activeRoom().count>0){roomSelected=(roomSelected+1)%activeRoom().count;roomMoving=false;refresh();}},panel,nullptr,room.count?fg:dim,14);
    button(root,468,y,92,h,"Delete",[change]{change(3);},panel,nullptr,selected?fg:dim,14);
    button(root,566,y,92,h,"Undo",[]{
        if(!roomUndo.available(cfg.roomSlot,activeRoom())){roomUndo.clear();refresh();return;}
        activeRoom()=roomUndo.before;roomUndo.clear();roomSelected=-1;roomMoving=false;save();refresh();
    },panel,nullptr,roomUndo.available(cfg.roomSlot,activeRoom())?fg:dim,14);
    button(root,664,y,110,h,"Layouts",[]{roomPresetOpen=true;roomPresetPick=0;refresh();},soft,nullptr,fg,14);
    label(root,24,393,752,cfg.customRoom?"Room is active. Changes save locally as you edit.":"Preview only. Apply & exit to use this room; your presets stay intact.",12,dim);
}

void deskDecor(){
    title("Desk details",deskDetailsReturn,true);
    button(root,470,68,146,46,"Preview desk",[]{go(Desk);},soft,Icon::desk,fg,14);
    button(root,628,68,148,46,"Reset",[]{cfg.deskDecor={};save();refresh();},panel,nullptr,dim,16);
    for(size_t i=0;i<DeskDecor::Count;i++){
        auto row=rect(root,24,119+int(i)*57,752,53,panel,12);
        label(row,14,17,257,DeskDecor::titles[i],18,fg);
        const int value=DeskDecor::sanitize(i,cfg.deskDecor[i]);
        auto prev=button(row,284,3,48,47,"-",[i]{cfg.deskDecor[i]=DeskDecor::next(i,cfg.deskDecor[i],-1);save();refresh();},soft);
        (void)prev;
        label(row,343,17,334,DeskDecor::names[i][value],18,violet,LV_TEXT_ALIGN_CENTER);
        button(row,690,3,48,47,"+",[i]{cfg.deskDecor[i]=DeskDecor::next(i,cfg.deskDecor[i],1);save();refresh();},soft);
        // Every setting is saved locally. Tap Desk in the bottom bar to preview.
    }
}
void roomStyle(){
    title("Room & weather",DeskStyle,true);
    for(int i=0;i<5;i++)button(root,24+i*152,122,144,48,roomNames[i],[i]{cfg.roomStyle=i;save();refresh();},cfg.roomStyle==i?accent:panel,nullptr,fg,14);
    label(root,24,181,360,"Preset room atmosphere",20,fg);
    label(root,440,186,330,"Swipe down for more",14,dim,LV_TEXT_ALIGN_RIGHT);
    weatherList=list(root,24,211,752,123);
    const int modes[]={0,1,2,3,4,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20};
    for(int j=0;j<int(sizeof(modes)/sizeof(modes[0]));j++){int i=modes[j];button(weatherList,(j%3)*250,(j/3)*54,242,47,backgroundNames[i],[i]{
        weatherScroll=lv_obj_get_scroll_y(weatherList);cfg.background=i;ai.clearWeather();save();refresh();
    },cfg.background==i?accent:soft,nullptr,fg,14);}
    lv_obj_update_layout(weatherList);lv_obj_scroll_to_y(weatherList,weatherScroll,LV_ANIM_OFF);
    button(root,24,340,752,54,cfg.background==5?"Live weather: "+cfg.weatherCity:"Set live weather city",[]{
        edit("Weather city (Open-Meteo)",cfg.weatherCity,[](string value){
            if(value.size()<2||value.size()>64||value.find_first_of("\r\n")!=string::npos){ai.notify("Enter a city, 2-64 characters");return false;}
            cfg.weatherCity=value;cfg.background=5;ai.clearWeather();save();return true;
        });
    },cfg.background==5?accent:panel,Icon::wifi);
}
void saverStyle(){
    title("Screensaver style",DeskStyle,true);
    for(int i=0;i<4;i++)button(root,24+(i%2)*382,124+(i/2)*59,370,52,clockNames[i],[i]{cfg.clockStyle=i;save();refresh();},cfg.clockStyle==i?accent:panel);
    auto row=rect(root,24,253,752,66,panel,12);
    label(row,18,24,236,"Brightness",20);
    button(row,270,9,68,48,"-",[]{cfg.saverBrightness=std::max(10,cfg.saverBrightness-10);save();refresh();},soft);
    label(row,350,21,124,to_string(cfg.saverBrightness)+"%",20,violet,LV_TEXT_ALIGN_CENTER);
    button(row,488,9,68,48,"+",[]{cfg.saverBrightness=std::min(100,cfg.saverBrightness+10);save();refresh();},soft);
    button(root,24,340,752,54,"Preview screensaver",[]{sleep(true);},accent,Icon::moon);
}
void chimeSettings(){
    title("Focus sounds",DeskStyle,true);
    auto card=rect(root,24,126,752,202,panel,16);outline(card,stroke);
    label(card,24,20,704,"Warm bell",24,fg,LV_TEXT_ALIGN_CENTER);
    label(card,24,65,704,"A gentle three-note cue when your timer finishes.",16,dim,LV_TEXT_ALIGN_CENTER);
    button(card,120,111,90,55,"-",[]{cfg.chimeVolume=std::max(0,cfg.chimeVolume-10);save();refresh();},soft);
    label(card,215,126,322,cfg.chimeVolume?to_string(cfg.chimeVolume)+"%":"Muted",24,violet,LV_TEXT_ALIGN_CENTER);
    button(card,542,111,90,55,"+",[]{cfg.chimeVolume=std::min(100,cfg.chimeVolume+10);save();refresh();},soft);
    button(root,24,340,752,54,"Preview bell",[]{playFocusChime();},accent,Icon::play);
}
void deskClockStyle(){
    title("Desk clock",DeskStyle,true);
    const char* hints[]={"Original pixel display","Clean unboxed typography","Classic clock face","Just your companion","Wide modern digital"};
    for(int i=0;i<5;i++){
        int x=24+(i%2)*382,y=122+(i/2)*93;
        auto card=rect(root,x,y,i==4?752:370,83,panel,16);outline(card,cfg.deskClockStyle==i?violet:stroke);
        label(card,18,12,334,deskClockNames[i],20,fg);label(card,18,43,334,hints[i],16,dim);
        bind(card,[i]{cfg.deskClockStyle=i;save();refresh();});
    }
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
    if(deskContextLabel){
        string prefix=timer.mode?"Break ":"Focus ";
        string text=!timer.remaining?prefix+"done":timer.running?prefix+timer.value():"Paused "+timer.value();
        if(text!=lv_label_get_text(deskContextLabel))lv_label_set_text(deskContextLabel,text.c_str());
    }
    updateClock(false);
    if (countdown)
        lv_label_set_text(countdown, timer.value().c_str());
    if(focusProgress)lv_obj_set_width(focusProgress,std::max(1,int(std::min<uint64_t>(708,uint64_t(timer.left())*708/(unsigned(timer.seconds[timer.mode])*1000)))));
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
        if(saverText)lv_label_set_text(saverText,c.c_str());
        if(saverHour&&saverMinute){
            lv_obj_set_style_transform_rotation(saverHour,(h%12)*300+m*5,0);
            lv_obj_set_style_transform_rotation(saverMinute,m*60,0);
            lv_obj_set_style_opa(saverHour,c=="--:--"?LV_OPA_TRANSP:LV_OPA_COVER,0);
            lv_obj_set_style_opa(saverMinute,c=="--:--"?LV_OPA_TRANSP:LV_OPA_COVER,0);
        }
        if(saverDate)lv_label_set_text(saverDate,UI::displayText(date,20).c_str());
        if(saverInfo)lv_label_set_text(saverInfo,timer.running?("Focus   "+timer.value()).c_str():"Tap anywhere to return");
    }
}
void saverView(Obj cover){
    // Solid, true RGB565 background avoids banding / horizontal gradient lines.
    lv_obj_set_style_bg_color(cover,col(0x0a0714),0);
    lv_obj_set_style_bg_grad_dir(cover,LV_GRAD_DIR_NONE,0);
    for(int i=0;i<26;i++){
        int x=24+(i*137)%752,y=24+(i*61)%432;
        if(x>115&&x<685&&y>88&&y<364)continue;
        rect(cover,x,y,i%5==0?3:2,i%5==0?3:2,i%5==0?violet:0x4b3864,2);
    }
    label(cover,100,64,600,"BOER Buddy",20,dim,LV_TEXT_ALIGN_CENTER);
    auto clock=rect(cover,100,113,600,240,cfg.clockStyle==1||cfg.clockStyle==3?clear:0x151025,28);
    if(cfg.clockStyle!=1&&cfg.clockStyle!=3)outline(clock,0x3d2858);
    if(cfg.clockStyle==0){
        // 4 equal digit boxes around a perfectly centered colon.
        const int sx[]={9,79,79,9,0,0,9},sy[]={0,9,78,147,78,9,74};
        const int sw[]={70,9,9,70,9,9,70},sh[]={9,65,65,9,65,65,9};
        const int positions[]={83,186,326,429};
        for(int d=0;d<4;d++)for(int seg=0;seg<7;seg++)
            saverDigits[d][seg]=rect(clock,positions[d]+sx[seg],18+sy[seg],sw[seg],sh[seg],fg,3);
        rect(clock,295,66,10,10,violet,5);rect(clock,295,115,10,10,violet,5);
        saverDate=label(clock,0,190,600,"",20,dim,LV_TEXT_ALIGN_CENTER);
    }else if(cfg.clockStyle==1||cfg.clockStyle==3){
        saverText=label(clock,0,52,600,"--:--",48,fg,LV_TEXT_ALIGN_CENTER);
        if(cfg.clockStyle==3){
            // Centered high-contrast type with a restrained accent line.
            lv_obj_set_style_transform_scale_x(saverText,470,0);
            lv_obj_set_style_transform_scale_y(saverText,470,0);
            lv_obj_set_style_transform_pivot_x(saverText,300,0);
            lv_obj_set_style_transform_pivot_y(saverText,27,0);
            lv_obj_set_style_clip_corner(clock,false,0);
        }
        rect(clock,264,151,72,3,violet,2);
        saverDate=label(clock,0,177,600,"",24,dim,LV_TEXT_ALIGN_CENTER);
    }else{
        auto face=rect(clock,60,24,192,192,0x100c20,96);outline(face,violet);
        for(int i=0;i<60;i++){
            float ang=i*6*3.14159265f/180;
            int r=83,x=96+int(sinf(ang)*r),y=96-int(cosf(ang)*r);
            rect(face,x-1,y-1,i%5==0?4:2,i%5==0?4:2,i%5==0?violet:dim,2);
        }
        saverHour=rect(face,92,43,8,53,fg,4);lv_obj_set_style_transform_pivot_x(saverHour,4,0);lv_obj_set_style_transform_pivot_y(saverHour,53,0);
        saverMinute=rect(face,94,25,4,71,violet,2);lv_obj_set_style_transform_pivot_x(saverMinute,2,0);lv_obj_set_style_transform_pivot_y(saverMinute,71,0);
        rect(face,91,91,10,10,fg,5);
        saverText=label(clock,290,63,251,"--:--",48,fg,LV_TEXT_ALIGN_CENTER);
        saverDate=label(clock,290,145,251,"",20,dim,LV_TEXT_ALIGN_CENTER);
    }
    saverInfo=label(cover,150,398,500,"Tap anywhere to return",16,dim,LV_TEXT_ALIGN_CENTER);
}
void draw() {
    if(gallery&&current==Appearance) avatarScroll=lv_obj_get_scroll_y(gallery);
    if(weatherList&&current==RoomStyle)weatherScroll=lv_obj_get_scroll_y(weatherList);
    root = reset();
    gallery=volumeSlider=weatherList=roomWeatherArt=nullptr;
    focusProgress=focusDial=focusMinutes=focusStatus=nullptr;dialHeld=false;
    deskClockHour=deskClockMinute=deskClockShadow=deskDateShadow=deskContextLabel=nullptr;
    dirty = false;
    mini = art = ta = toast = toastLabel = chatList = reply = countdown = stateLabel = dateLabel =
        clockLabel = frameLabel = nullptr;
    saverDate=saverInfo=saverText=saverHour=saverMinute=nullptr;for(auto& row:saverDigits)for(auto& p:row)p=nullptr;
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
        case DeskStyle:deskStyle();break;
        case DeskClockStyle:deskClockStyle();break;
        case DeskDecorPage:deskDecor();break;
        case RoomEditorPage:roomEditor();break;
        case UpdatesPage:updatesPage();break;
        case RoomStyle:roomStyle();break;
        case SaverStyle:saverStyle();break;
        case ChimeSettings:chimeSettings();break;
        case VoiceChoices:voiceChoices();break;
#if defined(_WIN32)||defined(ARDUINO)
        case ScreenPreview:screenPreview();break;
#endif
        case SkinEditor:
            skinEditor();
            break;
        default:
            break;
        }
        nav();
    }
    // Keep Music notifications out of the playback controls and source selector.
    int toastWidth=620;
    toast=rect(root,90,current==Editor?165:current==Music?338:290,toastWidth,58,0x392056,12);
    outline(toast, violet);
    toastLabel = label(toast,10,8,toastWidth-20,"",16,fg,LV_TEXT_ALIGN_CENTER,true);
    lv_obj_add_flag(toast, LV_OBJ_FLAG_HIDDEN);
    updateClock(true);
    update();
}
} // namespace
void start() {
    Device::load(cfg);timer.load();
    Scene::setCustomRoom(cfg.customRoom,cfg.rooms[cfg.roomSlot]);
    UI::setTheme(cfg.theme);Scene::setTheme(cfg.theme);Scene::setBackground(cfg.background==5?4:cfg.background);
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
    // Render the first frame without waiting on the optional PC manager. Start it on demand.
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
void rotateFocus(int steps) {
    if(current!=Focus||!steps)return;
    activity();timer.adjustSeconds(std::clamp(steps,-570,570)*10);refresh();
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
    const bool fullStatus = current == System || current == Music || current == Companion || current == DeckPage || current==ScreenPreview || (current==VoiceChoices&&!ai.voicePrefsPending)
#ifdef _WIN32
        || (!cfg.demo && cfg.voice)
#elif defined(ARDUINO)
        || (!cfg.demo && cfg.voice)
#endif
    ;
    // The desk only needs the already-authorized status summary, never
    // artwork or screenshots. Poll slowly when it is the sole consumer.
    bool deskPoll = false;
#if defined(_WIN32) || defined(ARDUINO)
    if ((current == Desk || current == Saver) && (!cfg.demo || ai.hostOnline
#ifdef ARDUINO
        || UsbLink::connected()
#endif
        ) && !fullStatus && now - lastDeskPoll >= 5000u) {
        deskPoll = true; lastDeskPoll = now;
    }
#endif
    ai.tick(fullStatus || deskPoll, current != Desk && current != Saver && fullStatus);
#ifdef ARDUINO
    // A previously selected custom skin is restored from the same paired PC,
    // not downloaded from a public service. Only retry a few times per link.
    if(!ai.hostOnline){skinAutoLinked=false;}
    else if(!skinAutoLinked){skinAutoLinked=true;skinAutoAttempts=0;skinAutoAt=now;}
    if(cfg.character==3&&!Scene::hasSkin()&&ai.hostOnline&&!ai.skinSyncPending&&!ai.busy&&
       skinAutoAttempts<3&&int32_t(now-skinAutoAt)>=0){
        ++skinAutoAttempts;skinAutoAt=now+10000u;ai.requestSkin();
    }
#endif
    if(current==UpdatesPage&&int32_t(now-updatesPoll)>=0&&!ai.updatesPending){
        updatesPoll=now+1500u;ai.updateAction();
    }
    if(current==VoiceChoices&&!ai.voicePrefsPending&&!ai.voicePrefsReady&&voiceRetries>0&&int32_t(now-voiceRetryAt)>=0){
        --voiceRetries;voiceRetryAt=now+1800u;ai.loadVoicePreferences();
    }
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
#if defined(_WIN32)||defined(ARDUINO)
    if(ai.openScreen){
        ai.openScreen=false;ai.openChat=false;
        if(!ai.screenQuestionDraft.empty())screenQuestion=std::move(ai.screenQuestionDraft);
        ai.screenDiscard();wake();go(ScreenPreview);
    }
#endif
    if (ai.openChat) {
        ai.openChat = false;
        wake();
        if (current != Editor)
            go(Chat);
    }
    if (ai.changed) {
        if (current != Editor && !ai.recording && current != Asleep && current != Saver && !(current==Focus&&dialHeld) && !(current==Music&&volumeSlider&&lv_obj_has_state(volumeSlider,LV_STATE_PRESSED)))
            refresh();
        ai.changed = false;
    }
    // Coalesce dial adjustments into one settings write; never flash-write
    // for each ten-second detent. A session itself never auto-starts on boot.
    if(timer.savePending&&!dialHeld&&now-timer.changedAt>=800u){
        timer.savePending=false;save();
    }
    if (timer.running && !timer.left()) {
        timer.running = false;
        timer.remaining = 0;
        presence.celebrate(now);
        wake();
        ai.notify(timer.mode ? "Break finished" : "Focus session complete");
        playFocusChime();
        if (current == Focus || current == Desk)
            refresh();
    }
    if (current != Asleep && current != Saver && current != Editor && cfg.saver && !ai.busy &&
        now - lastTouch >= unsigned(cfg.saver) * 60000)
        sleep(true);
    const bool active = ai.busy || ai.recording ||
        (ai.mood != Mood::Idle && ai.mood != Mood::Disconnected);
    auto presenceFrame = presence.update(now, {
        timer.running,
        mediaPlaying(),
        actualPCLinked(),
        now - lastTouch >= 60000u && !(ai.hostOnline && ai.pcActivity.recentActive(now)),
        active
    });
    Scene::setPresence(current == States ? Presence::Frame{} : presenceFrame);
    if (dirty && !roomDragActive)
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
        Scene::avatar(now, sceneMood());
        lv_obj_invalidate(mini);
        lastFrame = now;
    }
    if(roomWeatherArt&&!roomDragActive&&now-lastFrame>=100u){
        Scene::animate(roomWeatherArt,now,Mood::Idle,true);lastFrame=now;
    }
    if (art && now - lastFrame >= 50) {
        Scene::animate(art, now, sceneMood());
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
#if !defined(_WIN32) && !defined(ARDUINO)
// Headless-only fixture: drive the actual paired web room response through
// Assistant::handle while the real editor is open. Not compiled for devices.
void roomFixtureApply(const std::string& layout){
    ai.roomSession=std::string(32,'a');ai.roomPending=true;
    ai.roomSnapshot=encodeRooms(cfg);ai.roomBase.clear();
    ai.roomDeadline=lv_tick_get()+60000;
    ai.handle({Net::RoomEditorPoll,++ai.roomRequestId,200,
        "{\"pending\":true,\"layout\":"+layout+"}",false});
}
#endif
#ifndef ARDUINO
void desktopShortcut(int action) {
    if(action!=1&&action!=2&&action!=3)return;
    activity();wake();
    // Reentering the same room must not reset Undo, current selection, an
    // in-progress placement or the layout preview. F2 and the sidebar share
    // this path, so neither needs to rebuild the room editor.
    if(action==2&&current==RoomEditorPage)return;
    if(current==Editor){
        // Keep the same in-memory draft lifecycle as an explicit chat Cancel.
        // Do not auto-apply or silently discard other edits (including secrets).
        if(fieldName!="Message"){ai.notify("Apply or cancel this edit first");return;}
        if(ta)draft=lv_textarea_get_text(ta);
        else if(!initial.empty())draft=initial;
    }
    if(action==1)go(Desk);
    else if(action==2)beginRoomEdit();
    else go(UpdatesPage);
}
#endif
#ifdef _WIN32
bool canCloseWindow(int x, int y) {
    return current != Editor && current != Asleep && current != Saver &&
        x >= 316 && x < 364 && y >= 4 && y < 52;
}
bool canDragWindow(int x, int y) {
    // The brand label and empty space have no touch affordance; don't intercept
    // the editor, screensaver, or actual clock/status and settings buttons.
    return current != Editor && current != Asleep && current != Saver &&
        y >= 0 && y < 54 && ((x >= 0 && x < 210) || (x >= 296 && x < 314));
}
#endif
} // namespace App





