#include "assistant.hpp"
#include "widgets.hpp"
#include "chime.hpp"
#include "voice_state_checks.hpp"
#include "desktop_shell.hpp"
#include "vision.hpp"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <thread>
#include <algorithm>
#include <cmath>
#include <set>
static_assert(DesktopShell::hit(910,245)==DesktopShell::Room);
static_assert(DesktopShell::hit(910,442)==DesktopShell::Compact);
static_assert(DesktopShell::hit(960,28)==DesktopShell::Close);
static_assert(DesktopShell::hit(DesktopShell::PanelX+400,DesktopShell::PanelY+240)==DesktopShell::None);
static_assert(DesktopShell::drag(100,28)&&!DesktopShell::drag(960,28));
static_assert(DesktopShell::fitted(true,1024,648).w==1000);
static_assert(DesktopShell::fitted(true,800,600).w==800);
static_assert(DesktopShell::fitted(true,1000,480).h==480);
static_assert(DesktopShell::fitted(false,640,440).w==640);
static_assert(DesktopShell::fitted(true,1024,648,85).w==850);
static_assert(DesktopShell::hit(DesktopShell::logical(773,850,1000),DesktopShell::logical(208,533,628))==DesktopShell::Room);
static_assert(DesktopShell::hit(910,400)==DesktopShell::Display);
static_assert(DesktopShell::hit(959,187,true)==DesktopShell::SizeUp);
static_assert(DesktopShell::hit(910,299,true)==DesktopShell::Fullscreen);
static_assert(DesktopShell::fitted(true,1920,1040,150).w==1500);
static_assert(DesktopShell::fitted(true,2560,1400,200).w==2000);
static_assert(DesktopShell::fitted(true,1920,1040,0).h==1040);
static_assert(DesktopShell::viewport(true,1920,1080).w==1719);
static_assert(DesktopShell::viewport(true,2560,1440).h==1440);
static_assert(DesktopShell::viewport(false,1920,1080).w==1800);
static_assert(!DesktopShell::validSize(77)&&DesktopShell::validSize(0)&&DesktopShell::nextSize(100,1)==125);


