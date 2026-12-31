#include "net.hpp"
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX 1
#include <windows.h>
#include <winhttp.h>
#include <shlobj.h>
#include <cstdlib>
namespace {
struct Handle {
    HINTERNET value;
    ~Handle() {
        if (value)
            WinHttpCloseHandle(value);
    }
    operator HINTERNET() const { return value; }
};
} // namespace
int Net::request(const Job& j, const Sink& sink) {
    std::wstring url(j.url.begin(), j.url.end());
    URL_COMPONENTS parts{};
    parts.dwStructSize = sizeof(parts);
    parts.dwHostNameLength = parts.dwUrlPathLength = parts.dwExtraInfoLength = (DWORD)-1;
    if (!WinHttpCrackUrl(url.c_str(), 0, 0, &parts))
        return 0;
    bool secure = parts.nScheme == INTERNET_SCHEME_HTTPS;
    std::wstring host(parts.lpszHostName, parts.dwHostNameLength);
    Handle session{WinHttpOpen(L"BoerAI/1", WINHTTP_ACCESS_TYPE_NO_PROXY, nullptr, nullptr, 0)};
    if (!session)
        return 0;
    WinHttpSetTimeouts(session, 3000, 4000, 6000,
                       j.kind == Chat || j.kind == Transcribe || j.kind == Speak || j.kind == VoicePreview || j.kind == ScreenAsk ? 45000 : (j.kind == Status || j.kind == Media || j.kind == Artwork || j.kind == ScreenCapture || j.kind == ScreenPreviewData || j.kind == AvatarSkin || j.kind == PcAwareness ? 16000 : 5000));
    Handle connection{WinHttpConnect(session, host.c_str(), parts.nPort, 0)};
    if (!connection)
        return 0;
    std::wstring requestPath(parts.lpszUrlPath, parts.dwUrlPathLength);
    if (parts.dwExtraInfoLength)
        requestPath.append(parts.lpszExtraInfo, parts.dwExtraInfoLength);
    Handle req{WinHttpOpenRequest(connection, j.body.empty() ? L"GET" : L"POST", requestPath.c_str(),
                                  nullptr, nullptr, nullptr, secure ? WINHTTP_FLAG_SECURE : 0)};
    DWORD policy = WINHTTP_OPTION_REDIRECT_POLICY_NEVER;
    if (!req || !WinHttpSetOption(req, WINHTTP_OPTION_REDIRECT_POLICY, &policy, sizeof(policy)))
        return 0;
    std::wstring headers = L"Content-Type: application/json\r\n";
    // Attach a per-run local authentication secret only to the exact loopback
    // connection routes. Never send it to arbitrary backends or the Internet.
    if (j.url == "http://127.0.0.1:8766/v1/models" ||
        j.url == "http://127.0.0.1:8766/v1/chat/completions") {
        wchar_t root[MAX_PATH];
        if (FAILED(SHGetFolderPathW(nullptr, CSIDL_LOCAL_APPDATA, nullptr, 0, root)))
            return 0;
        std::wstring path = std::wstring(root) + L"\\BOER-AI\\chatgpt-relay.key";
        HANDLE f = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE,
                               nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (f == INVALID_HANDLE_VALUE)
            return 0;
        char secret[65];
        DWORD n = 0;
        bool valid = ReadFile(f, secret, sizeof(secret), &n, nullptr) && n == 64;
        CloseHandle(f);
        for (DWORD i = 0; valid && i < n; ++i)
            valid = (secret[i] >= '0' && secret[i] <= '9') ||
                    (secret[i] >= 'a' && secret[i] <= 'f');
        if (!valid)
            return 0;
        headers += L"X-Boer-Local: " + std::wstring(secret, secret + n) + L"\r\n";
    }
    const char *key = getenv("BOER_API_KEY"), *base = getenv("BOER_TRUSTED_BASE");
    if ((j.kind == Chat || j.kind == Models) && key && base && secure &&
        j.url == std::string(base) + (j.kind == Chat ? "/chat/completions" : "/models") &&
        !strpbrk(key, "\r\n")) {
        headers += L"Authorization: Bearer ";
        headers += std::wstring(key, key + strlen(key));
        headers += L"\r\n";
    }
    if (!WinHttpSendRequest(req, headers.c_str(), -1L, j.body.empty() ? nullptr : (void*)j.body.data(),
                            j.body.size(), j.body.size(), 0) ||
        !WinHttpReceiveResponse(req, nullptr))
        return 0;
    DWORD status = 0, size = sizeof(status);
    WinHttpQueryHeaders(req, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, nullptr, &status,
                        &size, nullptr);
    // Permit a bounded error document so the UI can explain provider/PC issues.
    if (status != 200 && (status < 400 || status > 599)) return status;
    size_t errorBytes = 0;
    char buffer[2048];
    DWORD count;
    for (;;) {
        DWORD available = 0;
        if (!WinHttpQueryDataAvailable(req, &available))
            return 0;
        if (!available)
            break;
        DWORD amount = available > sizeof(buffer) ? sizeof(buffer) : available;
        if (!WinHttpReadData(req, buffer, amount, &count))
            return 0;
        if (status != 200 && (errorBytes += count) > 4096) break;
        if (!count || !sink(buffer, count))
            break;
    }
    return status;
}
#elif defined(ARDUINO)
#include <WiFi.h>
#include <esp_http_client.h>
#include <Arduino.h>
#include <esp_system.h>
#include <sys/time.h>
#include <atomic>
#include <mutex>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <algorithm>
#include <ctime>
#include "usb_link.hpp"
namespace {
struct ResponseStream {
    const Net::Sink* sink;
    bool stop;
    size_t errorBytes;
};
esp_err_t incoming(esp_http_client_event_t* e) {
    auto& s = *static_cast<ResponseStream*>(e->user_data);
    if (!s.stop && e->event_id == HTTP_EVENT_ON_DATA) {
        int status = esp_http_client_get_status_code(e->client);
        if (status == 200 || (status >= 400 && status <= 599 && (s.errorBytes += e->data_len) <= 4096))
            s.stop = !(*s.sink)(static_cast<char*>(e->data), e->data_len);
    }
    return ESP_OK;
}
} // namespace

