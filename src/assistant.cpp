#include "assistant.hpp"
#include <ArduinoJson.h>
#include <algorithm>
#include <iterator>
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
string voiceDiagnostic(const JsonDocument& d, const char* key, const string& fallback) {
    string issue = d[key] | "";
    if(issue.empty() || issue.size()>80 || std::any_of(issue.begin(),issue.end(),[](unsigned char c){return c<32||c>126;})) return fallback;
    return issue;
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
    mediaSource.clear();mediaBackend.clear();volumeKind="unavailable";volumeError.clear();sources=0;volume=-1;mediaReady=cfg.demo;mediaPending=false;
    voiceReady=false;wakeReady=false;recordingReady=false;releasePending=false;voiceIssue="Checking microphone";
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
    busy = streaming = recording = voiceChat = recordingReady = releasePending = false;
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
        #ifdef _WIN32
        cfg.voice=true;cfg.localVoice=true;cfg.voiceSelectionExplicit=true;cfg.wake=false;Device::save(cfg);
#else
        notify("Enable voice in Settings > Voice & PC link");
        return;
#endif
    }
#ifdef _WIN32
    if (!cfg.demo && cfg.localVoice) {
        if (!Device::startCompanion()) {notify("PC link missing: extract the full ZIP");return;}
        // The actual start request performs the microphone check; don't block the first hold on a stale probe.
    }
#endif
#ifdef ARDUINO
    if (!cfg.demo && (!hostOnline || !voiceReady)) {
        hostAt=now(); notify(hostOnline ? voiceIssue : "Pair the PC and enable its microphone"); return;
    }
#endif
#ifdef _WIN32
    if(!cfg.demo&&!cfg.localVoice&&!voiceReady){voiceAt=now();notify(voiceIssue.empty() ? "Check external voice source in Settings" : voiceIssue);return;}
