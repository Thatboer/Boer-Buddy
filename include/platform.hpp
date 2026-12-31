#pragma once
#include <string>
#include <cstdint>
#include <cstddef>
#include <array>
#include <vector>
#include "desk_decor.hpp"
#include "room_editor.hpp"
// Desktop settings include eight escaped Windows paths; keep their whole
// serialized document bounded independently of the firmware NVS capacity.
#ifdef ARDUINO
inline constexpr std::size_t SettingsMaxBytes = 4096;
#else
inline constexpr std::size_t SettingsMaxBytes = 16 * 1024;
#endif
struct Settings {
    std::string server = "http://127.0.0.1:1234/v1", model = "", host = "http://127.0.0.1:8765", ssid;
    std::string panelKey, weatherCity;
    std::string wakeWord = "boer", provider = "Custom";
    int character = 0, theme = 0, background = 0, roomStyle = 0, clockStyle = 0, deskClockStyle = 0, saverBrightness = 48, chimeVolume = 28;
    DeskDecor::Options deskDecor{};
    bool customRoom=false;
    int roomSlot=0;
    std::array<RoomEditor::Layout,RoomEditor::slots> rooms{};
    std::array<int,2> focusSeconds{{1500,300}};
    std::array<int,8> deck{{0,1,2,3,4,5,6,7}};
    std::array<std::string,8> deckLabels{},deckApps{};
    std::array<int,8> deckColors{};
    bool skinSlim = false;
    bool localVoice = true, voiceSelectionExplicit = false;
    std::string skinName = "Custom skin";
    int brightness = 90, saver = 5, utcMinutes = 0;
    bool demo = true, voice = false, wake = false, localTime = true, followPcClock = true;
};
std::string encodeRooms(const Settings&);
bool applyRooms(Settings&,const std::string&);
std::string encode(const Settings&);
bool decode(Settings&, const std::string&);
namespace Device {
#ifdef ARDUINO
bool syncClock(int64_t epoch);
#endif
#ifdef _WIN32
bool chatgptConnect();
bool startCompanion();
bool openNetworkSettings();
bool openIntegrations(bool voice=false, bool updates=false);
bool openRoomEditor(const std::string&);
std::string chooseApplication();
// Captures the primary display into an in-memory JPEG and matching RGB565 preview.
bool captureScreen(std::vector<uint16_t>& preview,std::string& image);
bool launchApplication(const std::string&);
#endif
#ifndef ARDUINO
int chooseSkin(); // 1 imported, 0 canceled, -1 invalid
bool loadSkin();
bool saveSkin();
#endif
void load(Settings&);
bool save(const Settings&);
void join(const std::string& ssid, const std::string& password);
void light(int percent);
#ifndef ARDUINO
bool chime(int percent);
#endif
bool linked();
std::string info();
} // namespace Device
namespace App {
void start();
void tick();
void key(uint32_t code);
void activity();
// Call from a debounced encoder on the UI thread; no board pin is assumed.
void rotateFocus(int steps);
#ifndef ARDUINO
// Native desktop controls and the headless interaction test share this entry point.
void desktopShortcut(int action);
#endif
const char* page();
} // namespace App