namespace UsbLink {
namespace {
std::mutex serialLock;
std::atomic<bool> ready{false};
std::atomic<uint32_t> seen{0};
std::atomic<bool> inFlight{false};
uint32_t lastHello = 0, nextId = 1;
char nonce[17]{};
char line[lineBytes + 1]{};
size_t lineSize = 0;
bool discardLine = false;

bool active() { return ready.load() && uint32_t(millis() - seen.load()) < 7500; }
void touch() { seen.store(millis()); ready.store(true); }

bool takeLine() {
    while (Serial.available()) {
        int c = Serial.read();
        if (c < 0) break;
        if (c == '\n') {
            if (discardLine) { discardLine = false; lineSize = 0; continue; }
            line[lineSize] = 0;
            lineSize = 0;
            return true;
        }
        if (discardLine) continue;
        if (c == '\r') continue;
        if (c < 32 || c > 126 || lineSize >= lineBytes) {
            discardLine = true;
            lineSize = 0;
        } else line[lineSize++] = char(c);
    }
    return false;
}
void hello() {
    Serial.printf("BUSB1 HELLO CROW5 %s\n", nonce);
    lastHello = millis();
}
bool acceptReady() {
    char received[17]{};
    unsigned long epoch = 0;
    int consumed = 0;
    if (sscanf(line, "BUSB1 READY %16[0-9a-f] %lu%n", received, &epoch, &consumed) != 2 ||
        line[consumed] || strcmp(received, nonce) || epoch < 1577836800UL || epoch > 2147483647UL) return false;
    touch();
    // USB is usable without Wi-Fi, including correct wall-clock time.
    time_t now;
    time(&now);
    if (now < 1577836800 || llabs(int64_t(now) - int64_t(epoch)) > 2) {
        timeval pcTime{time_t(epoch), 0};
        settimeofday(&pcTime, nullptr);
    }
    return true;
}
bool writeAll(const char* p, size_t n) {
    return Serial.write(reinterpret_cast<const uint8_t*>(p), n) == n;
}
bool readExact(char* dst, size_t n, uint32_t started, uint32_t timeout) {
    size_t done = 0;
    while (done < n && uint32_t(millis() - started) < timeout) {
        int available = Serial.available();
        if (available <= 0) { delay(1); continue; }
        size_t take = std::min(n - done, size_t(available));
        for (size_t i = 0; i < take; ++i) {
            int c = Serial.read();
            if (c < 0) break;
            dst[done++] = char(c);
        }
    }
    return done == n;
}
void resetSession() {
    ready.store(false);
    lineSize = 0;
    discardLine = false;
    Serial.printf("\n"); // re-synchronize the text handshake after a partial frame
    snprintf(nonce, sizeof(nonce), "%08lx%08lx",
             static_cast<unsigned long>(esp_random()), static_cast<unsigned long>(esp_random()));
    lastHello = millis() - 1500;
}
} // namespace
void begin() {
    // The DIS07050H-1 USB-C port is a USB-to-UART bridge to UART0.
    // Explicit pins avoid the ESP32-S3's native USB CDC pin mapping.
    Serial.setRxBufferSize(frameBytes * 2);
    Serial.begin(baud, SERIAL_8N1, 44, 43);
    resetSession();
}
bool connected() { return active() || inFlight.load(); }
void poll() {
    std::unique_lock<std::mutex> guard(serialLock, std::try_to_lock);
    if (!guard.owns_lock()) return;
    while (takeLine()) acceptReady();
    if (uint32_t(millis() - lastHello) >= 1500) hello();
}
Result request(const Net::Job& job, const Net::Sink& sink) {
    const auto path = route(job);
    if (path.empty() || !active()) return {false, 0};
    std::lock_guard<std::mutex> guard(serialLock);
    if (!active()) return {false, 0};
    while (takeLine()) acceptReady();
    uint32_t id = nextId++;
    if (!nextId) nextId = 1;
    char header[lineBytes + 1];
    int count = snprintf(header, sizeof(header), "BUSB1 REQ %s %lu %c %s %u\n",
                         nonce, static_cast<unsigned long>(id), job.body.empty() ? 'G' : 'P',
                         path.c_str(), unsigned(job.body.size()));
    if (count <= 0 || size_t(count) >= sizeof(header)) return {false, 0};
    struct TransferGuard { TransferGuard(){ inFlight.store(true); } ~TransferGuard(){ inFlight.store(false); } } activeTransfer;
    if (!writeAll(header, count) || (!job.body.empty() && !writeAll(job.body.data(), job.body.size()))) {
        resetSession();
        return {true, 0};
    }
    const uint32_t started = millis();
    // Bound even slow provider and voice calls; allow an image transfer or speech
    // reply time without blocking the UI task. One transaction at a time.
    const bool slow = path.find("chat/completions") != std::string::npos ||
        path == "/voice/stop" || path == "/voice/speak" || path == "/voice/preferences" || path == "/screen/ask";
    const uint32_t timeout = slow ? 55000 : 18000;
    bool gotHead = false, keep = true;
    int status = 0;
    size_t total = 0;
    size_t cap = replyLimit(path);
    char data[frameBytes];
    while (uint32_t(millis() - started) < timeout) {
        if (!takeLine()) { delay(2); continue; }
        if (acceptReady()) continue;
        char received[17]{};
        unsigned long responseId = 0;
        unsigned n = 0;
        int consumed = 0;
        if (sscanf(line, "BUSB1 HEAD %16[0-9a-f] %lu %u%n", received, &responseId, &n, &consumed) == 3 &&
            !line[consumed] && !strcmp(received, nonce) && responseId == id && !gotHead && n >= 100 && n <= 599) {
            status = int(n); if (status != 200) cap = 4096; gotHead = true; touch(); continue;
        }
        consumed = 0;
        if (sscanf(line, "BUSB1 DATA %16[0-9a-f] %lu %u%n", received, &responseId, &n, &consumed) == 3 &&
            !line[consumed] && n > 0 && n <= frameBytes) {
            // Drain a stale frame even if a prior session just disconnected.
            if (!readExact(data, n, started, timeout)) break;
            if (strcmp(received, nonce) || responseId != id || !gotHead) continue;
            touch();
            if (total + n > cap) { resetSession(); return {true, 413}; }
            total += n;
            if (keep) keep = sink(data, n);
            continue;
        }
        consumed = 0;
        if (sscanf(line, "BUSB1 FAIL %16[0-9a-f] %lu %u%n", received, &responseId, &n, &consumed) == 3 &&
            !line[consumed] && !strcmp(received, nonce) && responseId == id && n >= 400 && n <= 599) {
            touch();
            return {true, int(n)};
        }
        consumed = 0;
        if (sscanf(line, "BUSB1 END %16[0-9a-f] %lu%n", received, &responseId, &consumed) == 2 &&
            !line[consumed] && !strcmp(received, nonce) && responseId == id && gotHead) {
            touch();
            return {true, status};
        }
    }
    resetSession();
    return {true, 0};
}
} // namespace UsbLink

