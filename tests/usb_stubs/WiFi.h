#pragma once
struct FakeWiFi {
    bool enabled = true;
    bool isConnected() { return enabled; }
};
extern FakeWiFi WiFi;
