#pragma once
#include "platform.hpp"
#include <vector>
#include <functional>
namespace Net {
bool validPanelBase(const std::string&);
bool validPanelKey(const std::string&);
bool validWakeWord(const std::string& word);
enum Kind { Models, Chat, Status, Media, Record, Transcribe, Speak, Wake, Artwork, Chime, VoiceStatus, Weather, ScreenCapture, ScreenPreviewData, ScreenAsk, ScreenDiscard, VoicePrefs, VoicePreview, AvatarSkin, PcAwareness, RoomEditorStart, RoomEditorPoll, Updates };
constexpr size_t artworkBytes = 220u * 220u * 2u;
constexpr size_t screenPreviewBytes=220u*124u*2u;
struct Message {
    bool user;
    std::string text;
    bool localOnly = false; // Never send locally answered PC facts to an AI provider.
};
struct Job {
    Kind kind;
    unsigned id;
    std::string url, body;
    std::string panelKey;
    bool usbEligible = false; // set only for the configured companion origin
};
struct Event {
    Kind kind;
    unsigned id;
    int status;
    std::string data;
    bool partial;
};
using Sink = std::function<bool(const char*, size_t)>;
using Emit = std::function<void(Event)>;
bool validBase(const std::string&);
bool localVisionBase(const std::string&);
std::string prompt(const std::string& model, const std::vector<Message>& log,const std::string& image={},bool identity=false,bool spoken=false);
std::string speech(const std::string& text);
int request(const Job&, const Sink&);
void run(const Job&, const Emit&);
void start();
bool enqueue(Job);
bool poll(Event&);
void shutdown();
} // namespace Net