int Net::request(const Job& j, const Sink& sink) {
    auto wire = UsbLink::request(j, sink);
    if (wire.attempted) return wire.status;
    // The USB cable may have disappeared while a queued request was waiting.
    // Companion LAN operations must still carry the saved pairing key.
    if (j.usbEligible && !Net::validPanelKey(j.panelKey)) return 0;
    if (!WiFi.isConnected())
        return 0;
    if (j.url.rfind("http://", 0) != 0)
        return 495;
    ResponseStream stream{&sink, false, 0};
    esp_http_client_config_t cfg{};
    cfg.url = j.url.c_str();
    cfg.disable_auto_redirect = true;
    cfg.event_handler = incoming;
    cfg.user_data = &stream;
    cfg.timeout_ms = (j.kind == Chat || j.kind == Transcribe || j.kind == Speak || j.kind == VoicePreview || j.kind == ScreenAsk) ? 45000 : (j.kind == Status || j.kind == Media || j.kind == Artwork || j.kind == ScreenCapture || j.kind == ScreenPreviewData || j.kind == AvatarSkin || j.kind == PcAwareness ? 16000 : 5000);
    auto h = esp_http_client_init(&cfg);
    if (!h)
        return 0;
    if (Net::validPanelKey(j.panelKey))
        esp_http_client_set_header(h, "X-Boer-Panel-Key", j.panelKey.c_str());
    if (!j.body.empty()) {
        esp_http_client_set_method(h, HTTP_METHOD_POST);
        esp_http_client_set_header(h, "Content-Type", "application/json");
        esp_http_client_set_post_field(h, j.body.data(), j.body.size());
    }
    auto result = esp_http_client_perform(h);
    int code = result == ESP_OK ? esp_http_client_get_status_code(h) : 0;
    esp_http_client_cleanup(h);
    return code;
}
#else
#include <curl/curl.h>
int Net::request(const Job& j, const Sink& sink) {
    auto h = curl_easy_init();
    if (!h)
        return 0;
    curl_easy_setopt(h, CURLOPT_URL, j.url.c_str());
    curl_easy_setopt(h, CURLOPT_NOPROXY, "*");
    curl_easy_setopt(h, CURLOPT_NOSIGNAL, 1L);
    curl_easy_setopt(h, CURLOPT_CONNECTTIMEOUT, 3L);
    curl_easy_setopt(h, CURLOPT_TIMEOUT, 45L);
    auto headers = curl_slist_append(nullptr, "Content-Type: application/json");
    curl_easy_setopt(h, CURLOPT_HTTPHEADER, headers);
    if (!j.body.empty())
        curl_easy_setopt(h, CURLOPT_POSTFIELDS, j.body.c_str());
    curl_easy_setopt(h, CURLOPT_WRITEDATA, &sink);
    curl_easy_setopt(
        h, CURLOPT_WRITEFUNCTION, +[](char* p, size_t a, size_t b, void* ctx) -> size_t {
            return (*static_cast<const Sink*>(ctx))(p, a * b) ? a * b : 0;
        });
    CURLcode status = curl_easy_perform(h);
    long code = 0;
    curl_easy_getinfo(h, CURLINFO_RESPONSE_CODE, &code);
    curl_easy_cleanup(h);
    curl_slist_free_all(headers);
    return status == CURLE_OK || status == CURLE_WRITE_ERROR ? int(code) : 0;
}
#endif


