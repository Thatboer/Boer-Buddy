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
                       j.kind == Chat || j.kind == Transcribe || j.kind == Speak ? 45000 : (j.kind == Status || j.kind == Media || j.kind == Artwork ? 16000 : 5000));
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
    bool voiceError = status == 503 && (j.kind == Record || j.kind == Transcribe || j.kind == Speak);
    if (status != 200 && !voiceError)
        return status;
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
        if (!count || !sink(buffer, count))
            break;
    }
    return status;
}
#elif defined(ARDUINO)
#include <WiFi.h>
#include <esp_http_client.h>
namespace {
struct ResponseStream {
    const Net::Sink* sink;
    bool stop;
    bool voice;
};
esp_err_t incoming(esp_http_client_event_t* e) {
    auto& s = *static_cast<ResponseStream*>(e->user_data);
    if (!s.stop && e->event_id == HTTP_EVENT_ON_DATA &&
        (esp_http_client_get_status_code(e->client) == 200 ||
         (s.voice && esp_http_client_get_status_code(e->client) == 503)))
        s.stop = !(*s.sink)(static_cast<char*>(e->data), e->data_len);
    return ESP_OK;
}
} // namespace
int Net::request(const Job& j, const Sink& sink) {
    if (!WiFi.isConnected())
        return 0;
    if (j.url.rfind("http://", 0) != 0)
        return 495;
    ResponseStream stream{&sink, false, j.kind == Record || j.kind == Transcribe || j.kind == Speak};
    esp_http_client_config_t cfg{};
    cfg.url = j.url.c_str();
    cfg.disable_auto_redirect = true;
    cfg.event_handler = incoming;
    cfg.user_data = &stream;
    cfg.timeout_ms = (j.kind == Chat || j.kind == Transcribe || j.kind == Speak) ? 45000 : (j.kind == Status || j.kind == Media || j.kind == Artwork ? 16000 : 5000);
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


