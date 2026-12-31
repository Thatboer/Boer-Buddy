// Build this with -DARDUINO -Itests/usb_stubs to exercise the actual
// ESP32 transport code without needing a physical USB-to-UART device.
#include "usb_link.hpp"
#include <Arduino.h>
#include <WiFi.h>
#include <cassert>
#include <ctime>
#include <iostream>
uint32_t fakeMillis=0;
FakeSerial Serial;
FakeWiFi WiFi;
unsigned wifiCalls=0;
bool Net::validPanelKey(const std::string& key) { return UsbLink::lowerHex(key, 32); }

int main() {
    std::string session, received;
    bool handshake = true, respond = true, error = false;
    unsigned requests=0;
    Serial.onWrite = [&](const std::string& raw) {
        char nonce[17]{};
        unsigned long id=0;
        char method=0,path[128]{};
        unsigned body=0;
        if (sscanf(raw.c_str(),"BUSB1 HELLO CROW5 %16[0-9a-f]",nonce)==1) {
            session=nonce;
            if(handshake) Serial.input("BUSB1 READY "+session+" "+std::to_string(time(nullptr))+"\n");
            return;
        }
        if(sscanf(raw.c_str(),"BUSB1 REQ %16[0-9a-f] %lu %c %127s %u",nonce,&id,&method,path,&body)!=5) return;
        ++requests;
        assert(session==nonce);
        if(!respond) return;
        std::string token=session+" "+std::to_string(id);
        std::string payload=error ? "{\"error\":\"Rate limited\"}" : std::string("ABC\n\0DEF",8);
        // Include a stale transaction, then the current binary response.
        Serial.input("BUSB1 HEAD "+session+" 4294967295 200\n");
        Serial.input("BUSB1 DATA "+session+" 4294967295 3\nxxx");
        Serial.input("BUSB1 HEAD "+token+(error?" 429\n":" 200\n"));
        Serial.input("BUSB1 DATA "+token+" "+std::to_string(payload.size())+"\n"+payload);
        Serial.input("BUSB1 END "+token+"\n");
    };
    UsbLink::begin();
    UsbLink::poll();
    UsbLink::poll();
    assert(UsbLink::connected());
    const Net::Sink sink=[&](const char* p,size_t n){received.append(p,n);return true;};
    Net::Job job{Net::Status,1,"http://127.0.0.1:8765/status","",std::string(32,'a'),true};
    assert(Net::request(job,sink)==200);
    assert(received==std::string("ABC\n\0DEF",8));
    assert(wifiCalls==0 && requests==1);
    received.clear();
    error=true;
    assert(Net::request(job,sink)==429);
    assert(received=="{\"error\":\"Rate limited\"}");
    assert(wifiCalls==0 && requests==2);
    // Unrelated AI host never gets rerouted over USB.
    job.usbEligible=false;
    assert(Net::request(job,sink)==200);
    assert(wifiCalls==1 && requests==2);
    job.usbEligible=true;
    // Fixed route only. A submitted request that loses USB must NOT execute
    // the same action over Wi-Fi after timeout.
    respond=false;
    assert(Net::request(job,sink)==0);
    assert(wifiCalls==1 && requests==3);
    assert(!UsbLink::connected());
    assert(Net::request(job,sink)==200);
    assert(wifiCalls==2 && requests==3);
    job.panelKey.clear();
    assert(Net::request(job,sink)==0);
    assert(wifiCalls==2);
    // A new nonce re-establishes connection after a cable replug.
    respond=true; error=false;
    UsbLink::poll(); UsbLink::poll();
    assert(UsbLink::connected());
    assert(Net::request(job,sink)==200 && wifiCalls==2 && requests==4);
    assert(!UsbLink::routeAllowed("/media/shell",true));
    assert(UsbLink::routeAllowed("/pc/awareness",true));
    assert(!UsbLink::routeAllowed("/pc/awareness",false));
    assert(UsbLink::routeAllowed("/avatar/skin",false));
    assert(!UsbLink::routeAllowed("/avatar/skin",true));
    assert(UsbLink::replyLimit("/avatar/skin")==SkinLink::maxBytes);
    assert(UsbLink::routeAllowed("/voice/preferences",true));
    assert(UsbLink::routeAllowed("/voice/preferences",false));
    assert(!UsbLink::routeAllowed("/voice/preferences/anything",true));
    assert(UsbLink::routeAllowed("/gemini/v1/chat/completions",true));
    assert(UsbLink::routeAllowed("/screen/preview/"+std::string(32,'f'),false));
    assert(!UsbLink::routeAllowed("/screen/preview/../secrets",false));
    std::cout << "Serial MCU transport: handshake, binary frames, errors, retry safety, reconnect PASS\n";
}
