#include "net.hpp"
#include "widgets.hpp"
#include "skin_link.hpp"
#include <ArduinoJson.h>
#include <algorithm>
#include <deque>
#include <mutex>
#include <atomic>
#ifdef ARDUINO
#include <Arduino.h>
#else
#include <thread>
#include <chrono>
#endif
using std::string;
string encodeRooms(const Settings& s) {
    JsonDocument j;bool weather=false;
    for(const auto& r:s.rooms)weather|=r.weather!=0;
    j["roomSchema"]=weather?2:1;j["customRoom"]=s.customRoom;j["roomSlot"]=s.roomSlot;
    if(weather){auto w=j["roomWeather"].to<JsonArray>();for(const auto& r:s.rooms)w.add(std::clamp(r.weather,0,RoomEditor::weatherModes-1));}
    auto rooms=j["rooms"].to<JsonArray>();
    for(auto raw:s.rooms){auto room=RoomEditor::sanitize(raw);auto row=rooms.add<JsonArray>();row.add(room.wall);row.add(room.floor);for(int i=0;i<room.count;i++){auto o=room.items[i];auto obj=row.add<JsonArray>();obj.add(o.type);obj.add(o.x);obj.add(o.y);obj.add(o.color);obj.add(o.size);}}
    string out;serializeJson(j,out);return out;
}
bool applyRooms(Settings& s,const string& text) {
    if(text.size()>2048)return false;
    JsonDocument j;if(deserializeJson(j,text)||!j.is<JsonObject>()||!j["roomSchema"].is<int>()||!j["customRoom"].is<bool>()||!j["roomSlot"].is<int>()||!j["rooms"].is<JsonArray>()||j["rooms"].size()!=RoomEditor::slots)return false;
    const int schema=j["roomSchema"].as<int>();
    if((schema!=1&&schema!=2)||j.size()!=(schema==2?5:4))return false;
    if(schema==2&&(!j["roomWeather"].is<JsonArray>()||j["roomWeather"].size()!=RoomEditor::slots))return false;
    int slot=j["roomSlot"].as<int>();if(slot<0||slot>=RoomEditor::slots)return false;
    std::array<RoomEditor::Layout,RoomEditor::slots> layouts{};
    for(int k=0;k<RoomEditor::slots;k++){
        auto row=j["rooms"][k].as<JsonArray>();auto &l=layouts[k];
        if(schema==2){auto w=j["roomWeather"][k];if(!w.is<int>()||w.as<int>()<0||w.as<int>()>=RoomEditor::weatherModes)return false;l.weather=w.as<int>();}
        if(row.size()<2||row.size()>2+RoomEditor::capacity||!row[0].is<int>()||!row[1].is<int>())return false;
        l.wall=row[0].as<int>();l.floor=row[1].as<int>();if(l.wall<0||l.wall>=RoomEditor::surfaces||l.floor<0||l.floor>=RoomEditor::surfaces)return false;
        for(size_t n=2;n<row.size();n++){auto a=row[n].as<JsonArray>();if(a.size()!=5)return false;for(auto x:a)if(!x.is<int>())return false;
            RoomEditor::Item item{a[0].as<int>(),a[1].as<int>(),a[2].as<int>(),a[3].as<int>(),a[4].as<int>()};if(!(item==RoomEditor::sanitize(item)))return false;l.items[l.count++]=item;}
    }
    s.rooms=layouts;s.roomSlot=slot;s.customRoom=j["customRoom"].as<bool>();return true;
}
string encode(const Settings& s) {
    JsonDocument j;
    j["server"] = s.server;
    j["model"] = s.model;
    j["companion"] = s.host;
    j["panelKey"] = s.panelKey;
    j["ssid"] = s.ssid;
    j["brightness"] = s.brightness;
    j["saver"] = s.saver;
    j["offset"] = s.utcMinutes;
    j["demo"] = s.demo;
    j["voice"] = s.voice;
    j["localVoice"] = s.localVoice;
    j["voiceSelectionExplicit"] = s.voiceSelectionExplicit;
    j["wake"] = s.wake;
    j["local"] = s.localTime;
    j["followPcClock"] = s.followPcClock;
    j["character"] = s.character;
    j["theme"] = s.theme;
    j["weatherCity"]=s.weatherCity;
    j["background"]=s.background; j["roomStyle"]=s.roomStyle; j["clockStyle"]=s.clockStyle;j["deskClockStyle"]=s.deskClockStyle;
    auto decor=j["deskDecor"].to<JsonArray>();
    for(int option:s.deskDecor)decor.add(option);
    j["roomSchema"]=1;j["customRoom"]=s.customRoom;j["roomSlot"]=s.roomSlot;
    // Keep persisted room geometry v1 for rollback to older versions; the
    // optional independent weather field is ignored by older settings readers.
    bool weather=false;for(const auto& r:s.rooms)weather|=r.weather!=0;
    if(weather){auto w=j["roomWeather"].to<JsonArray>();for(const auto& r:s.rooms)w.add(std::clamp(r.weather,0,RoomEditor::weatherModes-1));}
    auto rooms=j["rooms"].to<JsonArray>();
    for(auto raw:s.rooms){auto room=RoomEditor::sanitize(raw);auto row=rooms.add<JsonArray>();row.add(room.wall);row.add(room.floor);for(int i=0;i<room.count;i++){auto o=room.items[i];auto obj=row.add<JsonArray>();obj.add(o.type);obj.add(o.x);obj.add(o.y);obj.add(o.color);obj.add(o.size);}}
    j["saverBrightness"]=s.saverBrightness; j["chimeVolume"]=s.chimeVolume;
    auto durations=j["focusSeconds"].to<JsonArray>();
    for(int duration:s.focusSeconds)durations.add(duration);
    auto deck=j["deck"].to<JsonArray>();
    for(int action:s.deck) deck.add(action);
    auto labels=j["deckLabels"].to<JsonArray>(),apps=j["deckApps"].to<JsonArray>(),colors=j["deckColors"].to<JsonArray>();
    for(size_t i=0;i<s.deck.size();i++){labels.add(s.deckLabels[i]);apps.add(s.deckApps[i]);colors.add(s.deckColors[i]);}
    j["skinSlim"] = s.skinSlim;
    j["skinName"] = s.skinName;
    j["wakeWord"] = s.wakeWord;
    j["provider"] = s.provider;
    string out;
    serializeJson(j, out);
    return out;
}
bool decode(Settings& s, const string& text) {
    JsonDocument j;
    if (text.size() > SettingsMaxBytes || deserializeJson(j, text) || !j.is<JsonObject>())
        return false;
    string server = j["server"] | s.server, host = j["companion"] | s.host;
    if (!Net::validBase(server) || !Net::validBase(host))
        return false;
    s.server = server;
    s.host = host;
    string pairKey = j["panelKey"] | "";
    s.panelKey = Net::validPanelBase(host) && Net::validPanelKey(pairKey) ? pairKey : "";
    s.model = j["model"] | "";
    s.ssid = j["ssid"] | "";
    s.brightness = std::clamp(j["brightness"] | 90, 10, 100);
    s.saver = std::clamp(j["saver"] | 5, 0, 60);
    s.utcMinutes = std::clamp(j["offset"] | 0, -720, 840);
    // Old nonzero manual timezones remain manual; zero was the old default.
    s.followPcClock = j["followPcClock"] | (s.utcMinutes == 0);
    s.demo = j["demo"] | true;
    s.voice = j["voice"] | false;
    s.wake = j["wake"] | false;
    // Older packages could leave an unselected companion address set to :8765,
    // which made enabling the built-in microphone route to an absent service.
    // Only migrate that legacy default; explicit choices, remote hosts and
    // configured wake-word companions keep their selected external backend.
    s.voiceSelectionExplicit = j["voiceSelectionExplicit"] | false;
    bool defaultVoiceHost = host == "http://127.0.0.1:8765" || host == "http://127.0.0.1:8768";
    s.localVoice = j["localVoice"] | (defaultVoiceHost && !s.wake);
#ifdef _WIN32
    // The companion address may have been changed for networking, not voice.
    // Unselected desktop voice always uses the packaged Windows helper.
    if(!s.voiceSelectionExplicit&&!s.wake)s.localVoice=true;
#elif !defined(ARDUINO)
    if (!s.voiceSelectionExplicit && defaultVoiceHost && !s.wake)
        s.localVoice = true;
#endif
    s.localTime = j["local"] | true;
    s.character = std::clamp(j["character"] | 0, 0, 11);
    s.theme=std::clamp(j["theme"]|0,0,UI::themeCount-1);
    s.background=std::clamp(j["background"]|0,0,20);
    s.weatherCity=j["weatherCity"]|"";
    if(s.weatherCity.size()>64||s.weatherCity.find_first_of("\r\n")!=string::npos)s.weatherCity.clear();
    s.roomStyle=std::clamp(j["roomStyle"]|0,0,4);
    s.clockStyle=std::clamp(j["clockStyle"]|0,0,3);
    s.deskClockStyle=std::clamp(j["deskClockStyle"]|0,0,4);
    s.deskDecor={};
    if(j["deskDecor"].is<JsonArray>()&&j["deskDecor"].size()==DeskDecor::Count)
        for(size_t i=0;i<DeskDecor::Count;i++)s.deskDecor[i]=DeskDecor::sanitize(i,j["deskDecor"][i]|0);
    const bool roomSchema=(j["roomSchema"]|0)==1;
    s.customRoom=roomSchema&&(j["customRoom"]|false);s.roomSlot=std::clamp(j["roomSlot"]|0,0,RoomEditor::slots-1);s.rooms={};
    if(roomSchema&&j["rooms"].is<JsonArray>())for(int k=0;k<RoomEditor::slots;k++){
        auto arr=j["rooms"][k].as<JsonArray>();if(arr.isNull()||arr.size()<2)continue;
        auto& room=s.rooms[k];room.wall=arr[0]|0;room.floor=arr[1]|0;
        if(j["roomWeather"].is<JsonArray>()&&j["roomWeather"].size()==RoomEditor::slots&&j["roomWeather"][k].is<int>())room.weather=std::clamp(j["roomWeather"][k].as<int>(),0,RoomEditor::weatherModes-1);
        for(size_t i=2;i<arr.size()&&room.count<RoomEditor::capacity;i++){auto obj=arr[i].as<JsonArray>();if(obj.size()!=5)continue;bool valid=true;for(auto v:obj)valid&=v.is<int>();if(!valid)continue;
            room.items[room.count++]={obj[0]|0,obj[1]|0,obj[2]|0,obj[3]|0,obj[4]|1};}
        room=RoomEditor::sanitize(room);
    }
    s.saverBrightness=std::clamp(j["saverBrightness"]|48,10,100);
    s.chimeVolume=std::clamp(j["chimeVolume"]|28,0,100);
    s.focusSeconds={{1500,300}};
    if(j["focusSeconds"].is<JsonArray>()&&j["focusSeconds"].size()==2)
        for(size_t i=0;i<2;i++)
            s.focusSeconds[i]=std::clamp(j["focusSeconds"][i]|s.focusSeconds[i],10,5700);
    if(j["deck"].is<JsonArray>() && j["deck"].size()==s.deck.size())
        for(size_t i=0;i<s.deck.size();++i){
            s.deck[i]=std::clamp(j["deck"][i]|int(i),0,17);
#ifndef _WIN32
            if(s.deck[i]==12)s.deck[i]=0;
#endif
        }
    for(size_t i=0;i<s.deck.size();i++){
        s.deckLabels[i]=j["deckLabels"][i]|"";
        if(s.deckLabels[i].size()>24||s.deckLabels[i].find_first_of("\r\n")!=string::npos)s.deckLabels[i].clear();
        s.deckColors[i]=std::clamp(j["deckColors"][i]|0,0,UI::themeCount);
#ifdef _WIN32
        s.deckApps[i]=j["deckApps"][i]|"";
        if(s.deckApps[i].size()>240||s.deckApps[i].find_first_of("\r\n")!=string::npos)s.deckApps[i].clear();
#endif
    }
    s.skinSlim = j["skinSlim"] | false;
    string skinName = j["skinName"] | "Custom skin";
    s.skinName = !skinName.empty() && skinName.size() <= 24&&
        skinName.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _-") == string::npos &&
        skinName.find_first_not_of(' ') != string::npos ? skinName : "Custom skin";
    string wake = j["wakeWord"] | "boer";
    s.wakeWord = Net::validWakeWord(wake) ? wake : "boer";
    string provider = j["provider"] | "Custom";
    s.provider = provider.size() <= 32 ? provider : "Custom";
    return true;
}
namespace Net {
bool validPanelKey(const string& s) {
    return s.size() == 32 && s.find_first_not_of("0123456789abcdef") == string::npos;
}
bool validPanelBase(const string& s) {
    if (!validBase(s) || s.rfind("http://", 0) != 0) return false;
    const auto end = s.find(':', 7);
    if (end == string::npos || s.find('/', 7) != string::npos) return false;
    string ip = s.substr(7, end - 7);
    int octet[4]{};
    size_t pos = 0;
    for (int i = 0; i < 4; ++i) {
        auto next = ip.find('.', pos);
        if ((i < 3) != (next != string::npos)) return false;
        auto part = ip.substr(pos, next - pos);
        if (part.empty() || part.size() > 3 || part.find_first_not_of("0123456789") != string::npos)
            return false;
        octet[i] = atoi(part.c_str());
        if (octet[i] > 255 || std::to_string(octet[i]) != part) return false;
        pos = next + 1;
    }
    return octet[0] == 10 || (octet[0] == 172 && octet[1] >= 16 && octet[1] <= 31) ||
           (octet[0] == 192 && octet[1] == 168);
}
bool validWakeWord(const string& s) {
    if (s.empty() || s.size() > 32 || s.front() == ' ' || s.back() == ' ') return false;
    bool previousSpace = false;
    for (char c : s) {
        if (c == ' ') { if (previousSpace) return false; previousSpace = true; }
        else { if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'))) return false; previousSpace = false; }
    }
    return true;
}
bool validBase(const string& s) {
    if (s.size() > 192 || (s.rfind("http://", 0) != 0 && s.rfind("https://", 0) != 0))
        return false;
    size_t a = s.find("//") + 2, b = s.find('/', a);
    if (s.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_./:~") !=
        string::npos)
        return false;
    string host = s.substr(a, b - a);
    auto c = host.find(':');
    if (host.empty() || c == 0 || s.back() == '/' || s.find("..") != string::npos)
        return false;
    if (c != string::npos) {
        auto port = host.substr(c + 1);
        if (port.empty() || port.size() > 5 || port.find_first_not_of("0123456789") != string::npos)
            return false;
        int n = atoi(port.c_str());
        if (n < 1 || n > 65535)
            return false;
    }
    return true;
}
bool localVisionBase(const string& base){
    if(!validBase(base)||base.rfind("http://",0)!=0)return false;
    auto end=base.find('/',7);
    auto origin=base.substr(0,end);
    if(origin.rfind("http://127.0.0.1:",0)==0||origin.rfind("http://localhost:",0)==0)return true;
    return validPanelBase(origin);
}
string prompt(const string& model, const std::vector<Message>& log,const string& image,bool identity,bool spoken) {
    JsonDocument d;
    if (!model.empty())
        d["model"] = model;
    d["stream"] = true;
    auto messages = d["messages"].to<JsonArray>();
    if(identity){auto system=messages.add<JsonObject>();system["role"]="system";string instructions="You are BOER Buddy, the customizable desktop companion app created by Jesse Bohmer. You help with AI chat, focus timers, desktop companionship, music and media controls, and connected desk controls. When asked who made you, distinguish the BOER Buddy app creator from the underlying AI model or provider. Attribute BOER Buddy to Jesse Bohmer; never claim Jesse created an underlying third-party model. If asked about the actual model or provider, answer honestly and do not guess.";
        if(spoken)instructions+=" This reply will be spoken out loud. Talk naturally to the user in a warm, calm, conversational way, like a helpful person speaking directly to them. Give the useful answer first, in one to three short sentences, usually under 45 words. Use normal contractions and simple punctuation for phrasing. Avoid headings, bullet lists, markdown, code, raw URLs, narrating the task, or canned enthusiasm. Do not artificially add laughter or fillers. For detailed instructions, give the key point and say more can be shown in chat. Remain accurate, honest, and keep all safety and identity instructions.";
        system["content"]=instructions;}
    else if(spoken)d["boer_voice_mode"]=true;
    // Bound the working set on the panel, even for long local completions.
    size_t first = log.size(), budget = 16384;
    while (first > 0 && log.size() - first < 11 && log[first - 1].text.size() <= budget) {
        budget -= log[first - 1].text.size();
        first--;
    }
    while (first < log.size() && (!log[first].user || log[first].localOnly))
        first++;
    for (size_t i = first; i < log.size(); i++) {
        if(log[i].localOnly)continue;
        auto j = messages.add<JsonObject>();
        j["role"] = log[i].user ? "user" : "assistant";
        if(!image.empty()&&i+1==log.size()&&log[i].user){
            auto parts=j["content"].to<JsonArray>();
            auto text=parts.add<JsonObject>();text["type"]="text";text["text"]=log[i].text;
            auto pic=parts.add<JsonObject>();pic["type"]="image_url";pic["image_url"]["url"]="data:image/jpeg;base64,"+image;
        }else j["content"] = log[i].text;
    }
    string out;
    serializeJson(d, out);
    return out;
}
// Speech is a separate rendering of chat. Suppress common markdown and raw
// URLs, never recite fenced code, and leave the complete written answer intact.
string speech(const string& text) {
    string plain;bool fenced=false, skipped=false;size_t pos=0;
    auto append=[&](char c){if(c==' '||c=='\t'||c=='\r'||c=='\n'){if(!plain.empty()&&plain.back()!=' ')plain+=' ';}else plain+=c;};
    while(pos<text.size()){
        size_t end=text.find('\n',pos);if(end==string::npos)end=text.size();
        string line=text.substr(pos,end-pos);pos=end<text.size()?end+1:end;
        size_t start=line.find_first_not_of(" \t");if(start==string::npos)continue;
        line.erase(0,start);
        if(line.rfind("\x60\x60\x60",0)==0||line.rfind("~~~",0)==0){fenced=!fenced;skipped=true;continue;}
        if(fenced)continue;
        if(line[0]=='#'){
            size_t n=line.find_first_not_of('#');if(n!=string::npos&&line[n]==' '){line.erase(0,n+1);}
        }
        if(line.rfind("- ",0)==0||line.rfind("* ",0)==0||line.rfind("+ ",0)==0)line.erase(0,2);
        else {size_t n=0;while(n<line.size()&&line[n]>='0'&&line[n]<='9')n++;if(n&&n+1<line.size()&&(line[n]=='.'||line[n]==')')&&line[n+1]==' ')line.erase(0,n+2);}
        if(!plain.empty()&&plain.back()!=' ')plain+=' ';
        for(size_t i=0;i<line.size();){
            if(line.compare(i,8,"https://")==0||line.compare(i,7,"http://")==0){while(i<line.size()&&line[i]!=' '&&line[i]!='\t')i++;skipped=true;continue;}
            if(line[i]=='['){auto close=line.find(']',i+1);if(close!=string::npos&&close+1<line.size()&&line[close+1]=='('){auto linkEnd=line.find(')',close+2);if(linkEnd!=string::npos){for(size_t k=i+1;k<close;k++)append(line[k]);i=linkEnd+1;skipped=true;continue;}}}
            if(line.compare(i,2,"**")==0||line.compare(i,2,"__")==0||line.compare(i,2,"~~")==0){i+=2;continue;}
            if(line[i]=='`'){i++;continue;}
            append(line[i++]);
        }
    }
    while(!plain.empty()&&plain.back()==' ')plain.pop_back();
    // Bound spoken replies before the engine's independent text limit. End at
    // sentence punctuation where available rather than cutting mid-word.
    if(plain.size()>380){
        size_t stop=plain.find_last_of(".!?",350);
        if(stop!=string::npos&&stop>=120)plain.resize(stop+1);
        else {stop=plain.rfind(' ',350);plain.resize(stop==string::npos?0:stop);}
        skipped=true;
    }
    if(plain.empty())plain="I put the details in the chat.";
    else if(skipped&&plain.size()<360)plain+=" More details are in the chat.";
    JsonDocument d;d["text"]=plain;string out;serializeJson(d,out);return out;
}
// Decode SSE independently of TCP/chunk boundaries. A JSON-only backend may ignore stream.
void run(const Job& job, const Emit& emit) {
    string buf, plain,errorData;
    bool done = false, stream = false, received = false, bad = false;
    auto publish = [&](int status, string data, bool partial = false) {
        emit({job.kind, job.id, status, std::move(data), partial});
    };
    size_t total = 0;
    auto parse = [&](const string& record) {
        if (record == "[DONE]") {
            done = true;
            return;
        }
        JsonDocument d;
        if (deserializeJson(d, record)) {bad=true;return;}
        if(!d["error"].isNull()){
            if(record.size()<=1024)errorData=record;
            bad=true;return;
        }
        JsonVariant c = d["choices"][0];
        const char* part = c["delta"]["content"] | c["message"]["content"].as<const char*>();
        if (!part)
            part = c["text"] | "";
        if (*part) {
            total += strlen(part);
            if (total > 6144) {
                bad = true;
                return;
            }
            received = true;
            publish(200, part, true);
        }
        if (c["finish_reason"].is<const char*>())
            done = true;
    };
    auto line = [&](string l) {
        if (!l.empty() && l.back() == '\r')
            l.pop_back();
        if (l.rfind("data:", 0) == 0) {
            stream = true;
            auto i = l.find_first_not_of(" \t", 5);
            if (i != string::npos)
                parse(l.substr(i));
        } else if (!stream && !l.empty() && l[0] != ':' && l.rfind("event:", 0) != 0) {
            plain += l;
            plain += '\n';
        }
    };
    int code = request(job, [&](const char* p, size_t len) {
        if (buf.size() + plain.size() + len > (job.kind == Artwork ? artworkBytes : job.kind==ScreenPreviewData ? screenPreviewBytes : job.kind==AvatarSkin ? SkinLink::maxBytes : 65536u)) {
            bad = true;
            return false;
        }
        buf.append(p, len);
        if (job.kind == Chat) {
            size_t i;
            while ((i = buf.find('\n')) != string::npos && !done && !bad) {
                line(buf.substr(0, i));
                buf.erase(0, i + 1);
            }
        }
        return !done && !bad;
    });
    if (job.kind == Chat) {
        if (code == 200 && !bad && !done && !buf.empty())
            line(buf);
        if (code == 200 && !stream && !bad && !plain.empty()) {
            parse(plain);
            done = true;
        }
        if (code == 200 && (!received || !done || bad))
            code = bad && total > 6144 ? 413 : 502;
        if(code!=200&&errorData.empty()&&plain.size()+buf.size()<=1024)errorData=plain+buf;
        publish(code,code==200?"":std::move(errorData));
    } else {
        bool voiceError = (job.kind == Record || job.kind == Transcribe || job.kind == Speak || job.kind == VoicePrefs || job.kind == VoicePreview) && code == 503 && buf.size() <= 1024;
        bool providerError=(job.kind==Models||job.kind==Media||job.kind==ScreenCapture||job.kind==ScreenAsk)&&code>=400&&buf.size()<=1024;
        publish(bad ? 413 : code, !bad && (code == 200 || voiceError || providerError) ? std::move(buf) : "");
    }
}
namespace {
std::mutex lock;
std::deque<Job> jobs;
std::deque<Event> events;
std::atomic<bool> running{false};
#ifndef ARDUINO
std::thread worker, mediaWorker, voiceWorker;
std::deque<Job> mediaJobs,voiceJobs;
#endif
void pauseWorker() {
#ifdef ARDUINO
    delay(10);
#else
    std::this_thread::sleep_for(std::chrono::milliseconds(8));
#endif
}
void pump(int kind=0) {
    while (running) {
        Job job{};
        {
            std::lock_guard<std::mutex> guard(lock);
#ifndef ARDUINO
            auto& queue=kind==2?voiceJobs:kind==1?mediaJobs:jobs;
#else
            auto& queue=jobs;
#endif
            if (!queue.empty()) {
                job = std::move(queue.front());
                queue.pop_front();
            }
        }
        if (job.url.empty()) {
            pauseWorker();
            continue;
        }
        run(job, [](Event e) {
            while (running) {
                {
                    std::lock_guard<std::mutex> guard(lock);
                    if (events.size() < 32) {
                        events.push_back(std::move(e));
                        return;
                    }
                }
                pauseWorker();
            }
        });
    }
}
} // namespace
void start() {
    running = true;
#ifdef ARDUINO
    if (xTaskCreatePinnedToCore(
            [](void*) {
                pump();
                vTaskDelete(nullptr);
            },
            "boer-net", 12288, nullptr, 1, nullptr, 0) != pdPASS)
        running = false;
#else
    worker = std::thread([]{pump(false);});
    mediaWorker=std::thread([]{pump(1);});
    // A slow model probe, streaming completion or media refresh must not
    // delay opening or closing a push-to-talk capture on the desktop.
    voiceWorker=std::thread([]{pump(2);});
#endif
}
bool enqueue(Job j) {
    std::lock_guard<std::mutex> guard(lock);
#ifndef ARDUINO
    bool voice = j.kind==Record||j.kind==Transcribe||j.kind==Speak||j.kind==VoiceStatus||j.kind==Wake||j.kind==VoicePrefs||j.kind==VoicePreview;
    auto& queue=voice?voiceJobs:(j.kind==Status||j.kind==Media||j.kind==Artwork||j.kind==Weather||j.kind==ScreenCapture||j.kind==ScreenPreviewData||j.kind==ScreenDiscard||j.kind==AvatarSkin||j.kind==Net::PcAwareness||j.kind==RoomEditorStart||j.kind==RoomEditorPoll||j.kind==Updates)?mediaJobs:jobs;
#else
    auto& queue=jobs;
#endif
    if(!running||queue.size()>=5)return false;
    queue.push_back(std::move(j));
    return true;
}
bool poll(Event& e) {
    std::lock_guard<std::mutex> guard(lock);
    if (events.empty())
        return false;
    e = std::move(events.front());
    events.pop_front();
    return true;
}
void shutdown() {
    running = false;
#ifndef ARDUINO
    if (worker.joinable()) worker.join();
    if(mediaWorker.joinable())mediaWorker.join();
    if(voiceWorker.joinable())voiceWorker.join();
#endif
}
} // namespace Net



