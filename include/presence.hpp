#pragma once
#include <cstdint>

// Presentation-only state. It does not start a recording, network request, or
// speech; the real assistant mood is always authoritative.
namespace Presence {
enum class Pose : uint8_t { Rest, Curious, Drowsy, Focus, Music, Welcome, Celebrate };
struct Inputs {
    bool focus = false, music = false, linked = false, away = false, active = false;
};
struct Frame {
    Pose pose = Pose::Rest;
    uint32_t age = 0;
};
constexpr uint32_t hash(uint32_t x) {
    x ^= x >> 16; x *= 0x7feb352du; x ^= x >> 15; x *= 0x846ca68bu; return x ^ (x >> 16);
}
// Vary blink timing between windows instead of animating on a metronome.
// Use a bounded window so it stays continuous even across very long uptimes.
inline bool blinking(uint32_t ms, unsigned character) {
    const uint32_t epoch = ms / 4200u, phase = ms % 4200u;
    const uint32_t h = hash(epoch + character * 367u + 391u);
    const uint32_t start = 900u + h % 2450u;
    return (phase >= start && phase < start + 145u) ||
        ((h & 7u) == 0 && phase >= start + 235u && phase < start + 355u);
}
// Only a coarse, expiring local PC signal; older helpers simply omit it.
enum class PcActivity : uint8_t { Unknown, Active, Idle };
struct ActivityHint {
    PcActivity value=PcActivity::Unknown;
    uint32_t seen=0;
    void set(PcActivity activity,uint32_t now){value=activity;seen=now;}
    bool recentActive(uint32_t now) const {return value==PcActivity::Active && now-seen<=15000u;}
};
class Tracker {
    Pose pose_ = Pose::Rest;
    uint32_t since_ = 0, celebration_ = 0, greeting_ = 0;
    bool wasLinked_ = false, wasAway_ = false, initialized_ = false;
    bool celebrating_ = false, greetingNow_ = false;
public:
    void celebrate(uint32_t now) { celebration_ = now; celebrating_ = true; }
    Frame update(uint32_t now, Inputs in) {
        if (initialized_ && ((in.linked && !wasLinked_) || (wasAway_ && !in.away))) {
            greeting_ = now; greetingNow_ = true;
        }
        initialized_ = true; wasLinked_ = in.linked; wasAway_ = in.away;
        if (celebrating_ && now - celebration_ >= 3200u) celebrating_ = false;
        if (greetingNow_ && now - greeting_ >= 2100u) greetingNow_ = false;
        Pose next = Pose::Rest;
        if (!in.active) {
            if (celebrating_) next = Pose::Celebrate;
            else if (greetingNow_) next = Pose::Welcome;
            else if (in.focus) next = Pose::Focus;
            else if (in.music) next = Pose::Music;
            else if (in.away) next = Pose::Drowsy;
            else if (now % 19000u >= 13000u && now % 19000u < 14600u) next = Pose::Curious;
        }
        if (next != pose_) { pose_ = next; since_ = now; }
        return {pose_, now - since_};
    }
};
} // namespace Presence
