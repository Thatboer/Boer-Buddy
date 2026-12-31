#pragma once
#include "assistant.hpp"
#include "pc_awareness.hpp"

// Exercises real saved-settings compatibility and asynchronous voice state
// without needing a physical microphone or an external speech service.
template<typename Check>
void voiceStateChecks(Check check) {
    Settings old, explicitVoice, externalVoice, customWake;
    check(decode(old,R"({"voice":true,"localVoice":false,"companion":"http://127.0.0.1:8765"})")
        && old.voice && old.localVoice,"old default external voice migrates to Windows mic");
    check(decode(explicitVoice,R"({"voice":true,"localVoice":false,"voiceSelectionExplicit":true,"companion":"http://127.0.0.1:8765"})")
        && !explicitVoice.localVoice && explicitVoice.voiceSelectionExplicit,"explicit external voice is preserved");
    Settings again;
    check(decode(again,encode(explicitVoice))&&!again.localVoice&&again.voiceSelectionExplicit,"explicit voice selection persists");
    check(decode(externalVoice,R"({"voice":true,"localVoice":false,"companion":"http://192.168.1.10:8765"})")
        && !externalVoice.localVoice,"paired external voice stays external");
    check(decode(customWake,R"({"voice":true,"wake":true,"localVoice":false,"companion":"http://127.0.0.1:8765"})")
        && !customWake.localVoice&&customWake.wake,"custom wake companion stays external");

    Assistant voice;
    voice.generation=1000;
    voice.cfg.demo=false;
    voice.cfg.voice=true;
    voice.recording=voice.busy=true;
    // Simulate releasing while the helper is still opening the microphone.
    voice.release();
    check(voice.releasePending&&!voice.recording&&voice.busy,"release waits for capture acknowledgement");
    voice.handle({Net::Record,1000,503,R"({"error":"Check microphone privacy and default input; retry"})",false});
    check(!voice.releasePending&&!voice.recordingReady&&!voice.busy&&voice.notice=="Check microphone privacy and default input; retry",
        "failed capture after release reports actual diagnostic and unlocks");
    voice.handle({Net::VoiceStatus,1000,200,R"({"voice_ready":false,"voice_error":"Install a Windows speech language"})",false});
    check(!voice.voiceReady&&voice.voiceIssue=="Install a Windows speech language","voice status carries actionable speech readiness");
    voice.handle({Net::VoiceStatus,1000,200,R"({"voice_ready":true,"voice_error":""})",false});
    check(voice.voiceReady&&voice.voiceIssue.empty(),"successful readiness clears prior diagnostic");

    // A cold helper can be several seconds late. Releasing before readiness
    // must never create a recording, even if a successful GET arrives later.
    Assistant cold;
    cold.generation=1001; cold.cfg.demo=false; cold.cfg.voice=true;
    cold.recording=cold.busy=cold.waitingMic=true;
    cold.voiceStartDeadline=lv_tick_get()+20000;
    cold.handle({Net::VoiceStatus,1001,0,"",false});
    check(cold.waitingMic&&cold.recording&&cold.busy&&!cold.recordingReady,"cold helper waits for readiness, does not record");
    cold.release();
    check(!cold.waitingMic&&!cold.recording&&!cold.busy&&!cold.releasePending,"release before helper readiness cancels hold");
    cold.handle({Net::VoiceStatus,1001,200,R"({"voice_ready":true,"voice_backend":"windows"})",false});
    check(!cold.recording&&!cold.busy&&!cold.releasePending,"late helper cannot acquire released mic");
    Assistant prefs;
    prefs.generation=1002;prefs.voicePrefsPending=true;prefs.voicePrefAction=0;
    prefs.handle({Net::VoicePrefs,1002,200,R"({"supported":true,"selected":"pocket_anna","voices":[{"id":"pocket_alba","ready":true},{"id":"pocket_anna","ready":true},{"id":"unknown_path","ready":true}]})",false});
    check(prefs.voicePrefsReady&&!prefs.voicePrefsPending&&prefs.voiceChoiceMask==3&&prefs.voiceSelected==1,"voice catalog admits only known supported choices");
    prefs.voicePrefsPending=true;prefs.voicePrefAction=2;
    prefs.handle({Net::VoicePreview,1002,200,R"({"supported":true,"selected":"pocket_anna","voices":[{"id":"pocket_anna","ready":true}],"previewed":"pocket_george"})",false});
    check(prefs.voiceSelected==1&&prefs.voicePrefsNote.find("unchanged")!=std::string::npos,"preview does not change selected voice");
    prefs.voicePrefsPending=true;prefs.voicePrefAction=1;
    prefs.handle({Net::VoicePrefs,1002,503,R"({"error":"Audio is busy"})",false});
    check(prefs.voiceSelected==1&&prefs.voicePrefsNote=="Audio is busy","rejected choice preserves existing voice");
    // App creator replies are local, consistent, and cost no provider tokens.
    for(const auto* provider:{"ChatGPT","Gemini","Claude","Custom","PC relay"}){
        Assistant identity;
        identity.cfg.demo=false; identity.cfg.provider=provider;
        identity.ask("Who made you?");
        check(identity.chat().size()==2&&!identity.busy&&identity.chat().back().text.find("Jesse Bohmer")!=std::string::npos,
              "creator attribution independent of provider and credentials");
        identity.ask("What are you meant for?");
        check(identity.chat().size()==4&&identity.chat().back().text.find("focus timers")!=std::string::npos,"purpose answer");
    }
    Assistant voiceIdentity;
    voiceIdentity.cfg.demo=true;voiceIdentity.ask("Who made you?",true);
    check(voiceIdentity.chat().back().text.find("Jesse Bohmer built me.")!=std::string::npos&&voiceIdentity.chat().back().text.size()<150,"short conversational spoken creator reply");
    // Local questions must never go to the cloud, including later chat history.
    check(::PcAwareness::intent("What am I listening to now?")=="media","natural media question");
    check(::PcAwareness::intent("What game am I playing?")=="game","natural game question");
    check(::PcAwareness::intent("What applications do I have open?")=="apps","natural app question");
    check(::PcAwareness::intent("What am I doing right now?")=="overview","natural PC overview");
    check(::PcAwareness::intent("How much RAM am I using?")=="system","natural system question");
    check(::PcAwareness::intent("What song should I listen to?").empty(),"recommendations remain AI questions");
    check(::PcAwareness::intent("What’s open?")=="apps","smart apostrophe app intent");
    check(::PcAwareness::intent("Who sings this song?")=="media","current song artist intent");
    check(::PcAwareness::intent("Is Spotify open?")=="apps","named app availability");
    check(::PcAwareness::intent("Am I playing a game?")=="game","current gameplay intent");
    check(::PcAwareness::intent("What app is this?")=="foreground","current app intent");
    check(::PcAwareness::intent("What’s on my screen?")=="screen","visual query enters review");
    check(::PcAwareness::intent("What is my screen resolution?")=="displays","monitor facts without pixels");
    check(::PcAwareness::intent("What game has the best story?").empty(),"game advice is not a PC fact");
    check(::PcAwareness::intent("How do I share my screen?").empty(),"screen advice remains ordinary chat");
    check(::PcAwareness::intent("Turn off my screen").empty(),"screen controls are not visual requests");
    Assistant screen;screen.cfg.provider="ChatGPT";screen.cfg.demo=false;
    screen.ask("What’s on my screen?");
    check(screen.chat().size()==2&&screen.chat().back().localOnly&&!screen.screenPending&&!screen.busy,
          "visual ask does not capture or send to cloud");
    check(Net::prompt("test",screen.chat()).find("my screen")==std::string::npos,
          "review guidance and visual question are excluded from AI history");

    Assistant facts;facts.cfg.demo=false;facts.cfg.provider="ChatGPT";facts.pcIntent="media";
    facts.pcAskPending=facts.busy=true;facts.chat().push_back({true,"What am I listening to?",true});
    facts.chat().push_back({false,"",true});
    facts.handle({Net::PcAwareness,0,200,R"({"answer":"Currently playing: Private track."})",false});
    check(!facts.busy&&facts.chat().back().text=="Currently playing: Private track.","PC response correctly renders locally");
    facts.chat().push_back({true,"Hello"});
    auto request=Net::prompt("test",facts.chat());
    check(request.find("Private track")==std::string::npos&&request.find("listening")==std::string::npos&&request.find("Hello")!=std::string::npos,"local PC facts never forwarded in conversation history");
    facts.pcIntent="apps";facts.pcAskPending=facts.busy=true;facts.chat().push_back({true,"What apps are open?",true});
    facts.chat().push_back({false,"",true});
    facts.handle({Net::PcAwareness,0,404,"",false});
    check(!facts.busy&&facts.chat().back().text.find("older version")!=std::string::npos,"old helper provides actionable error");
    Assistant model;
    model.cfg.demo=false; model.cfg.provider="Gemini"; model.ask("Who made your AI model?");
    check(model.chat().empty(),"provider-specific identity questions remain distinct");
    Assistant ai;
    ai.cfg.demo=false;ai.cfg.provider="Gemini";
    ai.handle({Net::Models,0,200,R"({"boer_connection_id":"gem-tag","data":[{"id":"gemini-example","display_name":"Gemini"}]})",false});
    check(ai.connected&&ai.accountTag=="gem-tag"&&ai.cfg.model=="gemini-example","provider native account-bound catalog");
    ai.chats={{{true,"old private chat"}}};
    ai.handle({Net::Models,0,200,R"({"boer_connection_id":"new-tag","data":[{"id":"gemini-example"}]})",false});
    check(ai.accountChanged&&ai.chat().empty()&&ai.accountTag=="new-tag","provider account change isolates conversation");
    ai.handle({Net::Models,0,403,R"({"error":{"message":"Gemini API key denied","code":"auth"}})",false});
    check(!ai.connected&&ai.status=="Gemini API key denied","provider-specific error");
    ai.cfg.provider="Claude";ai.handle({Net::Models,0,200,R"({"data":[{"id":"claude-test"}]})",false});
    check(!ai.connected,"missing provider account tag rejected");
    Assistant deck;
    deck.handle({Net::Status,0,200,R"({"deck_layout":{"configured":true,"revision":"deck-test","tiles":[{"action":12,"managed_app":true,"label":"Notes","color":3},{"action":1},{"action":2},{"action":3},{"action":4},{"action":5},{"action":6},{"action":7}]}})",false});
    check(deck.deckManaged&&deck.managedDeck[0]==12&&deck.managedApps[0]&&deck.managedLabels[0]=="Notes","PC manager syncs deck layout, not executable path");
    deck.handle({Net::Status,0,200,R"({"deck_layout":{"configured":false,"tiles":[]}})",false});
    check(!deck.deckManaged,"unconfigured PC deck falls back to local");
    Assistant music;
    music.handle({Net::Media,0,200,R"({"volume_kind":"spotify","app_volume":60,"result":"Command accepted"})",false});
    check(music.notice.empty()&&music.volumeKind=="spotify"&&music.volume==60,"music success stays quiet with provider-specific volume");
    music.handle({Net::Status,0,200,R"({"volume_kind":"spotify_unavailable","app_volume":null,"volume_error":"Connect Spotify in Integrations"})",false});
    check(music.volume==-1&&music.volumeKind=="spotify_unavailable"&&music.volumeError=="Connect Spotify in Integrations","no fallback when Spotify native volume unavailable");
    music.handle({Net::Status,0,200,R"({"volume_kind":"spotify","app_volume":0})",false});
    check(music.volume==0&&music.volumeKind=="spotify","native zero volume is valid");
    music.handle({Net::Media,0,200,R"({"result":"OBS streaming started"})",false});
    check(music.notice=="OBS streaming started","observable OBS result is retained");
    music.handle({Net::Media,0,200,R"({"result":"Player declined this control"})",false});
    check(music.notice=="Player declined this control","media rejection visible");
}
