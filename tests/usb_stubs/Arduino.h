#pragma once
#include <cstdint>
#include <cstddef>
#include <cstdio>
#include <functional>
#include <deque>
#include <string>
extern uint32_t fakeMillis;
inline uint32_t millis() { return fakeMillis; }
inline void delay(unsigned n) { fakeMillis += n; }
#define SERIAL_8N1 0
struct FakeSerial {
    std::deque<uint8_t> rx;
    std::function<void(const std::string&)> onWrite;
    void setRxBufferSize(size_t) {}
    void begin(unsigned, int, int, int) {}
    size_t write(const uint8_t* p, size_t n) {
        if (onWrite) onWrite(std::string(reinterpret_cast<const char*>(p), n));
        return n;
    }
    template<typename... Args> void printf(const char* format, Args... a) {
        char b[256]; int n = std::snprintf(b, sizeof b, format, a...);
        if (n > 0 && n < int(sizeof b)) write(reinterpret_cast<const uint8_t*>(b), size_t(n));
    }
    int available() { return int(rx.size()); }
    int read() { if (rx.empty()) return -1; int c=rx.front(); rx.pop_front(); return c; }
    void input(const std::string& raw) { rx.insert(rx.end(), raw.begin(), raw.end()); }
};
extern FakeSerial Serial;
