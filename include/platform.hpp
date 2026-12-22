#pragma once
#include <string>
#include <cstdint>
#include <array>
struct Settings {
    std::string server = "http://127.0.0.1:1234/v1", model = "", host = "http://127.0.0.1:8765", ssid;
    std::string panelKey;
    std::string wakeWord = "boer", provider = "Custom";
    int character = 0, theme = 0;
    std::array<int,8> deck{{0,1,2,3,4,5,6,7}};
    bool skinSlim = false;
    bool localVoice = true;
    std::string skinName = "Custom skin";
    int brightness = 90, saver = 5, utcMinutes = 0;
    bool demo = true, voice = false, wake = false, localTime = true;
};
std::string encode(const Settings&);
bool decode(Settings&, const std::string&);
namespace Device {
#ifdef _WIN32
bool chatgptConnect();
bool startCompanion();
bool openNetworkSettings();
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
bool linked();
std::string info();
} // namespace Device
namespace App {
void start();
void tick();
void key(uint32_t code);
void activity();
const char* page();
} // namespace App



