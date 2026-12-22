#include "assistant.hpp"
#include <ArduinoJson.h>
#include <algorithm>
using namespace Net;
using std::string;
namespace {
uint32_t now() {
    return lv_tick_get();
}
bool due(unsigned t) {
    return int32_t(now() - t) >= 0;
}
string pcBase(const Settings& cfg) {
#ifdef _WIN32
    // Windows media is always local to the PC, regardless of AI or voice address.
    return "http://127.0.0.1:8768";
#else
    return cfg.host;
#endif
}
string voiceBase(const Settings& cfg) {
#ifdef _WIN32
    if (cfg.localVoice) return pcBase(cfg);
#endif
    return cfg.host;
}
const char* tracks[] = {"Afterglow", "Lunar Drive", "Violet Hours"};
string reason(int code) {
    switch (code) {
    case 0:
        return "Server unreachable";
    case 401:
    case 403:
        return "Access denied";
    case 409:
        return "Account changed - reconnect";
    case 429:
        return "Usage limit - manage account";
    case 413:
        return "Reply too long";
    case 495:
        return "Use a local HTTP bridge";
    case 502:
        return "Incomplete reply";
    default:
        return "HTTP " + std::to_string(code);
    }
}
} // namespace
bool Assistant::submit(Job job) {
    if (Net::validPanelBase(cfg.host) && Net::validPanelKey(cfg.panelKey)) {
        if (job.url.rfind(cfg.host + "/", 0) == 0)
            job.panelKey = cfg.panelKey;
    }
#ifdef ARDUINO
    // The paired companion requires a key; never send voice or media commands
    // to an unpaired host.
    if (job.kind != Models && job.kind != Chat && job.panelKey.empty()) return false;
#endif
    return Net::enqueue(std::move(job));
}
string Assistant::modelLabel(const string& id) const {
    if (id.empty()) return "Automatic";
    for (size_t i = 0; i < models.size() && i < modelNames.size(); ++i)
        if (models[i] == id && !modelNames[i].empty()) return modelNames[i];
    return id;
}
void Assistant::notify(const string& text) {
    notice = text;
    noticeEnd = now() + 4000;
}
void Assistant::set(Mood state) {
    mood = state;
    changed = true;
}
void Assistant::newChat() {
    if (busy) {
        notify("Wait for the current reply");
        return;
    }
    if (!chat().empty())
        chats.insert(chats.begin(), std::vector<Message>{});
    if (chats.size() > 5)
        chats.pop_back();
    changed = true;
}
void Assistant::clearWeather(){
    weatherReady=false;weatherAt=now();weatherBackground=4;weatherLabel.clear();
}
void Assistant::resetLink() {
    generation++;
    models.clear();
    modelNames.clear();
    if (cfg.provider != "ChatGPT") accountTag.clear();
    connected = cfg.demo;
    probing = checking = wakePending = false;
 #if defined(_WIN32) || defined(ARDUINO)
    hostOnline = false;
#else
    hostOnline = cfg.demo;
#endif
    status = cfg.demo ? "Simulation" : "Offline";
 #if defined(_WIN32) || defined(ARDUINO)
    companion = "Disconnected";
#else
    companion = cfg.demo ? "Simulated" : "Disconnected";
#endif
 #if defined(_WIN32) || defined(ARDUINO)
    track = "";
#else
    track = cfg.demo ? tracks[song] : "";
#endif
 #if defined(_WIN32) || defined(ARDUINO)
    artist = "";
#else
    artist = cfg.demo ? "BOER Radio" : "";
#endif
    mediaSource.clear();mediaBackend.clear();sources=0;volume=-1;mediaReady=cfg.demo;mediaPending=false;voiceReady=false;wakeReady=false;recordingReady=false;
    artworkId.clear();artworkRequested.clear();artwork.clear();artworkPending=false;artworkAt=now();
    playing = false;
    cpu = ram = disk = 0;
    set(cfg.demo ? Mood::Idle : Mood::Disconnected);
    hostAt = wakeAt = voiceAt = now();voiceChecking=false;weatherPending=false;clearWeather();
    probeAt = now();
    if (!cfg.demo)
        probe();
}
void Assistant::probe() {
    if (cfg.demo || busy || probing)
        return;
    if (!Device::linked()) {
        if (connected || status != "Wi-Fi offline")
            set(Mood::Disconnected);
        connected = false;
        status = "Wi-Fi offline";
        probeAt = now() + 4000;
        return;
    }
    probing = submit({Models, generation, cfg.server + "/models", ""});
    if (!connected && probing)
        status = "Connecting";
    probeAt = now() + 5000;
}
void Assistant::fail(const string& message, bool link) {
    busy = streaming = recording = voiceChat = false;
    if (link) {
        connected = false;
        status = "Offline";
        probeAt = now() + 5000;
    }
    set(link ? Mood::Disconnected : Mood::Error);
    notify(message);
}
void Assistant::ask(string message, bool spoken,const string& image) {
    if (busy || message.find_first_not_of(" \t\r\n") == string::npos)
        return;
    if(!image.empty()&&(cfg.demo||cfg.provider=="ChatGPT"||!Net::localVisionBase(cfg.server)||image.size()>900000)){
        notify("Screen analysis requires a local vision model");return;
    }
    if (!cfg.demo && !Device::linked()) {
        fail("Connect to Wi-Fi first", true);
        return;
    }
    if (!cfg.demo && cfg.provider == "ChatGPT" && (!connected || accountTag.empty())) {
        notify("Connect your ChatGPT account first");
        return;
    }
    busy = true;
    voiceChat = spoken;
    set(Mood::Processing);
    auto& log = chat();
    if (log.size() >= 12)
        log.erase(log.begin(), log.begin() + 2);
    log.push_back({true, message});
    if (cfg.demo) {
        demoReply =
            "This is a simulated reply. Open Settings and choose AI connections to connect your model.";
        if (message.find("focus") != string::npos)
            demoReply = "Try a 25-minute focus session, followed by a five-minute break. You can start "
                        "the timer in Focus.";
        stepAt = now() + 650;
    } else {
        string body = prompt(cfg.model, log,image);
        if (cfg.provider == "ChatGPT") {
            JsonDocument payload;
            if (deserializeJson(payload, body)) {
                fail("Could not prepare chat");
                return;
            }
            payload["boer_connection_id"] = accountTag;
            body.clear();
            serializeJson(payload, body);
        }
        if (!submit({Chat, generation, cfg.server + "/chat/completions", body})) {
            log.push_back({false, "Request queue full"});
            fail("Try again shortly");
            return;
        }
    }
    log.push_back({false, ""});
    streaming = true;
}
void Assistant::press() {
    if (busy)
        return;
    if (!cfg.demo && cfg.provider == "ChatGPT" && !connected) {
        notify("Connect your ChatGPT account first");
        return;
    }
    if (!cfg.demo && !cfg.voice) {
        notify("Enable voice in Settings > Voice & PC link");
        return;
    }
#ifdef _WIN32
    if (!cfg.demo && cfg.localVoice) {
        if (!Device::startCompanion()) {notify("PC link missing: extract the full ZIP");return;}
        if (!hostOnline) {hostAt=now();notify("Starting PC voice - try again shortly");return;}
        if (!voiceReady) {notify("Windows audio unavailable - check PC link");return;}
    }
#endif
#ifdef ARDUINO
    if (!cfg.demo && (!hostOnline || !voiceReady)) {
        hostAt=now(); notify("Pair the PC and enable its microphone"); return;
    }
#endif
#ifdef _WIN32
    if(!cfg.demo&&!cfg.localVoice&&!voiceReady){voiceAt=now();notify("External voice link unavailable - check Voice & PC link");return;}
#endif
    if (!cfg.demo && !submit({Record, generation, voiceBase(cfg) + "/voice/start", "{}"})) {
        notify("Companion busy");
        return;
    }
    busy = recording = true;
    recordingReady=cfg.demo;
    mood = Mood::Listening;
}
void Assistant::release() {
    if (!recording)
        return;
    recording = busy = false;
    if (cfg.demo) {
        ask("Help me focus", true);
        return;
    }
    if (submit({Transcribe, generation, voiceBase(cfg) + "/voice/stop", "{}"})) {
        busy = true;
        set(Mood::Processing);
    } else
        fail("Voice request failed");
}
void Assistant::media(const string& cmd) {
#if !defined(_WIN32) && !defined(ARDUINO)
    if (cfg.demo) {
        if(cmd=="calculator"||cmd=="notepad"){notify("Requires Windows PC link");return;}
        if (cmd == "toggle")
            playing = !playing;
        if (cmd == "next" || cmd == "previous")
            song = (song + (cmd == "next" ? 1 : 2)) % 3;
        if (cmd == "louder" || cmd == "quieter")
            volume = std::clamp((volume<0?50:volume) + (cmd == "louder" ? 5 : -5), 0, 100);
        track = tracks[song];
        changed = true;
        return;
    }
    #endif
    if(mediaPending){notify("Wait for the player");return;}
    if(!hostOnline){notify("Start the PC music link first");return;}
    JsonDocument req;req["source"]=mediaSource;string body;serializeJson(req,body);
    mediaPending=submit({Media, generation, pcBase(cfg) + "/media/" + cmd, body});
    if(!mediaPending)notify("Companion busy");
}
void Assistant::handle(Event e) {
    if (e.id != generation)
        return;
    bool ok = e.status == 200;
    if (e.kind == Artwork) {
        artworkPending = false;
        if (artworkRequested == artworkId && !artworkId.empty() &&
            ok && e.data.size() == artworkBytes) {
            artwork = std::move(e.data);
            changed = true;
        }
        artworkAt = now() + (ok ? 1000 : 4000);
        return;
    }
    JsonDocument d;
    if (ok && e.kind != Chat)
        ok = !deserializeJson(d, e.data);
    if (e.kind == Models) {
        probing = false;
        const bool chatgpt = cfg.provider == "ChatGPT";
        bool manual = !chatgpt && (e.status == 404 || e.status == 405);
        models.clear();
        modelNames.clear();
        if (ok) {
            for (JsonObject m : d["data"].as<JsonArray>()) {
                string id = m["id"] | "";
                string display = m["display_name"] | "";
                if (!id.empty() && id.size() < 128 &&
                    std::find(models.begin(), models.end(), id) == models.end()) {
                    models.push_back(id);
                    modelNames.push_back(display.size() < 128 ? display : "");
                }
                if (models.size() >= 24) break;
            }
            if (chatgpt) {
                string tag = d["boer_connection_id"] | "";
                if (tag.empty() || tag.size() > 128 || models.empty()) {
                    ok = false;
                } else {
                    if (!accountTag.empty() && accountTag != tag) {
                        chats = {{}};
                        accountChanged = true;
                    }
                    accountTag = tag;
                }
            }
            if (ok && !models.empty() &&
                (cfg.model.empty() || (chatgpt && std::find(models.begin(), models.end(), cfg.model) == models.end())))
                cfg.model = models[0];
        }
        connected = ok || manual;
        if (chatgpt && !ok) {
            if (e.status == 401 || e.status == 403 || e.status == 409) {
                if (!accountTag.empty()) {
                    chats = {{}};
                    accountChanged = true;
                }
                accountTag.clear();
                status = "ChatGPT sign-in required";
            } else if (e.status == 0) status = "Open ChatGPT helper";
            else if (e.status == 200) status = "Update connection helper";
            else status = reason(e.status);
        } else
            status = manual ? "Manual model" : (ok ? "Connected" : reason(e.status));
        if (!busy)
            mood = connected ? Mood::Idle : e.status == 0 ? Mood::Disconnected : Mood::Error;
        probeAt = now() + (connected ? 45000 : 7000);
        changed = true;
    } else if (e.kind == Chat) {
        if (!streaming)
            return;
        auto& answer = chat().back().text;
        if (e.partial) {
            answer += e.data;
            textChanged = true;
            return;
        }
        streaming = false;
        if (!ok) {
            if (cfg.provider == "ChatGPT" && (e.status == 401 || e.status == 403 || e.status == 409)) {
                chats = {{}};
                accountTag.clear();
                accountChanged = true;
                fail("ChatGPT account connection changed", true);
                status = "ChatGPT sign-in required";
            } else {
                answer += (answer.empty() ? "" : "\n") + string("[") + reason(e.status) + "]";
                fail(reason(e.status), e.status == 0);
            }
            return;
        }
        status = "Connected";
        connected = true;
        if (voiceChat && cfg.voice &&
            submit({Speak, generation, voiceBase(cfg) + "/voice/speak", speech(answer)})) {
            set(Mood::Speaking);
        } else {
            busy = false;
            set(Mood::Idle);
        }
        voiceChat = false;
    } else if (e.kind == Status || e.kind == Media) {
        if (e.kind == Status) checking = false;
        else mediaPending=false;
        // Command rejection is not a disconnected PC. Retain last known status until a poll.
        if(e.kind==Media&&!ok){notify("Media control failed");hostAt=now();return;}
        bool before=hostOnline;
        hostOnline = ok;
        companion = ok ? "Connected" : reason(e.status);
        bool newVoice=ok && (d["voice_ready"]|false);
#ifdef _WIN32
        if(!cfg.localVoice)newVoice=voiceReady;
#endif
        bool newWake=ok && (d["wake_ready"]|false);
#ifdef _WIN32
        if(!cfg.localVoice)newWake=wakeReady;
#endif
        bool mediaChanged=before!=hostOnline || newVoice!=voiceReady || newWake!=wakeReady;
        wakeReady=newWake;
        voiceReady=newVoice;
        if (ok) {
            cpu = std::clamp(d["cpu"] | 0, 0, 100);
            ram = std::clamp(d["memory"] | 0, 0, 100);
            disk = std::clamp(d["disk"] | 0, 0, 100);
            string newTrack=d["track"]|"System media",newArtist=d["artist"]|"",newSource=d["source"]|"",newBackend=d["backend"]|"PC media";
            int count=std::clamp(d["sources"]|0,0,100);
            int newVolume=d["app_volume"].is<int>()?std::clamp(d["app_volume"].as<int>(),0,100):-1;
            bool newPlaying=d["playing"]|false,ready=d["media_ready"]|true;
            mediaChanged|=newTrack!=track||newArtist!=artist||newSource!=mediaSource||newBackend!=mediaBackend||count!=sources||newPlaying!=playing||ready!=mediaReady||newVolume!=volume;
            track=newTrack;artist=newArtist;mediaSource=newSource;mediaBackend=newBackend;sources=count;playing=newPlaying;mediaReady=ready;volume=newVolume;
            if (e.kind == Media)
                notify(d["result"] | "Command sent");
        } else { volume=-1; if(e.kind==Media) notify("Media unavailable"); }
        string newArt = ok ? string(d["artwork_id"] | "") : "";
        // Only allow a fixed hash path. Never follow a media provider's arbitrary URL.
        if (newArt.size()!=64 || newArt.find_first_not_of("0123456789abcdef")!=string::npos)
            newArt.clear();
        if (newArt!=artworkId) {
            artworkId=std::move(newArt);
            artwork.clear();
            artworkAt=now();
            mediaChanged=true;
        }
        hostAt = now() + (ok ? 1500 : 2500);
        changed |= mediaChanged || e.kind == Media;
    } else if(e.kind==Weather){
        weatherPending=false;
        if(cfg.background!=5||weatherRequestCity!=cfg.weatherCity)return;
        string place=d["place"]|"",condition=d["condition"]|"";
        int temp=d["temp_f"]|-999,bg=d["background"]|-1;
        bool valid=ok&&place.size()>0&&place.size()<72&&condition.size()>0&&condition.size()<18&&temp>=-150&&temp<=160&&bg>=0&&bg<=3;
        weatherReady=valid;weatherBackground=valid?bg:4;
        weatherLabel=valid?place+"  "+std::to_string(temp)+" F  "+condition:"Weather unavailable";
        weatherAt=now()+(valid?900000:60000);changed=true;
    } else if(e.kind==VoiceStatus){
        voiceChecking=false;
        bool ready=ok&&(d["voice_ready"]|false),wake=ok&&(d["wake_ready"]|false);
        changed|=ready!=voiceReady||wake!=wakeReady;
        voiceReady=ready;wakeReady=wake;voiceAt=now()+(ok?4000:2500);
    } else if (e.kind == Chime) {
        if(!ok)notify("Focus finished - PC chime unavailable");
    } else if (e.kind == Record) {
        if (recording) recordingReady=ok;
        if (!ok && recording)
            fail(e.status == 404 ? "Voice service not configured" : e.status == 0 ?
                "Voice PC link unavailable" : "Check Windows mic permissions / input");
    } else if (e.kind == Transcribe || e.kind == Wake) {
        if (e.kind == Wake) {
            wakePending = false;
            if (!ok || busy || !cfg.wake)
                return;
        }
        busy = false;
        string text = d["text"] | "";
        if (!ok || text.empty()) {
            if (e.kind == Transcribe)
                fail(e.status == 404 ? "Voice service not configured" : e.status == 0 ?
                    "Voice PC link unavailable" : !ok ? "Speech failed - check installed speech language" : "No speech detected - hold and speak");
            return;
        }
        ask(text, true);
        openChat = true;
    } else if (e.kind == Speak) {
        busy = false;
        if (ok)
            set(Mood::Idle);
        else
            fail("Speech playback unavailable");
    }
}
void Assistant::tick(bool wantHost) {
    Event event{};
    while (poll(event))
        handle(std::move(event));
    if (!notice.empty() && due(noticeEnd))
        notice.clear();
    if (wantHost && hostOnline && !artworkId.empty() && artwork.empty() &&
        !artworkPending && !mediaPending && due(artworkAt)
#ifdef ARDUINO
        && !busy
#endif
        ) {
        artworkRequested=artworkId;
        artworkPending=submit({Artwork,generation,pcBase(cfg)+"/media/artwork/"+artworkRequested,""});
    }
#if defined(_WIN32) || defined(ARDUINO)
    // Music and PC status are independent of the AI demo toggle.
    if (wantHost && !checking && !mediaPending && due(hostAt) && Device::linked()
#ifdef ARDUINO
        && Net::validPanelKey(cfg.panelKey) && Net::validPanelBase(cfg.host) && !busy
#endif
        )
        checking = submit({Status, generation, pcBase(cfg) + "/status", ""});
#endif
#ifdef _WIN32
    if(!cfg.demo&&cfg.voice&&!cfg.localVoice&&!busy&&!voiceChecking&&due(voiceAt)&&Device::linked())
        voiceChecking=submit({VoiceStatus,generation,voiceBase(cfg)+"/voice/status",""});
#endif
    // No weather lookup unless the user explicitly selected a city and live backdrop.
#if defined(_WIN32) || defined(ARDUINO)
    if(cfg.background==5&&!cfg.weatherCity.empty()&&!weatherPending&&due(weatherAt)&&Device::linked()&&!busy){
#ifdef _WIN32
        Device::startCompanion();
#endif
        JsonDocument req;req["city"]=cfg.weatherCity;string body;serializeJson(req,body);
        weatherRequestCity=cfg.weatherCity;
        weatherPending=submit({Weather,generation,pcBase(cfg)+"/weather/current",body});
        if(!weatherPending)weatherAt=now()+60000;
    }
#endif
    if (cfg.demo) {
#if !defined(_WIN32) && !defined(ARDUINO)
        cpu = 25 + now() / 1400 % 17;
        ram = 54 + now() / 3800 % 5;
        disk = 64;
#endif
        if (streaming && due(stepAt)) {
            auto& answer = chat().back().text;
            answer += demoReply.substr(answer.size(), 3);
            textChanged = true;
            stepAt = now() + 55;
            if (answer == demoReply) {
                streaming = false;
                set(Mood::Speaking);
                stepAt = now() + 1450;
            }
        } else if (busy && mood == Mood::Speaking && due(stepAt)) {
            busy = voiceChat = false;
            set(Mood::Idle);
        }
        return;
    }
    if (!busy && connected && !Device::linked()) {
        hostOnline = false;
        companion = "Disconnected";
        probe();
    }
    if (!busy && due(probeAt))
        probe();
#if !defined(_WIN32) && !defined(ARDUINO)
    if (!busy && wantHost && !checking && !mediaPending && due(hostAt) && Device::linked())
        checking = submit({Status, generation, pcBase(cfg) + "/status", ""});
#endif
    if (!busy && !wakePending && cfg.wake && cfg.voice && due(wakeAt) && Device::linked()
#ifdef _WIN32
        && !cfg.localVoice
#elif defined(ARDUINO)
        && hostOnline && wakeReady
#endif
        ) {
        JsonDocument wake;
        wake["phrase"] = cfg.wakeWord;
        string body;
        serializeJson(wake, body);
        wakePending = submit({Wake, generation, voiceBase(cfg) + "/voice/wake", body});
        wakeAt = now() + 2200;
    }
}