#endif
    if (!cfg.demo && !submit({Record, generation, voiceBase(cfg) + "/voice/start", "{}"})) {
        notify("Companion busy");
        return;
    }
    busy = recording = true;
    recordingReady=cfg.demo;
    releasePending=false;
    mood = Mood::Listening;
}
void Assistant::release() {
    if (!recording)
        return;
    recording = false;
    if (cfg.demo) {
        busy=false;
        ask("Help me focus", true);
        return;
    }
    // Release can precede the asynchronous capture acknowledgement. Never
    // process or lose that acknowledgement, and stop capture immediately
    // after it arrives rather than leaving the PC recording until its timer.
    releasePending=true;
    stopAt=now();
    stopDeadline=now()+15000;
    set(Mood::Processing);
    if(recordingReady)stopVoice();
}
void Assistant::stopVoice() {
    if(!releasePending||!recordingReady)return;
    if (submit({Transcribe, generation, voiceBase(cfg) + "/voice/stop", "{}"})) {
        releasePending=recordingReady=false;
        set(Mood::Processing);
    } else if(due(stopDeadline)) fail("Voice request failed; try again");
    else stopAt=now()+100;
}
void Assistant::media(const string& cmd,int level) {
    const char* allowed[]={"toggle","next","previous","louder","quieter","source","calculator","notepad",
                          "volume","obs_open","obs_start_stream","obs_stop_stream","obs_start_record","obs_stop_record"};
    if(std::find_if(std::begin(allowed),std::end(allowed),[&](const char* s){return cmd==s;})==std::end(allowed))return;
#if !defined(_WIN32) && !defined(ARDUINO)
    if (cfg.demo) {
        if(cmd=="calculator"||cmd=="notepad"||cmd.rfind("obs_",0)==0){notify("Requires Windows PC link");return;}
        if (cmd == "toggle")
            playing = !playing;
        if (cmd == "next" || cmd == "previous")
            song = (song + (cmd == "next" ? 1 : 2)) % 3;
        if(cmd=="volume")volume=std::clamp(level,0,100);
        if (cmd == "louder" || cmd == "quieter")
            volume = std::clamp((volume<0?50:volume) + (cmd == "louder" ? 5 : -5), 0, 100);
        track = tracks[song];
        changed = true;
        return;
    }
    #endif
    if(mediaPending){notify("Wait for the player");return;}
    if(!hostOnline){notify("Start the PC link first");return;}
    JsonDocument req;req["source"]=mediaSource;if(cmd=="volume")req["volume"]=std::clamp(level,0,100);string body;serializeJson(req,body);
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
    else if(e.status==503 && (e.kind==Record||e.kind==Transcribe||e.kind==Speak) && !e.data.empty())
        deserializeJson(d,e.data);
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
        bool newWake=ok && (d["wake_ready"]|false);
        string newIssue=voiceDiagnostic(d,"voice_error",newVoice?"":ok?"Check microphone permissions and speech language":"PC voice link offline");
#ifdef _WIN32
        // Desktop /voice/status checks the actual selected source independent
        // of media status (which can lag while player services are refreshing).
        newVoice=voiceReady;newWake=wakeReady;newIssue=voiceIssue;
#endif
        bool mediaChanged=before!=hostOnline || newVoice!=voiceReady || newWake!=wakeReady || newIssue!=voiceIssue;
        wakeReady=newWake;
        voiceReady=newVoice;voiceIssue=newIssue;
        if (ok) {
            cpu = std::clamp(d["cpu"] | 0, 0, 100);
            ram = std::clamp(d["memory"] | 0, 0, 100);
            disk = std::clamp(d["disk"] | 0, 0, 100);
            string newTrack=d["track"]|"System media",newArtist=d["artist"]|"",newSource=d["source"]|"",newBackend=d["backend"]|"PC media";
            int count=std::clamp(d["sources"]|0,0,100);
            int newVolume=d["app_volume"].is<int>()?std::clamp(d["app_volume"].as<int>(),-1,100):-1;
            bool newPlaying=d["playing"]|false,ready=d["media_ready"]|true;
            string newVolumeKind=d["volume_kind"]|"unavailable";
            if(newVolumeKind!="spotify"&&newVolumeKind!="spotify_unavailable"&&newVolumeKind!="windows_mixer"&&newVolumeKind!="vlc"&&newVolumeKind!="playerctl")newVolumeKind="unavailable";
            string newVolumeError=voiceDiagnostic(d,"volume_error","");
            mediaChanged|=newVolumeError!=volumeError||newTrack!=track||newArtist!=artist||newSource!=mediaSource||newBackend!=mediaBackend||count!=sources||newPlaying!=playing||ready!=mediaReady||newVolume!=volume||newVolumeKind!=volumeKind;
            track=newTrack;artist=newArtist;mediaSource=newSource;mediaBackend=newBackend;volumeKind=newVolumeKind;volumeError=newVolumeError;sources=count;playing=newPlaying;mediaReady=ready;volume=newVolume;
            if (e.kind == Media){
                string result=d["result"]|"";
                bool simple=result.empty()||result=="Command accepted"||result=="Command sent";
                if((result.rfind("App volume ",0)==0||result.rfind("Spotify volume ",0)==0||result.rfind("Volume ",0)==0)&&result.back()=='%')simple=true;
                if(!simple)notify(result);
            }
        } else { volume=-1; volumeKind="unavailable"; if(e.kind==Media) notify("Media unavailable"); }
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
        bool valid=ok&&place.size()>0&&place.size()<72&&condition.size()>0&&condition.size()<18&&temp>=-150&&temp<=160&&((bg>=0&&bg<=3)||bg==6);
        weatherReady=valid;weatherBackground=valid?bg:4;
        weatherLabel=valid?place+"  "+std::to_string(temp)+" F  "+condition:"Weather unavailable";
        weatherAt=now()+(valid?900000:60000);changed=true;
    } else if(e.kind==VoiceStatus){
        voiceChecking=false;
        bool ready=ok&&(d["voice_ready"]|false),wake=ok&&(d["wake_ready"]|false);
        string issue=voiceDiagnostic(d,"voice_error",ready?"":ok?"External voice service not configured":"Microphone helper unavailable");
#ifdef _WIN32
        if(cfg.localVoice){
            if(!ok)issue="Starting local PC voice; retry shortly";
            else if(string(d["voice_backend"]|(d["backend"]|""))!="windows"){
                ready=wake=false;issue="Update PC helper for Windows voice";
            }
        }
#endif
        changed|=ready!=voiceReady||wake!=wakeReady||issue!=voiceIssue;
        voiceReady=ready;wakeReady=wake;voiceIssue=issue;voiceAt=now()+(ok?4000:2500);
    } else if (e.kind == Chime) {
        if(!ok)notify("Focus finished - PC chime unavailable");
    } else if (e.kind == Record) {
        if(recording||releasePending){
            recordingReady=ok&&(d["recording"]|false);
            if(!recordingReady){
                voiceIssue=voiceDiagnostic(d,"error",e.status==404?"Voice service not configured":e.status==0?"Voice PC link unavailable":"Check microphone privacy and input");
                voiceReady=false;hostAt=voiceAt=now();
                fail(voiceIssue);
            }else if(releasePending)stopVoice();
        }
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
                fail(voiceDiagnostic(d,"error",e.status == 404 ? "Voice service not configured" : e.status == 0 ?
                    "Voice PC link unavailable" : !ok ? "Speech failed - check installed speech language" : "No speech detected - hold and speak"));
            return;
        }
        ask(text, true);
        openChat = true;
    } else if (e.kind == Speak) {
        busy = false;
        if (ok)
            set(Mood::Idle);
        else
            fail(voiceDiagnostic(d,"error","Speech playback unavailable"));
    }
}
void Assistant::tick(bool wantHost) {
    Event event{};
    while (poll(event))
        handle(std::move(event));
    if(releasePending&&recordingReady&&due(stopAt))stopVoice();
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
    if(!cfg.demo&&cfg.voice&&!busy&&!voiceChecking&&due(voiceAt)&&Device::linked()){
        if(cfg.localVoice&&!Device::startCompanion()){
            voiceIssue="PC helper missing; extract the full ZIP";voiceReady=false;changed=true;voiceAt=now()+4000;
        }else voiceChecking=submit({VoiceStatus,generation,voiceBase(cfg)+"/voice/status",""});
    }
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




