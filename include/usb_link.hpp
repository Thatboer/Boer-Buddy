#pragma once

#include "net.hpp"
#include "skin_link.hpp"
#include <cstdint>
#include <string>

namespace UsbLink {
// The transport is deliberately limited to local, known companion routes. The
// URL is never transmitted to the PC and the PC never follows arbitrary URLs.
constexpr unsigned baud = 460800;
constexpr size_t lineBytes = 192;
constexpr size_t requestBytes = 65536;
constexpr size_t frameBytes = 2048;
constexpr size_t jsonReplyBytes = 65536;
constexpr size_t previewBytes = 54560;

inline bool lowerHex(const std::string& s, size_t count) {
    return s.size() == count && s.find_first_not_of("0123456789abcdef") == std::string::npos;
}
inline bool routeAllowed(const std::string& path, bool post) {
    if (!post) {
        if (path == "/status" || path == "/pc/status" || path == "/media/status" || path == "/avatar/skin" ||
            path == "/voice/status" || path == "/voice/preferences" || path == "/voice/wake" || path == "/deck/layout" || path == "/screen/status" ||
            path == "/v1/models" || path == "/gemini/v1/models" || path == "/claude/v1/models")
            return true;
        const std::string artwork = "/media/artwork/", preview = "/screen/preview/";
        if (path.rfind(artwork, 0) == 0) return lowerHex(path.substr(artwork.size()), 64);
        if (path.rfind(preview, 0) == 0) return lowerHex(path.substr(preview.size()), 32);
        return false;
    }
    const char* routes[] = {
        "/media/toggle", "/media/next", "/media/previous", "/media/source",
        "/media/volume", "/media/louder", "/media/quieter", "/media/calculator",
        "/media/notepad", "/media/obs_open", "/media/obs_start_stream", "/media/obs_stop_stream",
        "/media/obs_start_record", "/media/obs_stop_record",
        "/voice/start", "/voice/stop", "/voice/speak", "/voice/preferences", "/voice/wake",
        "/weather/current", "/focus/chime", "/deck/launch",
        "/v1/chat/completions", "/gemini/v1/chat/completions", "/claude/v1/chat/completions",
        "/pc/awareness", "/screen/capture", "/screen/ask", "/screen/discard",
        "/room/editor/start", "/room/editor/pending"
    };
    for (const char* item : routes) if (path == item) return true;
    return false;
}
inline std::string route(const Net::Job& job) {
    if (!job.usbEligible || job.body.size() > requestBytes) return {};
    const auto start = job.url.find("://");
    if (start == std::string::npos) return {};
    const auto slash = job.url.find('/', start + 3);
    if (slash == std::string::npos) return {};
    auto path = job.url.substr(slash);
    return routeAllowed(path, !job.body.empty()) ? path : std::string{};
}
inline size_t replyLimit(const std::string& path) {
    if(path=="/avatar/skin")return SkinLink::maxBytes;
    if (path.rfind("/media/artwork/", 0) == 0) return Net::artworkBytes;
    if (path.rfind("/screen/preview/", 0) == 0) return previewBytes;
    return jsonReplyBytes;
}
#ifdef ARDUINO
// UI calls begin/poll/connected; only the network worker performs requests.
void begin();
void poll();
bool connected();
// true means the serial request was attempted. Do not repeat on Wi-Fi even if
// the response times out: a PC action may already have taken effect.
struct Result { bool attempted; int status; };
Result request(const Net::Job&, const Net::Sink&);
#endif
} // namespace UsbLink
