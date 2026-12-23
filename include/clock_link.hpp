#pragma once
#include <cstdint>
namespace ClockLink {
// ESP-IDF releases using 32-bit time_t must not receive dates that
// overflow after applying a valid timezone offset.
constexpr int64_t earliest=1600000000LL, latest=2145916800LL;
inline bool valid(int64_t epoch,int offset){
    return epoch>=earliest&&epoch<=latest&&offset>=-720&&offset<=840;
}
inline bool needsAdjustment(int64_t current,int64_t received) {
    return current<earliest||current>latest||current>received+3||current<received-3;
}
struct Zone {
    bool known=false;
    int minutes=0;
    bool accept(int64_t epoch,int offset) {
        if(!valid(epoch,offset))return false;
        bool changed=!known||minutes!=offset;
        known=true;minutes=offset;return changed;
    }
    int effective(bool follow,int manual) const{return follow&&known?minutes:manual;}
};
} // namespace ClockLink
