#pragma once
#include "net.hpp"
#include "scene.hpp"
#include "voice_catalog.hpp"
#include "clock_link.hpp"
#include "skin_link.hpp"
#include <string>
#include <vector>

struct Assistant {
    Settings cfg;
    std::vector<std::vector<Net::Message>> chats{{}};
    std::vector<std::string> models, modelNames;
    std::string accountTag;
    bool accountChanged = false;
    std::string modelLabel(const std::string& id) const;
    std::string status = "Offline", notice, companion = "Disconnected", track, artist, mediaSource, mediaBackend, volumeKind="unavailable",volumeError;
    std::string deckRevision;
    bool deckManaged=false;
    std::array<int,8> managedDeck{},managedColors{};
    std::array<std::string,8> managedLabels{};
    std::array<bool,8> managedApps{};
    bool screenPending=false;unsigned screenExpiry=0,screenRequestId=0x40000000u;
    std::string screenHandle,screenPreviewData,screenAnswer,screenIssue;
    std::string screenQuestionDraft,screenTarget="primary",screenCapturedTarget;
    bool openScreen=false;
    void screenCapture();void screenAsk(const std::string&);void screenDiscard();
    std::string voiceIssue="Checking microphone",sttEngine,ttsEngine,voicePackIssue;
    bool skinSyncPending=false;
    std::string skinSyncNote;
    void requestSkin();
    void openRoomEditor();
    bool updatesPending=false,updatesCancelQueued=false,updatesBusy=false,updatesVerify=false,updatesInstall=false;
    unsigned updatesId=0x50000000u;
    int updatesProgress=0;
    std::string updatesCurrent,updatesLatest,updatesNotes,updatesMessage,updatesPhase,updatesChannel="stable";
    void updateAction(const std::string& action="",const std::string& channel="stable");
    std::string roomSession,roomSnapshot,roomBase;
    bool roomPending=false;
    unsigned roomAt=0,roomDeadline=0,roomRequestId=0;
    bool voicePrefsReady=false,voicePrefsPending=false;
    uint8_t voiceChoiceMask=0;
    int voiceSelected=-1,voicePrefAction=0;
    std::string voicePrefsNote;
    void loadVoicePreferences();
    void chooseVoice(int index,bool preview);
    bool mediaReady = false, voiceReady = false, wakeReady = false, recordingReady = false;
    bool mediaPending = false, voiceChecking=false, releasePending=false, waitingMic=false;
    unsigned stopAt=0,stopDeadline=0,voiceStartDeadline=0;
    unsigned voiceAt=0, weatherAt=0;
    bool weatherPending=false,weatherReady=false;
    int weatherBackground=4;
    std::string weatherLabel,weatherRequestCity;
    void clearWeather();
    std::string artworkId, artworkRequested, artwork;
    bool artworkPending = false;
    unsigned artworkAt = 0;
    int sources = 0;
    Mood mood = Mood::Idle;
    Presence::ActivityHint pcActivity;
    ClockLink::Zone pcClock;
    bool busy = false, recording = false, streaming = false, connected = false, probing = false,
         checking = false;
    bool wakePending = false, playing = false, hostOnline = false, changed = false, textChanged = false,
         voiceChat = false, openChat = false;
    unsigned generation = 0, probeAt = 0, hostAt = 0, stepAt = 0, wakeAt = 0, noticeEnd = 0;
    int cpu = 0, ram = 0, disk = 0, volume = 50, song = 0;
    std::string demoReply;
    std::string pcIntent;
    bool pcAskPending=false;
    unsigned pcAskAt=0,pcAskDeadline=0;
    void startPcAsk();
    void finishPcAsk(const std::string&);
    void notify(const std::string& s);
    void resetLink();
    void probe();
    void ask(std::string message, bool spoken = false,const std::string& image={});
    void press();
    void release();
    void stopVoice();
    void media(const std::string& command, int level=-1);
    void tick(bool wantHost, bool wantArtwork = true);
    void handle(Net::Event e);
    bool submit(Net::Job job);
    void newChat();
    void fail(const std::string& message, bool link = false);
    void set(Mood state);
    std::vector<Net::Message>& chat() { return chats.front(); }
};