using namespace std;
namespace App { void roomFixtureApply(const std::string&); }
namespace {
int x, y, brightness, chimes=0, saveCalls=0;
bool down, failSettingsSave=false;
unsigned tick;
uint16_t pixels[480][800], buf[800 * 32];
string saved;
std::vector<uint8_t> skinFixture(){
    std::vector<uint8_t> p(64*64*4,0);
    auto r=[&](int u,int v,int w,int h,unsigned color,uint8_t a=255){
        for(int j=v;j<v+h;j++)for(int i=u;i<u+w;i++){auto* q=&p[4*(j*64+i)];q[0]=color>>16;q[1]=color>>8;q[2]=color;q[3]=a;}
    };
    r(0,0,32,16,0xcba172);r(8,0,8,8,0x44334e);
    r(8,8,8,2,0x44334e);r(8,10,1,2,0x44334e);r(15,10,1,2,0x44334e);
    r(9,12,2,1,0x24182e);r(13,12,2,1,0x24182e);r(11,14,2,1,0x83534f);
    r(16,8,8,4,0x44334e);r(40,8,3,1,0x885bd5);
    r(16,16,24,16,0x673aa4);r(22,22,4,5,0xe7caff);
    r(40,16,16,16,0x673aa4);r(44,29,4,3,0xcba172);
    r(0,16,16,16,0x314b61);r(0,30,16,2,0x242237);
    r(16,48,16,16,0x314b61);r(16,62,16,2,0x242237);
    r(32,48,16,16,0x673aa4);r(36,61,4,3,0xcba172);
    r(20,36,2,2,0xe7caff,128);
    return p;
}
void check(bool ok, string message) {
    if (!ok) {
        cerr << "FAIL " << message << " at " << App::page() << endl;
        exit(2);
    }
}
void run(unsigned ms) {
    for (unsigned i = 0; i < ms; i += 5) {
        tick += 5;
        App::tick();
        lv_timer_handler();
    }
}
void snap(string name) {
    ofstream out(name + ".ppm", ios::binary);
    out << "P6\n800 480\n255\n";
    for (auto& line : pixels)
        for (auto p : line) {
            out.put((p >> 11) * 255 / 31);
            out.put(((p >> 5) & 63) * 255 / 63);
            out.put((p & 31) * 255 / 31);
        }
}
void click(int a, int b, string expected = "", bool capture = true) {
    x = a;
    y = b;
    down = true;
    App::activity();
    run(90);
    down = false;
    run(280);
    if (expected.size()) {
        check(expected == App::page(), "expected " + expected);
        if (capture)
            snap(expected);
        cout << expected << " " << flush;
    }
}
void swipe(int a,int b,int c,int d) {
    x=a;y=b;down=true;run(90);
    for(int n=1;n<=20;n++){x=a+(c-a)*n/20;y=b+(d-b)*n/20;run(20);}
    down=false;run(500);
}
void type(string s) {
    for (char c : s)
        App::key(c);
    run(40);
}
void init() {
    lv_init();
    lv_tick_set_cb([]() { return tick; });
    auto display = lv_display_create(800, 480);
    lv_display_set_buffers(display, buf, nullptr, sizeof(buf), LV_DISPLAY_RENDER_MODE_PARTIAL);
    lv_display_set_flush_cb(display, [](lv_display_t* d, const lv_area_t* a, uint8_t* bytes) {
        check(a->x1 >= 0 && a->x2 < 800 && a->y1 >= 0 && a->y2 < 480, "flush outside display");
        int n = (a->x2 - a->x1 + 1) * 2;
        for (int j = a->y1; j <= a->y2; j++) {
            memcpy(&pixels[j][a->x1], bytes, n);
            bytes += n;
        }
        lv_display_flush_ready(d);
    });
    auto p = lv_indev_create();
    lv_indev_set_type(p, LV_INDEV_TYPE_POINTER);
    lv_indev_set_read_cb(p, [](lv_indev_t*, lv_indev_data_t* d) {
        d->point = {x, y};
        d->state = down ? LV_INDEV_STATE_PRESSED : LV_INDEV_STATE_RELEASED;
    });
    App::start();
    run(450);
    snap("Welcome");
}
void typographyTest() {
    // Exact issue seen in a live ChatGPT reply: curly punctuation was a missing-glyph box.
    std::string raw = u8"BOER Buddy’s ready… “Hello!”";
    check(UI::displayText(raw) == "BOER Buddy's ready... \"Hello!\"", "smart punctuation");
    check(UI::displayText("Hello\xe2\x80") == "Hello", "incomplete streamed UTF-8");
    check(UI::displayText(u8"Hello🦆").find('?') != std::string::npos,
          "unsupported glyphs are explicit rather than blank boxes");
    auto scratch = lv_obj_create(lv_screen_active());
    auto sample = UI::label(scratch,0,0,400,raw,16,UI::fg,LV_TEXT_ALIGN_LEFT,true);
    check(std::string(lv_label_get_text(sample)) == "BOER Buddy's ready... \"Hello!\"", "actual LVGL label normalization");
    lv_obj_delete(scratch);
}
bool hasLabel(lv_obj_t* o,const string& value){
    if(lv_obj_check_type(o,&lv_label_class)&&value==lv_label_get_text(o))return true;
    for(uint32_t i=0;i<lv_obj_get_child_count(o);i++)
        if(hasLabel(lv_obj_get_child(o,i),value))return true;
    return false;
}
bool hasVisibleSettingsLabel(lv_obj_t* o,const string& value){
    if(lv_obj_has_flag(o,LV_OBJ_FLAG_HIDDEN))return false;
    if(lv_obj_check_type(o,&lv_label_class)&&value==lv_label_get_text(o))return true;
    for(uint32_t i=0;i<lv_obj_get_child_count(o);i++)
        if(hasVisibleSettingsLabel(lv_obj_get_child(o,i),value))return true;
    return false;
}
bool hasLabelPrefix(lv_obj_t* o,const string& value){
    if(lv_obj_check_type(o,&lv_label_class)&&string(lv_label_get_text(o)).rfind(value,0)==0)return true;
    for(uint32_t i=0;i<lv_obj_get_child_count(o);i++)
        if(hasLabelPrefix(lv_obj_get_child(o,i),value))return true;
    return false;
}
lv_obj_t* findTextarea(lv_obj_t* o){
    if(lv_obj_check_type(o,&lv_textarea_class))return o;
    for(uint32_t i=0;i<lv_obj_get_child_count(o);++i)
        if(auto found=findTextarea(lv_obj_get_child(o,i)))return found;
    return nullptr;
}
string editorText(){
    auto area=findTextarea(lv_screen_active());
    check(area!=nullptr,"editor textarea exists");
    return lv_textarea_get_text(area);
}
void desktopDraftRegression(){
    App::key(13);run(300);check(string(App::page())=="Editor","desktop chat draft begins in editor");
    const string message="Unsaved message stays here";
    type(message);check(editorText()==message,"message typed into actual editor");
    App::desktopShortcut(2);run(300);check(string(App::page())=="Room creator","F2 navigates to room");
    App::desktopShortcut(1);run(300);check(string(App::page())=="Desk","Desk shortcut returns");
    App::key(13);run(300);check(editorText()==message,"F2 preserves unsent in-memory chat draft");
    type(" plus Desk");App::desktopShortcut(1);run(300);App::key(13);run(300);
    check(editorText()==message+" plus Desk","Desk shortcut also preserves unsent draft");
    App::key(27);run(300);
    click(754,28,"Settings",false);click(220,260,"Companion",false);click(400,319,"Editor",false);
    const auto before=editorText();type(" draft");const auto changed=editorText();
    const auto persisted=saved;const int writes=saveCalls;
    App::desktopShortcut(2);run(300);
    check(string(App::page())=="Editor"&&editorText()==changed,"room shortcut does not abandon an unapplied settings edit");
    App::desktopShortcut(1);run(300);
    check(string(App::page())=="Editor"&&editorText()==changed,"Desk shortcut does not abandon unapplied settings edit");
    check(saved==persisted&&saveCalls==writes,"guard never applies pending settings implicitly");
    App::key(27);run(300);check(string(App::page())=="Companion","explicit Cancel still exits settings edit");
}
void desktopRoomRegression(){
    App::desktopShortcut(2);run(300);check(string(App::page())=="Room creator","F2 enters room creator");
    click(684,219);Settings room;check(decode(room,saved)&&room.rooms[0].count==1,"added actual bed");
    const int writes=saveCalls;
    App::desktopShortcut(2);run(300);
    check(string(App::page())=="Room creator"&&saveCalls==writes,"repeated F2/sidebar is non-mutating");
    click(616,369);check(decode(room,saved)&&room.rooms[0].count==0,"repeated room shortcut preserves Undo");
    click(684,219);App::desktopShortcut(2);run(300);
    click(200,369);check(decode(room,saved)&&room.rooms[0].items[0].color==1,"repeated room shortcut preserves selection");
    click(725,369);check(hasLabel(lv_screen_active(),"Room layouts"),"preset preview opens");
    App::desktopShortcut(2);run(300);
    check(hasLabel(lv_screen_active(),"Room layouts"),"repeated room shortcut preserves active preset preview");
    click(110,369);check(!hasLabel(lv_screen_active(),"Room layouts"),"explicit Cancel closes preset preview");
}
void navTest() {
    click(150, 374, "Editor");
    click(117, 225);
    App::key(8);
    type("Hello BOER");
    snap("typing");
    click(694, 39, "Chat");
    run(3500);
    snap("reply");
    click(516, 87, "History");
    click(114, 148, "Chat", false);
    click(682, 92, "Chat", false);
    click(503, 89, "History");
    click(96, 207, "Chat", false);
    click(754,28,"Settings");click(190,259,"Companion");click(670,90,"Voices");
    check(hasLabel(lv_screen_active(),"Current voice: Alba"),"fresh simulation voice shown");
    click(300,180);click(166,369);check(hasLabel(lv_screen_active(),"Voice preview is available in the Windows app"),"demo preview never plays audio");
    click(520,369);check(hasLabel(lv_screen_active(),"Current voice: Anna"),"voice choice reflected on panel");
    snap("Voices");
    click(40,90,"Companion");click(40,90,"Settings");
    click(403,445,"Focus");
    click(690,275); // +5 minutes
    check(hasLabel(lv_screen_active(),"30:00"),"timer +5 minutes exact");
    App::rotateFocus(3);run(50);
    check(hasLabel(lv_screen_active(),"30:30"),"encoder ten-second increments");
    App::rotateFocus(-3);run(50);
    check(hasLabel(lv_screen_active(),"30:00"),"encoder decrements");
    int beforeWrites=saveCalls;
    x=180;y=359;down=true;run(80);x=202;run(80);down=false;run(100);
    check(hasLabel(lv_screen_active(),"30:20"),"drag anywhere on the dial adds twenty seconds");
    check(saveCalls==beforeWrites,"no settings writes on each dial detent");
    run(850);Settings focusSaved;
    check(saveCalls==beforeWrites+1&&decode(focusSaved,saved)&&focusSaved.focusSeconds[0]==1820&&focusSaved.focusSeconds[1]==300,"one coalesced save of independent focus and break presets");
    App::rotateFocus(-570);run(60);App::rotateFocus(245);run(60);
    check(hasLabel(lv_screen_active(),"41:00"),"scrub adjustment clamps and restores");
    snap("Focus-Precision");
    click(284,275);run(2100);snap("timer");
    click(710,90);check(hasLabel(lv_screen_active(),"Pause the timer before switching"),"running timer protected from accidental mode switch");
    click(72,445,"Desk");check(hasLabelPrefix(lv_screen_active(),"Focus 40:"),"desk displays active focus countdown");
    snap("Desk-Focus-Context");
    click(665,85,"Focus");
    click(554,275);
    App::rotateFocus(-570);run(50);
    click(284,275);click(72,445,"Desk");
    tick+=12000;run(80);check(chimes==1,"completion plays single audible chime off focus page");
    run(1200);check(chimes==1,"completion is not repeated");
    check(hasLabel(lv_screen_active(),"Focus done"),"desk preserves completion until reset");
    click(665,85,"Focus");click(554,275);click(72,445,"Desk");
    check(!hasLabel(lv_screen_active(),"Focus done"),"reset clears the completed desk context");
    click(560,447,"Music");
    click(523, 276);
    click(605, 276);
    snap("playing");
    click(72,445,"Desk");
    check(hasLabel(lv_screen_active(),"Afterglow")||hasLabel(lv_screen_active(),"Lunar Drive")||hasLabel(lv_screen_active(),"Violet Hours"),"desk displays current media only while playing");
    snap("Desk-Music-Context");
    click(665,85,"Music");
    check(!hasLabel(lv_screen_active(),"Deck"),"Deck removed from native visible navigation");
    click(722,446,"System");
    click(156, 369, "Diagnostics");
    click(332, 359, "States");
    set<unsigned> hashes;
    int i = 0;
    for (int a : {55, 153, 313, 448, 600, 747}) {
        click(a, 370);
        run(100);
        snap("state" + to_string(i++));
        unsigned hash = 1;
        for (int b = 88; b < 320; b++)
            for (int c = 280; c < 530; c++)
                hash = hash * 31 + pixels[b][c];
        hashes.insert(hash);
    }
    check(hashes.size() == 6, "distinct states");
    click(90, 251, "Diagnostics");
    click(754, 28, "Settings");
    click(600, 166, "Characters");
    click(300, 207);
    click(590, 375, "Desk");
    snap("YellowDuck");
    click(754, 28, "Settings");
    click(600, 166, "Characters");
    click(500, 230);
    click(205, 376, "States");
    click(448, 370);
    click(90, 251, "Characters");
    click(590, 375, "Desk");
    snap("MoonCat");
    click(754,28,"Settings");click(600,166,"Characters");swipe(300,310,300,135);snap("Companion-Gallery");
    click(110,220);click(590,375,"Desk");snap("CopperFox");
    click(754,28,"Settings");click(600,166,"Characters");swipe(300,310,300,135);click(300,220);click(590,375,"Desk");snap("MintFrog");
    click(754,28,"Settings");click(600,166,"Characters");swipe(300,310,300,135);click(500,220);click(590,375,"Desk");snap("HoneyBear");
    Settings newBuddy;check(decode(newBuddy,saved)&&newBuddy.character==6,"new Honey Bear selectable and persisted");
    click(754,28,"Settings");click(600,166,"Characters");swipe(300,310,300,135);click(690,220);click(590,375,"Desk");snap("NightOwl");check(decode(newBuddy,saved)&&newBuddy.character==7,"new owl selectable and persisted");
    click(754,28,"Settings");click(600,166,"Characters");swipe(300,310,300,135);swipe(300,310,300,135);snap("New-Companion-Gallery");
    click(110,220);click(590,375,"Desk");snap("PearlBunny");check(decode(newBuddy,saved)&&newBuddy.character==8,"new bunny selected from third scroll row");
    click(754,28,"Settings");click(600,166,"Characters");click(500,230);click(590,375,"Desk");
    click(754,28,"Settings");
    click(600,166,"Characters");
    click(695,220,"Skin preview");
    click(600,158);
    click(678,254);
    click(600,312,"Editor");
    for(int n=0;n<11;++n)App::key(8);
    type("Violet Builder");
    click(695,40,"Skin preview");
    snap("CustomSkinPreview");
    click(600,372,"Characters");
    click(590,375,"Desk");
    snap("CustomSkin");
    Settings savedSkin;
    check(decode(savedSkin,saved)&&savedSkin.character==3&&savedSkin.skinSlim&&savedSkin.skinName=="Violet Builder","custom avatar persisted");
    click(754,28,"Settings");
    click(600,166,"Characters");
    click(695,220,"Skin preview");
    click(480,254);
    click(46,90,"Characters");
    Settings afterCancel;
    check(decode(afterCancel,saved)&&afterCancel.skinSlim&&afterCancel.skinName=="Violet Builder","cancel preserves saved avatar");
    click(500,230);
    click(590,375,"Desk");
    click(754, 28, "Settings");
    click(220, 166, "AI connections");
    click(413, 207, "AI backends");
    click(200, 220, "Editor");
    click(695, 40, "AI backends");
    click(47, 90, "AI connections");
    click(413, 319, "Models");
    click(616, 89, "Editor", false);
    type("boer-local");
    click(695, 40, "AI connections");
    click(752, 28, "Settings");
    click(220, 260, "Companion");
    click(400, 319, "Editor");
    for (int n = 0; n < 4; n++) App::key(8);
    type("hey duck");
    click(695, 40, "Companion");
    click(622, 27, "Wi-Fi");
    click(222, 148, "Editor", false);
    type("Study");
    click(703, 38, "Wi-Fi");
    click(546, 277);
    click(750, 29, "Settings");
    click(220, 350, "Display");
    click(358, 151);
    check(brightness == 80, "brightness");
    Settings restored;
    check(decode(restored, saved) && restored.brightness == 80 && restored.ssid == "Study" &&
              restored.model == "boer-local" && restored.character == 2 &&
              restored.wakeWord == "hey duck" && restored.provider == "Ollama",
          "persistence");
    click(154, 366, "Saver");
    unsigned clockPixels = 0;
    for (auto& row : pixels) for (auto pixel : row) if (pixel) ++clockPixels;
    check(clockPixels > 100, "screensaver clock visible immediately");
    check(brightness == 48, "screensaver brightness");
    click(418, 210, "Display");
    click(660,365,"Sleep");
    check(brightness == 0, "screen off");
    click(396, 244, "Display");
    check(brightness == 80, "wake");
    click(620,90,"Desk & clock");snap("Settings-Categories");
    click(590,389,"Desk details");snap("Desk-Details");
    for(int i=0;i<DeskDecor::Count;i++)click(735,145+i*57);
    Settings decor;check(decode(decor,saved)&&decor.deskDecor==DeskDecor::Options{{1,1,1,1,1}},"independent desk choices persist");
    snap("Desk-Details-Custom");click(545,91,"Desk");snap("Customized-Desk");
    click(754,28,"Settings");click(220,350,"Display");click(620,90,"Desk & clock");click(590,389,"Desk details");
    click(330,145);check(decode(decor,saved)&&decor.deskDecor[0]==0&&decor.deskDecor[2]==1,"single choice cycles without changing others");
    click(702,91);check(decode(decor,saved)&&decor.deskDecor==DeskDecor::Options{},"reset restores defaults");
    click(44,90,"Desk & clock");
    click(200,389,"Room creator");
    click(684,219); // bed
    click(751,170);click(684,219); // desktop PC
    Settings room;
    check(decode(room,saved)&&room.rooms[0].count==2&&room.rooms[0].items[1].type==1,"add different furniture");
    click(200,369);click(300,369); // color and size
    check(decode(room,saved)&&room.rooms[0].items[1].color==1&&room.rooms[0].items[1].size==2,"object color and size");
    click(80,369);click(472,269); // move to new anchored location
    check(decode(room,saved)&&room.rooms[0].items[1].x>300,"touch placement");
    // Direct drag a PC using a non-center grab, move continuously, then
    // require one persistent write on release and exact one-step Undo.
    RoomEditor::Layout spawnFixture;spawnFixture.items[0]=RoomEditor::spawn(spawnFixture,0);spawnFixture.count=1;
    spawnFixture.items[1]=RoomEditor::spawn(spawnFixture,1);spawnFixture.count=2;
    check(RoomEditor::overlap(RoomEditor::footprint(spawnFixture.items[0]),RoomEditor::footprint(spawnFixture.items[1]))==0,"new PC avoids stacking on bed");
    RoomEditor::Layout selectionFixture;selectionFixture.count=2;
    selectionFixture.items[0]={0,110,130,0,1};selectionFixture.items[1]={6,155,130,1,1};
    check(RoomEditor::hit(selectionFixture,130,120)==0,"thin speaker no longer intercepts nearby bed clicks");
    check(RoomEditor::hit(selectionFixture,155,120)==1,"visible speaker selects normally");
    // Old placement used height(40)/2, placing a medium rug 14 room
    // pixels below its visual centre. Every type now centres on its footprint.
    for(int type=0;type<RoomEditor::types;type++)for(int size=0;size<3;size++){
        auto item=RoomEditor::moveAtCenter({type,100,110,0,size},100,80);
        auto b=RoomEditor::footprint(item);
        check(item.x==100&&std::abs((b.top+b.bottom)/2-80)<=1,"tap places visible sprite centre");
        check(RoomEditor::moveAtCenter(item,-10,-10)==RoomEditor::sanitize(RoomEditor::Item{type,-10,-10,0,size}),"tap top left clamps to schema");
        check(RoomEditor::moveAtCenter(item,410,145)==RoomEditor::sanitize(RoomEditor::Item{type,410,145,0,size}),"tap bottom right clamps to schema");
    }
    check(RoomEditor::moveAtCenter({9,100,110,0,1},100,80).y==86,"medium rug anchors six pixels below tap");
    auto dragOriginal=room.rooms[0].items[1];int dragWrites=saveCalls;
    int gx=24+(dragOriginal.x-9)*7/5, gy=122+(dragOriginal.y-12)*7/5;
    x=gx;y=gy;down=true;run(80);
    x=gx-28;y=gy-21;run(100);
    x=gx-56;y=gy-42;run(100);
    check(saveCalls==dragWrites,"direct room drag does not flash-write intermediate positions");
    down=false;run(100);
    check(saveCalls==dragWrites+1&&decode(room,saved),"direct room drag persists once on release");
    auto moved=room.rooms[0].items[1];
    check(std::abs(moved.x-(dragOriginal.x-40))<=1&&std::abs(moved.y-(dragOriginal.y-30))<=1,"direct drag preserves non-center grab offset");
    int beforeNoop=saveCalls;
    click(378,369);check(saveCalls==beforeNoop,"raise already-top furniture is a no-op");
    click(616,369);check(decode(room,saved)&&room.rooms[0].items[1]==dragOriginal,"undo restores exact pre-drag item even after no-op layer action");
    auto unchanged=room.rooms[0].items[1];beforeNoop=saveCalls;
    gx=24+(unchanged.x-4)*7/5;gy=122+(unchanged.y-12)*7/5;
    x=gx;y=gy;down=true;run(80);x=gx-28;run(100);x=gx;run(100);down=false;run(100);
    check(saveCalls==beforeNoop&&decode(room,saved)&&room.rooms[0].items[1]==unchanged,"drag returned to exact start is not written");
    snap("Room-Creator");
    click(680,261);click(680,301); // wall floor
    check(decode(room,saved)&&room.rooms[0].wall==1&&room.rooms[0].floor==1,"wall and floor choices");
    click(456,91);click(684,219);
    check(decode(room,saved)&&room.roomSlot==1&&room.rooms[0].count==2&&room.rooms[1].count==1,"independent room layouts");
    click(510,369);check(decode(room,saved)&&room.rooms[1].count==0,"delete furniture");
    click(616,369);check(decode(room,saved)&&room.rooms[1].count==1,"undo delete");
    auto roomBefore=room.rooms;
    click(725,369);snap("Room-Layouts");click(680,170); // preview City right
    check(decode(room,saved)&&room.rooms==roomBefore,"preset preview does not modify saved rooms");
    click(110,369);check(decode(room,saved)&&room.rooms==roomBefore,"cancel leaves all rooms intact");
    click(725,369);click(680,170);click(580,369);
    check(decode(room,saved)&&room.rooms[1]==RoomEditor::preset(1)&&room.rooms[0]==roomBefore[0]&&room.rooms[2]==roomBefore[2],"preset replaces only selected room");
    click(680,333);check(decode(room,saved)&&room.rooms[1].weather==1&&room.rooms[0].weather==0,"native window rain setting persists only selected slot");
    click(680,333);check(decode(room,saved)&&room.rooms[1].weather==2,"native snow setting persists");
    snap("Room-Weather-Snow");
    click(616,369);check(decode(room,saved)&&room.rooms[1].weather==1,"weather undo restores rain");
    // Restore the preset's original state via the real web response then
    // reselect it so the normal one-edit preset undo can still be tested.
    Settings clearWeather=room;clearWeather.rooms=roomBefore;
    App::roomFixtureApply(encodeRooms(clearWeather));run(120);
    click(725,369);click(680,170);click(580,369);

    click(616,369);check(decode(room,saved)&&room.rooms==roomBefore,"preset undo restores previous layout");
    click(725,369);click(680,170);click(580,369); // City right has a large rug at index two
    click(425,369);click(425,369);click(425,369); // select rug
    click(265,369);click(265,369); // size 2 -> 0 -> 1
    click(70,369);click(164,234); // logical (100,80) in room preview
    check(decode(room,saved)&&room.rooms[1].items[2].type==9&&room.rooms[1].items[2].size==1&&room.rooms[1].items[2].x==100&&room.rooms[1].items[2].y==86,"actual tap centres medium rug");
    snap("Room-Rug-Centered");
    click(70,369);click(25,123);
    check(decode(room,saved)&&room.rooms[1].items[2].x==32&&room.rooms[1].items[2].y==40,"actual tap clamps rug at top-left edge");

    click(725,369);click(300,369);check(decode(room,saved)&&room.rooms[1].count==0,"reset room");
    // Real editor + real web response + real Undo click. A different slot
    // must not block valid Undo, while a changed active room must block it.
    Settings roomRestore=room;
    click(680,261);check(decode(room,saved),"local wall edit before web");
    auto webOtherRoom=room;webOtherRoom.rooms[0].wall=2;
    App::roomFixtureApply(encodeRooms(webOtherRoom));run(120);
    click(616,369);check(decode(room,saved)&&room.rooms[1]==roomRestore.rooms[1]&&room.rooms[0].wall==2,"actual Undo restores selected room without touching newer other-slot web edit");
    click(680,301);check(decode(room,saved),"local floor edit before web");
    auto webSameRoom=room;webSameRoom.rooms[1].floor=4;
    App::roomFixtureApply(encodeRooms(webSameRoom));run(120);
    int staleUndoWrites=saveCalls;click(616,369);
    check(saveCalls==staleUndoWrites&&decode(room,saved)&&room.rooms==webSameRoom.rooms,"actual stale Undo cannot overwrite newer same-slot web layout");
    App::roomFixtureApply(encodeRooms(roomRestore));run(120);

    click(456,91);click(456,91);click(591,91);
    check(decode(room,saved)&&room.roomSlot==0&&room.customRoom,"activate custom room");
    click(591,91);
    check(decode(room,saved)&&!room.customRoom,"preview before failed Apply & exit");
    const auto beforeFailedApply=saved;
    failSettingsSave=true;
    click(722,91,"Room creator",false);
    check(saved==beforeFailedApply,"failed save preserves persisted settings");
    check(hasVisibleSettingsLabel(lv_screen_active(),"Settings could not be saved"),"failed Apply & exit leaves notice visible");
    check(hasVisibleSettingsLabel(lv_screen_active(),"Preview only"),"failed Apply preserves preview state");
    failSettingsSave=false;
    click(722,91,"Desk");
    Settings appliedRoom;
    check(decode(appliedRoom,saved)&&appliedRoom.customRoom&&appliedRoom.rooms==room.rooms,"retry applies original room without losing layouts");
    snap("Custom-Room");
    click(754,28,"Settings");click(220,350,"Display");click(620,90,"Desk & clock");click(200,389,"Room creator");click(591,91);
    check(decode(room,saved)&&!room.customRoom&&room.rooms[0].count==2,"original presets restored without deleting layouts");
    click(44,90,"Desk & clock");
    click(200,180,"Room style");click(350,235);
    Settings style;check(decode(style,saved)&&style.background==1,"day backdrop persisted");
    click(240,150);check(decode(style,saved)&&style.roomStyle==1,"room style persisted");
    click(44,90,"Desk & clock");click(200,310,"Screensaver style");
    click(590,150);check(decode(style,saved)&&style.clockStyle==1,"minimal clock persisted");
    click(400,365,"Saver");snap("Minimal-Saver");click(400,240,"Screensaver style");
    click(200,209);click(400,365,"Saver");snap("Analog-Saver");click(400,240,"Screensaver style");
    click(590,209);click(400,365,"Saver");snap("Modern-Saver");click(400,240,"Screensaver style");
    click(200,150);click(400,365,"Saver");snap("Retro-Saver");click(400,240,"Screensaver style");
    click(44,90,"Desk & clock");click(200,180,"Room style");click(100,150);click(650,288);check(decode(style,saved)&&style.background==6,"snow background persisted");
    click(44,90,"Desk & clock");click(590,180,"Desk clock");click(600,175);
    check(decode(style,saved)&&style.deskClockStyle==1,"desk clock style saved separately");
    click(44,90,"Desk & clock");click(44,90,"Display");click(750,28,"Settings");click(70,445,"Desk");snap("Snow-Desk");
    click(754,28,"Settings");click(220,350,"Display");click(620,90,"Desk & clock");
    click(200,180,"Room style");click(100,235);click(44,90,"Desk & clock");
    click(590,180,"Desk clock");click(190,250);click(44,90,"Desk & clock");
    check(decode(style,saved)&&style.deskClockStyle==2,"analog desk clock saved");
    click(590,180,"Desk clock");click(200,350);check(decode(style,saved)&&style.deskClockStyle==4,"new modern desk clock saved");
    click(44,90,"Desk & clock");click(44,90,"Display");click(70,445,"Desk");snap("Modern-Desk");
    click(750,28,"Settings");click(620,91,"Theme");
    for(int slot=0;slot<UI::themeCount;slot++){
        const int id=UI::themeDisplayOrder[slot];
        click(24+(slot%4)*191+89,126+(slot/4)*91+40);
        Settings th;check(decode(th,saved)&&th.theme==id&&UI::themeIndex()==id,"rainbow swatch selects and persists stable theme ID");
        snap("Theme-"+to_string(id));
    }
    click(24+191+89,166); // copper is the second rainbow slot, stable ID 11
    click(46,90,"Settings");click(72,450,"Desk");
    snap("Copper-Desk");
    click(682,31,"Saver");snap("Copper-Saver");
    click(396,244,"Desk");
    click(750,28,"Settings");click(620,91,"Theme");click(100,350);click(46,90,"Settings"); // Electric Violet in the third row
    click(73,451,"Desk");
    x = 664;
    y = 372;
    down = true;
    run(600);
    snap("listening");
    down = false;
    run(3200);
    check(string(App::page()) == "Chat", "ptt");
    snap("voice");
    click(72, 445, "Desk");
    auto start = chrono::steady_clock::now();
    run(10000);
    cout << "\n200 animation ticks + LVGL in "
         << chrono::duration_cast<chrono::milliseconds>(chrono::steady_clock::now() - start).count()
         << " ms" << endl;
}
// Each matrix case validates one distinct combination against actual LVGL
// geometry or the real Focus UI state. Never count setup steps or repeated runs.
void uiRegressionMatrix() {
    size_t cases=0;
    std::ofstream csv("ui-regression-cases.csv");
    csv<<"family,case,result\n";
    auto passed=[&](const string& family,const string& id){
        csv<<family<<","<<id<<",PASS\n";
        ++cases;
    };
    // 2 modes x 9 meaningful starting values x 20 detents, including both
    // boundaries, zero, multi-minute and saturating adjustments.
    click(403,445,"Focus",false);
    const int initialValues[]={10,20,60,300,600,1500,3000,5500,5700};
    const int detents[]={-570,-300,-100,-60,-30,-10,-5,-2,-1,0,1,2,5,10,30,60,100,300,569,570};
    for(int mode=0;mode<2;mode++){
        click(mode?710:570,90,"Focus",false);
        for(int initialValue:initialValues)for(int delta:detents){
            App::rotateFocus(-570);run(20);
            App::rotateFocus((initialValue-10)/10);run(20);
            auto clock=[](int s){char b[16];snprintf(b,sizeof(b),"%02d:%02d",s/60,s%60);return string(b);};
            string id=to_string(mode)+"-"+to_string(initialValue)+"-"+to_string(delta);
            check(hasLabel(lv_screen_active(),clock(initialValue)),"focus matrix initial "+id);
            App::rotateFocus(delta);run(850);
            int expected=std::clamp(initialValue+delta*10,10,5700);
            check(hasLabel(lv_screen_active(),clock(expected)),"focus matrix rendered countdown "+id);
            Settings persisted;
            check(decode(persisted,saved)&&persisted.focusSeconds[mode]==expected,"focus matrix persistence "+id);
            passed("focus-detent",id);
        }
    }
    // 12 themes x 10 actual control dimensions x 8 content forms x glyph/no glyph.
    // Tests real object bounds, centered combined group, nonoverlap, and hit size.
    const int widths[]={72,88,117,126,149,180,208,260,370,752};
    const char* copy[]={"","OK","Back","Hold to talk","Previous track","Use selected voice","Settings: Electric Violet","A very long label that must elide when space is insufficient"};
    for(int theme=0;theme<UI::themeCount;theme++)for(int wi=0;wi<10;wi++)for(int ci=0;ci<8;ci++)for(int icon=0;icon<2;icon++){
        UI::setTheme(theme);auto root=UI::reset();
        int w=widths[wi],h=44+2*(wi%5);
        auto button=UI::button(root,12,20,w,h,copy[ci],[]{},UI::panel,icon?Icon::right:nullptr,UI::fg,wi%2?16:14);
        lv_obj_update_layout(root);
        lv_area_t parent{};lv_obj_get_coords(button,&parent);
        string id=to_string(theme)+"-"+to_string(w)+"-"+to_string(ci)+"-"+to_string(icon);
        check(lv_obj_get_width(button)==w&&lv_obj_get_height(button)==h&&lv_obj_has_flag(button,LV_OBJ_FLAG_CLICKABLE),"button clickable geometry "+id);
        int left=parent.x2+1,right=parent.x1-1,prev=parent.x1-1;
        auto children=lv_obj_get_child_count(button);
        check(children==unsigned((icon?1:0)+(ci?1:0)),"button group child count "+id);
        for(unsigned j=0;j<children;j++){
            lv_area_t a{};lv_obj_get_coords(lv_obj_get_child(button,j),&a);
            check(a.x1>=parent.x1&&a.x2<=parent.x2&&a.y1>=parent.y1&&a.y2<=parent.y2,"button child inside "+id);
            check(a.x1>prev,"button glyph/copy nonoverlap "+id);
            check(abs((a.y1+a.y2)-(parent.y1+parent.y2))<=2,"button child vertical centering "+id);
            prev=a.x2;left=std::min(left,int(a.x1));right=std::max(right,int(a.x2));
        }
        if(children)check(abs((left+right)-(parent.x1+parent.x2))<=2,"button group true centering "+id);
        passed("button-geometry",id);
    }
    check(cases==2280,"UI matrix exact distinct case count");
    csv.close();cout<<"UI regression matrix: "<<cases<<" distinct PASS (360 focus detent + 1920 button geometry)"<<endl;
}
void connectionSafetyTest() {
    Assistant a;
    a.cfg.demo = false;
    a.cfg.provider = "ChatGPT";
    a.cfg.model = "stale";
    a.handle({Net::Models, a.generation, 200,
              R"({"data":[{"id":"one","display_name":"Friendly model"}],"boer_connection_id":"account-a"})", false});
    check(a.connected && a.cfg.model == "one" && a.modelLabel("one") == "Friendly model", "eligible model and label");
    a.chat().push_back({true, "private previous conversation"});
    a.handle({Net::Models, a.generation, 200,
              R"({"data":[{"id":"two"}],"boer_connection_id":"account-b"})", false});
    check(a.connected && a.accountChanged && a.chat().empty() && a.cfg.model == "two", "account change clears chat");
    a.chat().push_back({true, "private second conversation"});
    a.handle({Net::Models, a.generation, 401, "", false});
    check(!a.connected && a.accountTag.empty() && a.chat().empty(), "revoked auth clears chat");
    a.handle({Net::Models, a.generation, 200, R"({"data":[{"id":"old-helper"}]})", false});
    check(!a.connected, "older helper without session marker fails closed");
    a.handle({Net::Models, a.generation, 404, "", false});
    check(!a.connected, "ChatGPT missing model endpoint is not manual mode");
    a.cfg.provider = "Custom";
    a.handle({Net::Models, a.generation, 404, "", false});
    check(a.connected, "ordinary local backend manual model supported");
    cout << "Account isolation and catalog checks passed" << endl;
}
void artworkSafetyTest() {
    Assistant a;
    const std::string first(64, 'a'), second(64, 'b');
    auto status = [&](std::string id) {
        a.handle({Net::Status, a.generation, 200,
                  "{\"track\":\"Fixture\",\"artwork_id\":\"" + id + "\"}", false});
    };
    status(first);
    check(a.artworkId==first && a.artwork.empty(), "artwork ID accepted");
    a.artworkRequested=first;
    a.artworkPending=true;
    a.handle({Net::Artwork,a.generation,200,std::string(Net::artworkBytes,'x'),false});
    check(a.artwork.size()==Net::artworkBytes && !a.artworkPending, "exact RGB565 artwork accepted");
    status(second);
    check(a.artworkId==second && a.artwork.empty(), "old artwork cleared on song change");
    a.handle({Net::Artwork,a.generation,200,std::string(Net::artworkBytes,'y'),false});
    check(a.artwork.empty(), "stale artwork ignored");
    a.artworkRequested=second;
    a.handle({Net::Artwork,a.generation,200,"short",false});
    check(a.artwork.empty(), "malformed artwork ignored");
    status("https://example.org/image.jpg");
    check(a.artworkId.empty(), "untrusted artwork URL rejected");
}
void serverTest(string base) {
    Assistant a;
    a.cfg.demo = false;
    a.cfg.server = base;
    a.cfg.host = base.substr(0,base.size()-3);
    a.resetLink();
    auto until = [&](auto condition) {
        for (int i = 0; i < 1100; i++) {
            a.tick(false);
            if (condition())
                return true;
            tick += 10;
            this_thread::sleep_for(chrono::milliseconds(5));
        }
        return false;
    };
    check(until([&] { return !a.probing; }) && !a.connected, "initial failure");
    check(until([&] { return a.connected; }) && a.cfg.model == "fixture", "automatic recovery");
    a.ask("hello");
    check(until([&] { return a.streaming && a.chat().back().text == "Good "; }), "early partial");
    check(until([&] { return !a.busy; }) && a.chat().back().text == "Good day", "stream");
    a.ask("What am I listening to now?");
    check(until([&] { return !a.busy; }) && a.chat().back().text == "Currently playing: Fixture track.", "fresh local PC answer via real HTTP");
    a.ask("again");
    check(until([&] { return !a.busy; }) && a.chat().back().text == "History OK",
          "context and JSON fallback");
    a.ask("truncate");
    check(until([&] { return !a.busy; }) && a.mood == Mood::Error, "truncated stream");
    cout << "Network tests passed" << endl;
}
} // namespace
namespace Device {
std::vector<uint8_t> persistedSkin;
int chooseSkin(){
    auto p=skinFixture();
    return Scene::setSkin(p.data(),64,64)?1:-1;
}
bool loadSkin(){if(persistedSkin.empty()){Scene::clearSkin();return false;}return Scene::setSkin(persistedSkin.data(),64,int(persistedSkin.size()/256));}
bool saveSkin(){if(!Scene::hasSkin())return false;persistedSkin.assign(Scene::skinData(),Scene::skinData()+256*Scene::skinHeight());return true;}
void load(Settings& s) {
    decode(s, saved);
}
bool save(const Settings& s) {
    ++saveCalls;
    if(failSettingsSave)return false;
    saved = encode(s);
    return true;
}
bool chime(int n){if(n>0)++chimes;return true;}
void light(int n) {
    brightness = n;
}
bool linked() {
    return true;
}
void join(const string&, const string&) {}
string info() {
    return "Headless test / Mouse simulation";
}
} // namespace Device
int main(int argc, char** argv) {
    if(argc==2&&(string(argv[1])=="--desktop-draft"||string(argv[1])=="--desktop-room")){
        saved=encode(Settings{});init();
        if(string(argv[1])=="--desktop-draft")desktopDraftRegression();else desktopRoomRegression();
        Net::shutdown();lv_deinit();cout<<"PASS desktop shortcut regression"<<endl;return 0;
    }
    check(!Net::validBase("http://user:key@127.0.0.1") && !Net::validBase("http://pc?token=key"),
          "reject embedded credentials");
    Settings oldZone,newZone;
    check(decode(oldZone,R"({"offset":-420})")&&!oldZone.followPcClock,"old manual offset preserved");
    check(decode(newZone,R"({"offset":0})")&&newZone.followPcClock,"legacy default now follows PC clock");
    oldZone.followPcClock=true;
    check(decode(newZone,encode(oldZone))&&newZone.followPcClock,"explicit clock preference persists");
    check(ClockLink::valid(1798000000,-420)&&!ClockLink::valid(0,0)&&!ClockLink::valid(1798000000,9999),"clock validates epoch and offset");
    check(ClockLink::needsAdjustment(0,1798000000)&&!ClockLink::needsAdjustment(1798000001,1798000000),"clock adjusts only meaningful drift");
    ClockLink::Zone linkedZone;
    check(linkedZone.accept(1798000000,-420)&&linkedZone.effective(true,0)==-420&&linkedZone.effective(false,120)==120,"automatic vs manual timezone");
    check(!linkedZone.accept(0,840)&&linkedZone.effective(true,0)==-420,"invalid sample does not replace timezone");
    Assistant clock;
    clock.handle({Net::Status,0,200,R"({"clock_epoch":1798000000,"clock_offset_minutes":-420})",false});
    check(clock.pcClock.known&&clock.pcClock.minutes==-420,"PC clock decoded in real status handler");
    clock.handle({Net::Status,0,200,R"({"clock_epoch":1,"clock_offset_minutes":840})",false});
    check(clock.pcClock.minutes==-420,"malformed time status rejected");
    Settings defaults,focusRoundTrip;
    check(decode(defaults,"{}")&&defaults.focusSeconds[0]==1500&&defaults.focusSeconds[1]==300,"legacy settings keep default timers");
    defaults.focusSeconds={{1200,420}};
    check(decode(focusRoundTrip,encode(defaults))&&focusRoundTrip.focusSeconds==defaults.focusSeconds,"independent focus preset persistence");
    check(decode(focusRoundTrip,"{\"focusSeconds\":[0,90000]}")&&focusRoundTrip.focusSeconds[0]==10&&focusRoundTrip.focusSeconds[1]==5700,"unsafe timer presets clamped");
    Settings roomMigration;check(decode(roomMigration,"{\"roomSchema\":1,\"customRoom\":true,\"roomSlot\":99,\"rooms\":[[99,-99,[999,-40,900,999,99]],[],[]]}")&&roomMigration.customRoom&&roomMigration.roomSlot==2&&roomMigration.rooms[0].wall==5&&roomMigration.rooms[0].floor==0&&roomMigration.rooms[0].items[0]==RoomEditor::Item{9,40,138,7,2},"room input bounds");
    check(decode(roomMigration,"{\"roomSchema\":9,\"customRoom\":true,\"rooms\":[[0,0,[0,0,0,0,0]]]}")&&!roomMigration.customRoom&&roomMigration.rooms[0].count==0,"unknown schema safely ignored");
    Settings roomFull;roomFull.customRoom=true;roomFull.roomSlot=2;roomFull.model="preserve-model";
    for(auto& r:roomFull.rooms){r.count=RoomEditor::capacity;for(int i=0;i<r.count;i++)r.items[i]={i,40+i*30,138,i%8,2};}
    Settings roomApplied;roomApplied.model="unchanged";
    check(applyRooms(roomApplied,encodeRooms(roomFull))&&roomApplied.rooms==roomFull.rooms&&roomApplied.roomSlot==2&&roomApplied.customRoom&&roomApplied.model=="unchanged","strict web room-only round trip");
    const auto originalRooms=encodeRooms(roomApplied);
    Settings weatherRooms=roomApplied,weatherLoaded;
    weatherRooms.rooms[0].weather=2;weatherRooms.rooms[1].weather=5;
    check(applyRooms(weatherLoaded,encodeRooms(weatherRooms))&&weatherLoaded.rooms==weatherRooms.rooms,"v2 room weather round trip");
    check(decode(weatherLoaded,encode(weatherRooms))&&weatherLoaded.rooms==weatherRooms.rooms,"weather persists with rollback-safe v1 settings geometry");
    check(!applyRooms(weatherLoaded,R"({"roomSchema":2,"customRoom":true,"roomSlot":0,"rooms":[[0,0],[0,0],[0,0]],"roomWeather":[0,6,0]})"),"reject invalid weather without modifying room");
    check(applyRooms(weatherLoaded,originalRooms)&&weatherLoaded.rooms==roomApplied.rooms,"legacy v1 room import has static default");

    auto preservedRoomSettings=saved;
    Assistant roomRelay;roomRelay.cfg.model="unchanged";
    roomRelay.roomRequestId=77;roomRelay.roomPending=true;roomRelay.roomDeadline=lv_tick_get()+60000;
    roomRelay.roomSession=std::string(32,'a');roomRelay.roomSnapshot=encodeRooms(roomRelay.cfg);
    roomRelay.handle({Net::RoomEditorPoll,77,200,"{\"pending\":true,\"layout\":"+originalRooms+"}",false});
    Settings linkedRoomSettings;
    check(roomRelay.cfg.rooms==roomFull.rooms&&roomRelay.cfg.model=="unchanged"&&roomRelay.roomSession.empty()&&decode(linkedRoomSettings,saved)&&linkedRoomSettings.rooms==roomFull.rooms,"native web relay atomically saves room-only update");
    // A real web relay can update the active room after a local edit.
    // The undo record must preserve other slots and never replace changed active data.
    RoomEditor::Undo undoFixture;
    auto beforeEdit=roomRelay.cfg.rooms[2];beforeEdit.wall=(beforeEdit.wall+1)%6;
    undoFixture.remember(2,beforeEdit,roomRelay.cfg.rooms[2]);
    check(undoFixture.available(2,roomRelay.cfg.rooms[2]),"undo valid for exact post-edit room");
    check(!undoFixture.available(1,roomRelay.cfg.rooms[2]),"undo rejects different slot even with identical layout");
    Settings webOther=roomRelay.cfg;webOther.rooms[0].floor=(webOther.rooms[0].floor+1)%6;
    roomRelay.roomSession=std::string(32,'d');roomRelay.roomPending=true;roomRelay.roomSnapshot=encodeRooms(roomRelay.cfg);
    roomRelay.handle({Net::RoomEditorPoll,77,200,"{\"pending\":true,\"layout\":"+encodeRooms(webOther)+"}",false});
    check(roomRelay.cfg.rooms==webOther.rooms&&undoFixture.available(2,roomRelay.cfg.rooms[2]),"web edit of other room preserves valid local undo");
    Settings webSame=roomRelay.cfg;webSame.rooms[2].floor=(webSame.rooms[2].floor+1)%6;
    roomRelay.roomSession=std::string(32,'e');roomRelay.roomPending=true;roomRelay.roomSnapshot=encodeRooms(roomRelay.cfg);
    roomRelay.handle({Net::RoomEditorPoll,77,200,"{\"pending\":true,\"layout\":"+encodeRooms(webSame)+"}",false});
    check(roomRelay.cfg.rooms==webSame.rooms&&!undoFixture.available(2,roomRelay.cfg.rooms[2]),"different web layout in same slot invalidates local undo");

    roomRelay.roomSession=std::string(32,'b');roomRelay.roomPending=true;roomRelay.roomSnapshot=encodeRooms(roomRelay.cfg);
    roomRelay.cfg.roomSlot=1;
    roomRelay.handle({Net::RoomEditorPoll,77,200,"{\"pending\":true,\"layout\":"+originalRooms+"}",false});
    check(roomRelay.cfg.roomSlot==1&&roomRelay.roomSession.empty(),"native concurrent room edit rejects stale web payload");
    roomRelay.roomSession=std::string(32,'c');roomRelay.roomPending=true;roomRelay.roomBase="http://127.0.0.1:9009";roomRelay.roomSnapshot=encodeRooms(roomRelay.cfg);
    roomRelay.handle({Net::RoomEditorPoll,77,200,"{\"pending\":true,\"layout\":"+originalRooms+"}",false});
    check(roomRelay.cfg.roomSlot==1&&roomRelay.roomSession.empty(),"room session cannot cross companion origin");
    saved=preservedRoomSettings;
    check(!applyRooms(roomApplied,"{\"roomSchema\":1,\"customRoom\":true,\"roomSlot\":0,\"rooms\":[[0,0,[0,-1,100,0,1]],[0,0],[0,0]]}")&&encodeRooms(roomApplied)==originalRooms,"reject unsafe web coordinates atomically");
    check(!applyRooms(roomApplied,"{\"roomSchema\":1,\"customRoom\":true,\"roomSlot\":0,\"rooms\":[[0,0],[0,0],[0,0]],\"panelKey\":\"no\"}")&&encodeRooms(roomApplied)==originalRooms,"reject extra settings from website");
    check(encode(roomFull).size()<4096,"all 30 objects alone still fit firmware decoder cap");
    Settings fullSettings=roomFull, fullReload;
    fullSettings.server="https://example.invalid/"+string(165,'a')+"/v1";
    fullSettings.host="http://example.invalid/"+string(169,'b');
    fullSettings.model=string(192,'x');fullSettings.ssid=string(32,'s');
    fullSettings.weatherCity=string(64,'w');fullSettings.wakeWord=string(32,'a');
    fullSettings.provider=string(32,'p');fullSettings.skinName=string(24,'M');
    for(int i=0;i<8;i++){
        fullSettings.deck[i]=12;fullSettings.deckLabels[i]=string(24,'l');fullSettings.deckColors[i]=7;
        string path="C:\\";
        for(int j=0;j<110;j++)path+="x\\";
        path+=string(240-path.size()-4,char('a'+i))+".exe";
        check(path.size()==240,"valid long fixture path");
        fullSettings.deckApps[i]=path;
    }
    auto fullDocument=encode(fullSettings);
    check(Net::validBase(fullSettings.server)&&Net::validBase(fullSettings.host)&&
        fullDocument.size()>4096&&fullDocument.size()<SettingsMaxBytes,"valid desktop schema exceeds historical 4096 cap");
    check(decode(fullReload,fullDocument)&&fullReload.rooms==fullSettings.rooms&&
        fullReload.server==fullSettings.server&&fullReload.host==fullSettings.host&&
        fullReload.model==fullSettings.model&&fullReload.ssid==fullSettings.ssid&&
        fullReload.deckLabels==fullSettings.deckLabels,"full room and text document round trip");
    // Windows alone loads local executable paths. Actual Windows UI fixture
    // tests those paths; the Linux simulator must still discard launch actions.
    check(fullReload.deck==array<int,8>{0,0,0,0,0,0,0,0},"simulator does not retain Windows launch actions");
    check(!decode(fullReload,fullDocument+string(SettingsMaxBytes-fullDocument.size()+1,' '))&&
        fullReload.rooms==fullSettings.rooms,"oversize rejected without mutating previous valid layout");
    fullSettings.deckApps={};fullSettings.deck.fill(0);
    check(encode(fullSettings).size()<4096,"same ASCII fixture without desktop paths fits legacy firmware decoder cap");
    Settings decorMigration;check(decode(decorMigration,"{\"deskDecor\":[90,-7,2,1,99]}")&&decorMigration.deskDecor==DeskDecor::Options{{3,0,2,1,3}},"out of range desk choices are clamped");
    check(decode(decorMigration,"{}")&&decorMigration.deskDecor==DeskDecor::Options{},"legacy settings default to original desk");
    Settings themeTest,themeReload;themeTest.theme=4;themeTest.deck[5]=11;themeTest.deckLabels[5]="My tile";themeTest.deckColors[5]=7;themeTest.weatherCity="Fixture";themeTest.clockStyle=2;themeTest.deskClockStyle=1;themeTest.background=10;themeTest.roomStyle=4;themeTest.chimeVolume=35;
    check(decode(themeReload,encode(themeTest))&&themeReload.theme==4&&themeReload.deck[5]==11&&themeReload.deckLabels[5]=="My tile"&&themeReload.deckColors[5]==7&&themeReload.weatherCity=="Fixture"&&themeReload.clockStyle==2&&themeReload.deskClockStyle==1&&themeReload.background==10&&themeReload.roomStyle==4&&themeReload.chimeVolume==35,"theme, deck, backdrop and chime persistence");
    // Theme IDs remain stable while the user-facing palette follows hue order.
    const int expectedOrder[]={3,11,5,4,10,2,6,1,0,9,7,8};
    const char* expectedNames[]={"Electric Violet","Blue","Green","Red","Yellow","Orange","Cyan","Rose","Slate","Lavender","Lime","Copper"};
    auto luminance=[](unsigned color){
        float l=0;const float weights[]={.2126f,.7152f,.0722f};
        for(int i=0;i<3;i++){float x=((color>>(16-8*i))&255)/255.f;l+=weights[i]*(x<=.04045f?x/12.92f:powf((x+.055f)/1.055f,2.4f));}
        return l;
    };
    auto contrast=[&](unsigned a,unsigned b){float x=luminance(a),y=luminance(b);return (max(x,y)+.05f)/(min(x,y)+.05f);};
    set<unsigned> uniqueSwatches,uniqueSurfaces;
    for(int slot=0;slot<UI::themeCount;slot++){
        const int id=UI::themeDisplayOrder[slot];
        check(id==expectedOrder[slot]&&string(UI::themeName(id))==expectedNames[id],"rainbow order preserves theme identity");
        UI::setTheme(id);
        check(UI::themeIndex()==id&&UI::themeColor(UI::violet)==UI::themeSwatch(id),"selected theme uses its exact swatch");
        uniqueSwatches.insert(UI::themeSwatch(id));uniqueSurfaces.insert(UI::themeColor(UI::panel));
        check(contrast(UI::themeColor(UI::fg),UI::themeColor(UI::accent))>=4.5f,"button text contrast");
        check(contrast(UI::themeColor(UI::violet),UI::themeColor(UI::soft))>=4.5f,"accent contrast on soft surface");
        check(contrast(UI::themeColor(UI::dim),UI::themeColor(UI::panel))>=4.5f,"secondary text contrast");
        check(UI::themeColor(UI::good)==UI::good&&UI::themeColor(UI::bad)==UI::bad,"status color semantics unchanged");
        Settings storedTheme,reloadedTheme;storedTheme.theme=id;storedTheme.deckColors[0]=id+1;
        check(decode(reloadedTheme,encode(storedTheme))&&reloadedTheme.theme==id&&reloadedTheme.deckColors[0]==id+1,"theme and deck color IDs survive reload");
    }
    check(uniqueSwatches.size()==UI::themeCount&&uniqueSurfaces.size()==UI::themeCount,"distinct swatches and UI material families");
    auto cyan=UI::themeSwatch(6),green=UI::themeSwatch(2),blue=UI::themeSwatch(1);
    check((cyan&255)>((cyan>>8)&255)&&((cyan>>8)&255)>((cyan>>16)&255)+120,"cyan is electric blue-cyan rather than green");
    check(((green>>8)&255)>(green&255)&&((blue&255)-((blue>>8)&255))>70,"green and blue remain distinct");
    UI::setTheme(0);check(UI::themeColor(UI::accent)==0x8f00ff,"Electric Violet remains the original default");
    check(Net::validWakeWord("Hey Duck") && !Net::validWakeWord("bad  phrase") &&
              !Net::validWakeWord("bad!"), "wake phrase validation");
    check(Net::validPanelBase("http://192.168.1.10:8765") &&
          Net::validPanelBase("http://10.0.0.1:8765") &&
          Net::validPanelBase("http://172.16.0.1:8765") &&
          !Net::validPanelBase("http://172.32.0.1:8765") &&
          !Net::validPanelBase("http://192.168.1.10:8765/other") &&
          !Net::validPanelBase("http://127.0.0.1:8765"), "panel LAN origin validation");
    Settings paired, restoredPair;
    paired.host="http://192.168.1.10:8765";
    paired.panelKey="0123456789abcdef0123456789abcdef";
    check(decode(restoredPair,encode(paired)) && restoredPair.panelKey==paired.panelKey,"persist valid pairing key");
    paired.host="http://203.0.113.10:8765";
    check(decode(restoredPair,encode(paired)) && restoredPair.panelKey.empty(),"discard key outside LAN");
    check(Vision::base64({0x66,0x6f,0x6f})=="Zm9v"&&Vision::base64({0x66})=="Zg==","vision base64 encoding");
    check(Net::localVisionBase("http://127.0.0.1:1234/v1")&&Net::localVisionBase("http://192.168.1.20:11434/v1")&&!Net::localVisionBase("https://api.example.com/v1"),"vision endpoint restricted to explicit local backend");
    auto vision=Net::prompt("vision",{{true,"what is this"}},"Zg==");
    check(vision.find("data:image/jpeg;base64,Zg==")!=string::npos&&vision.find("image_url")!=string::npos,"vision image payload");
    auto typed=Net::prompt("fixture",{{true,"Hello"}},{},true,false);
    auto spoken=Net::prompt("fixture",{{true,"Hello"}},{},true,true);
    auto managed=Net::prompt("fixture",{{true,"Hello"}},{},false,true);
    check(typed.find("spoken out loud")==string::npos&&spoken.find("spoken out loud")!=string::npos&&spoken.find("Jesse Bohmer")!=string::npos,"voice-only style on direct local system instruction");
    check(managed.find("\"boer_voice_mode\":true")!=string::npos&&managed.find("spoken out loud")==string::npos,"trusted bridge receives only boolean voice mode");
    auto reply=Net::speech("**Sure.**\n- Open [settings](https://example.test/).\n~~~\nsecret_code_here();\n~~~\nReady?");
    check(reply.find("Sure.")!=string::npos&&reply.find("settings")!=string::npos&&reply.find("https://")==string::npos&&reply.find("secret_code_here")==string::npos&&reply.find("More details")!=string::npos,"speech preserves useful reply, skips code and raw links");
    auto silent=Chime::wave(0),quiet=Chime::wave(28);
    check(silent.size()==quiet.size()&&silent[0]=='R'&&silent[8]=='W',"valid PCM WAV header");
    check(std::all_of(silent.begin()+44,silent.end(),[](uint8_t x){return x==0;})&&quiet!=silent,"volume scales generated chime");
    // Presentation is local, deterministic, and subordinate to real AI work.
    {
        using namespace Presence;
        ActivityHint hint;
        hint.set(PcActivity::Active,0xfffffff0u);
        check(hint.recentActive(10),"PC presence wraps safely");
        check(!hint.recentActive(16000),"PC status expires rather than pretending activity");
        hint.set(PcActivity::Idle,20000);check(!hint.recentActive(20001),"PC idle does not suppress resting");
        Tracker buddy;
        check(buddy.update(0,{}).pose==Pose::Rest,"presence starts quietly");
        check(buddy.update(13050,{}).pose==Pose::Curious,"occasional idle curiosity");
        check(buddy.update(14000,{false,true,false,false,false}).pose==Pose::Music,"music reaction");
        check(buddy.update(15000,{true,true,false,false,false}).pose==Pose::Focus,"focus takes priority over music");
        check(buddy.update(15100,{true,true,false,false,true}).pose==Pose::Rest,"active conversation wins");
        buddy.celebrate(16000);
        check(buddy.update(16000,{}).pose==Pose::Celebrate,"focus finish celebrates");
        check(buddy.update(19300,{}).pose==Pose::Rest,"celebration expires");
        check(buddy.update(60000,{false,false,false,true,false}).pose==Pose::Drowsy,"quiet idle after inactivity");
        check(buddy.update(60100,{}).pose==Pose::Welcome,"welcome on return");
        check(buddy.update(62300,{}).pose==Pose::Rest,"welcome expires");
        check(buddy.update(63000,{false,false,true,false,false}).pose==Pose::Welcome,"PC connected reaction");
        buddy.celebrate(0xfffffff0u);
        check(buddy.update(10,{false,false,true,false,false}).pose==Pose::Celebrate,"timer wrap safe");
        check(buddy.update(3300,{false,false,true,false,false}).pose!=Pose::Celebrate,"wrapped timer expires");
        int blinks=0;
        for(unsigned t=0;t<42000;t+=10)blinks+=blinking(t,0);
        check(blinks>80&&blinks<350,"short natural blinks with eyes mostly open");
    }
    init();
    voiceStateChecks(check);
    typographyTest();
    connectionSafetyTest();
    artworkSafetyTest();
    std::vector<uint8_t> fixture(128*128*4,255);
    check(!Scene::setSkin(fixture.data(),65,64),"reject arbitrary PNG dimension");
    check(Scene::setSkin(fixture.data(),128,128)&&Scene::skinHeight()==64,"HD PNG normalization");
    check(Scene::setSkin(fixture.data(),64,32)&&Scene::skinHeight()==32,"legacy skin");
    Scene::setCharacter(3);
    for(int m=0;m<6;m++)check(Scene::render(600,Mood(m),12,34,true)!=nullptr,"custom skin mood");
    // The physical panel consumes the exact bounded RGBA packet, then uses
    // the same renderer and original skin pixels as the desktop.
    {
        auto source=skinFixture();std::string wire="BSK2";
        wire.push_back(64);wire.push_back(1);wire.push_back(4);wire+="Test";
        wire.append(reinterpret_cast<const char*>(source.data()),source.size());
        SkinLink::Packet packet;
        check(SkinLink::parse(wire,packet)&&packet.name=="Test"&&packet.height==64&&packet.slim,"bounded PC skin packet");
        check(!SkinLink::parse(wire+"x",packet)&&!SkinLink::parse("BSK2",packet),"reject oversized and truncated skin packets");
        Assistant import;import.skinSyncPending=true;import.cfg.character=3;
        import.handle({Net::AvatarSkin,0,200,wire,false});
        check(!import.skinSyncPending&&import.cfg.skinName=="Test"&&import.cfg.skinSlim&&Scene::hasSkin(),"actual skin event uses downloaded skin");
        check(memcmp(Scene::skinData(),source.data(),source.size())==0,"sync preserves exact RGBA atlas");
        Scene::clearSkin();Scene::setCharacter(0);
    }
    auto artSkin=skinFixture();
    check(Scene::setSkin(artSkin.data(),64,64),"load original test avatar");
    Scene::setSlim(false);Scene::setCharacter(3);
    auto* full=Scene::render(900,Mood::Idle,12,34,true);
    auto to565=[](unsigned c){return uint16_t(((c>>8)&0xf800)|((c>>5)&0x7e0)|((c>>3)&31));};
    auto* image=reinterpret_cast<const uint16_t*>(full->data);
    // Drops-style pixel plates: front x306..429, side x430..493, head y50..189.
    check(image[135*800+370]==to565(0xcba172),"upright face texels preserve imported color");
    check(image[52*800+313]==to565(0x885bd5),"hat overlay rendered");
    auto shade565=[&](unsigned a,unsigned b,int amount){
        unsigned c=0;for(int bit:{0,8,16})c|=((((a>>bit)&255)*(256-amount)+((b>>bit)&255)*amount)>>8)<<bit;
        return to565(c);
    };
    check(image[135*800+451]==shade565(0xcba172,0x1b1629,54),"side face retains UV color with shade");
    vector<uint16_t> classicSkin(image,image+800*280);
    auto renderSkin=[&](unsigned at,Mood mood){
        auto* f=Scene::render(at,mood,12,34,true);
        auto* p=reinterpret_cast<const uint16_t*>(f->data);
        return vector<uint16_t>(p,p+800*280);
    };
    auto sameHead=[](const vector<uint16_t>& a,const vector<uint16_t>& b){
        for(int y=50;y<190;y++)if(!equal(a.begin()+y*800+306,a.begin()+y*800+494,b.begin()+y*800+306))return false;
        return true;
    };
    auto sameBody=[](const vector<uint16_t>& a,const vector<uint16_t>& b){
        for(int y=190;y<244;y++)if(!equal(a.begin()+y*800+314,a.begin()+y*800+486,b.begin()+y*800+314))return false;
        return true;
    };
    Scene::setSlim(true);
    auto slimSkin=renderSkin(900,Mood::Idle);
    check(sameHead(classicSkin,slimSkin)&&!sameBody(classicSkin,slimSkin),"slim sleeves preserve the same upright head");
    Scene::setSlim(false);
    for(int m=0;m<6;m++)check(sameHead(classicSkin,renderSkin(900,Mood(m))),"head remains registered across moods");
    auto talkA=renderSkin(900,Mood::Speaking),talkB=renderSkin(1100,Mood::Speaking);
    check(sameHead(talkA,talkB)&&!sameBody(talkA,talkB),"animated sleeves keep the face static");
    auto paintSkinRect=[](vector<uint8_t>& p,int x,int y,int w,int h,unsigned color,uint8_t alpha=255){
        for(int j=y;j<y+h;j++)for(int i=x;i<x+w;i++){
            auto* q=&p[4*(j*64+i)];q[0]=color>>16;q[1]=color>>8;q[2]=color;q[3]=alpha;
        }
    };
    auto layeredSkin=artSkin;
    paintSkinRect(layeredSkin,36,52,4,12,0x50e098);
    paintSkinRect(layeredSkin,44,12,1,1,0xff0000,128);
    check(Scene::setSkin(layeredSkin.data(),64,64),"modern skin with independent sleeve and semitransparent overlay");
    auto renderedLayer=renderSkin(900,Mood::Idle);
    check(renderedLayer[135*800+370]==shade565(0xcba172,0xff0000,129),"semi-alpha face overlay composites over base");
    check(renderedLayer[200*800+414]==to565(0x50e098),"modern left sleeve uses its own UV face");
    auto legacySkin=artSkin;
    paintSkinRect(legacySkin,44,20,1,12,0x990000);paintSkinRect(legacySkin,45,20,1,12,0x009900);
    paintSkinRect(legacySkin,46,20,1,12,0x000099);paintSkinRect(legacySkin,47,20,1,12,0xffffff);
    check(Scene::setSkin(legacySkin.data(),64,32),"legacy mirrored limbs supported");
    auto renderedLegacy=renderSkin(900,Mood::Idle);
    check(renderedLegacy[200*800+316]==to565(0x990000)&&renderedLegacy[200*800+409]==to565(0xffffff),"legacy sleeve texels mirror in place");
    check(Scene::setSkin(artSkin.data(),64,64),"restore original test skin");
    const auto* custom=Scene::portrait(3);
    check(custom&&custom->header.w==128&&custom->header.h==112,"native resolution skin preview");
    check(custom->data_size==128*112*2,"preview buffer size");
    std::set<unsigned> skins;
    for(int m=0;m<6;m++){
        auto* frame=Scene::render(900,Mood(m),12,34,true);
        unsigned hash=0;for(unsigned k=0;k<frame->data_size;k++)hash=hash*31+frame->data[k];
        skins.insert(hash);
    }
    check(skins.size()>=5,"distinct animated custom states");
    // The same native renderer powers the simulator, web demo and firmware.
    // Pixel comparison verifies expressions without adding a new framebuffer.
    {
        using namespace Presence;
        Scene::setCharacter(0);
        auto frame=[&](Pose p,Mood mood){
            Scene::setPresence({p,600});
            auto* d=Scene::render(2700,mood,12,34,false);
            auto* px=reinterpret_cast<const uint16_t*>(d->data);
            std::vector<uint16_t> area;
            for(int y=0;y<264;y++)area.insert(area.end(),px+y*800+210,px+y*800+540);
            return area;
        };
        auto still=frame(Pose::Rest,Mood::Idle);
        for(auto pose:{Pose::Curious,Pose::Drowsy,Pose::Focus,Pose::Music,Pose::Welcome,Pose::Celebrate})
            check(frame(pose,Mood::Idle)!=still,"each presence produces a visible distinction");
        for(auto mood:{Mood::Listening,Mood::Processing,Mood::Speaking,Mood::Error,Mood::Disconnected})
            check(frame(Pose::Celebrate,mood)==frame(Pose::Rest,mood),"AI mood overrides idle presence");
        Scene::setPresence({});
    }
    Scene::clearSkin();Scene::setCharacter(0);
    // Portrait buffers must remain unique and stable when all cards are visible.
    std::set<const uint8_t*> portraits;
    for (int c : {0,1,2,4,5,6,7,8,9,10,11}) portraits.insert(Scene::portrait(c)->data);
    check(portraits.size() == 11, "eleven independent built-in portrait buffers");
    // Weather must animate outside the companion, and room styles must change actual art.
    auto sceneRegion=[](unsigned when,int backdrop,int room){
        Scene::setRoomStyle(room);Scene::setBackground(backdrop);
        auto* f=Scene::render(when,Mood::Idle,12,34,false);
        auto* px=reinterpret_cast<const uint16_t*>(f->data);
        unsigned hash=0;for(int y=0;y<155;y++)for(int x=282;x<520;x++)hash=hash*31+px[y*800+x];
        return hash;
    };
    check(sceneRegion(1000,2,0)!=sceneRegion(1600,2,0),"rain animation changes actual window");
    check(sceneRegion(1000,6,0)!=sceneRegion(1600,6,0),"snow animation changes actual window");
    check(sceneRegion(1000,1,0)!=sceneRegion(1000,1,1),"room art varies");
    check(sceneRegion(1000,7,0)!=sceneRegion(1000,8,0),"rain day and night differ");
    check(sceneRegion(1000,9,0)!=sceneRegion(1000,10,0),"snow day and night differ");
    check(sceneRegion(1000,11,0)!=sceneRegion(1600,11,0),"fog animation");
    for(int mode=15;mode<=20;mode++){
        Settings weather,restored;weather.background=mode;
        check(decode(restored,encode(weather))&&restored.background==mode,"manual weather ID persists");
        check(sceneRegion(1000,mode,0)!=sceneRegion(1600,mode,0),"manual weather animates");
    }
    for(int mode=15;mode<=19;mode+=2)
        check(sceneRegion(1000,mode,0)!=sceneRegion(1000,mode+1,0),"manual day/night weather differs");
    check(sceneRegion(1000,1,3)!=sceneRegion(1000,1,4),"new rooms differ");
    Scene::setRoomStyle(0);Scene::setBackground(0);
    if (argc > 1)
        serverTest(argv[1]);
    else {
        navTest();
        uiRegressionMatrix();
    }
    Net::shutdown();
    lv_deinit();
    cout << "PASS" << endl;
}




