#ifdef ARDUINO
#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <Preferences.h>
#include <sys/time.h>
#include <ctime>
#include "clock_link.hpp"
#include <lvgl.h>
#include <esp_lcd_panel_rgb.h>
#include <esp_lcd_panel_ops.h>
#include "platform.hpp"
#include "usb_link.hpp"

SET_LOOP_TASK_STACK_SIZE(16384);
namespace {
esp_lcd_panel_handle_t lcd;
uint8_t touch = 0;
bool v3 = false;
Preferences prefs;
constexpr int bl = 2, expander = 0x18;
uint32_t lastTry = 0;
bool hasNetwork = false;
bool ack(int addr) {
    Wire.beginTransmission(addr);
    return Wire.endTransmission() == 0;
}
void expWrite(uint8_t reg, uint8_t value) {
    Wire.beginTransmission(expander);
    Wire.write(reg);
    Wire.write(value);
    Wire.endTransmission();
}
void detectTouch() {
    Wire.begin(19, 20, 400000);
    Wire.setTimeOut(12);
    if (ack(expander)) {
        v3 = true;
        // PCA9557 P0 = reset, P1 = INT. Leave unrelated lines as inputs.
        expWrite(1, 0);
        expWrite(3, 0xfc);
        delay(20);
        expWrite(1, 1);
        delay(100);
        expWrite(3, 0xfe);
        delay(60);
    }
    for (uint8_t addr : {0x5d, 0x14})
        if (ack(addr)) {
            touch = addr;
            break;
        }
    Serial.printf("Touch address 0x%02x, expander %s\n", touch, v3 ? "present" : "absent");
}
bool readReg(uint16_t reg, uint8_t* ptr, size_t n) {
    Wire.beginTransmission(touch);
    Wire.write(uint8_t(reg >> 8));
    Wire.write(uint8_t(reg));
    if (Wire.endTransmission(false) || Wire.requestFrom(touch, n) != n)
        return false;
    return Wire.readBytes(ptr, n) == n;
}
void readTouch(lv_indev_t*, lv_indev_data_t* d) {
    static lv_point_t last{};
    static bool held = false;
    static uint32_t seen = 0;
    uint8_t status = 0, p[5] = {};
    if (touch && readReg(0x814e, &status, 1) && (status & 0x80)) {
        held = (status & 15) > 0 && readReg(0x814f, p, 5);
        if (held) {
            last.x = p[1] + (p[2] << 8);
            last.y = p[3] + (p[4] << 8);
            held = last.x < 800 && last.y < 480;
            seen = millis();
        }
        Wire.beginTransmission(touch);
        Wire.write(0x81);
        Wire.write(0x4e);
        Wire.write(0);
        Wire.endTransmission();
    }
    if (millis() - seen > 250)
        held = false;
    if (held)
        App::activity();
    d->state = held ? LV_INDEV_STATE_PRESSED : LV_INDEV_STATE_RELEASED;
    d->point = last;
}
void panel() {
    esp_lcd_rgb_panel_config_t cfg{};
    cfg.clk_src = LCD_CLK_SRC_PLL160M;
    auto& t = cfg.timings;
    t.pclk_hz = 15000000;
    t.h_res = 800;
    t.v_res = 480;
    t.hsync_front_porch = 8;
    t.hsync_pulse_width = 4;
    t.hsync_back_porch = 43;
    t.vsync_front_porch = 8;
    t.vsync_pulse_width = 4;
    t.vsync_back_porch = 12;
    t.flags.pclk_active_neg = 1;
    cfg.data_width = 16;
    cfg.psram_trans_align = 64;
    cfg.sram_trans_align = 4;
    cfg.hsync_gpio_num = 39;
    cfg.vsync_gpio_num = 41;
    cfg.de_gpio_num = 40;
    cfg.pclk_gpio_num = 0;
    cfg.disp_gpio_num = -1;
    cfg.flags.fb_in_psram = 1;
    const int data[] = {8, 3, 46, 9, 1, 5, 6, 7, 15, 16, 4, 45, 48, 47, 21, 14};
    memcpy(cfg.data_gpio_nums, data, sizeof(data));
    ESP_ERROR_CHECK(esp_lcd_new_rgb_panel(&cfg, &lcd));
    ESP_ERROR_CHECK(esp_lcd_panel_reset(lcd));
    ESP_ERROR_CHECK(esp_lcd_panel_init(lcd));
}
void flush(lv_display_t* d, const lv_area_t* a, uint8_t* bytes) {
    esp_lcd_panel_draw_bitmap(lcd, a->x1, a->y1, a->x2 + 1, a->y2 + 1, bytes);
    lv_display_flush_ready(d);
}
} // namespace
namespace Device {
void load(Settings& s) {
    prefs.begin("boer", false);
    decode(s, prefs.getString("prefs", "").c_str());
    s.localTime = false;
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    if (!s.ssid.empty()) {
        hasNetwork = true;
        WiFi.begin(s.ssid.c_str(), prefs.getString("wifi", "").c_str());
    }
    configTime(0, 0, "pool.ntp.org", "time.nist.gov");
}
bool syncClock(int64_t epoch) {
    if(!ClockLink::valid(epoch,0)||!ClockLink::needsAdjustment(int64_t(time(nullptr)),epoch))return false;
    timeval value{};
    value.tv_sec=static_cast<decltype(value.tv_sec)>(epoch);
    return settimeofday(&value,nullptr)==0;
}
bool save(const Settings& s) {
    return prefs.putString("prefs", encode(s).c_str()) > 0;
}
void join(const std::string& ssid, const std::string& password) {
    WiFi.disconnect(false, true);
    prefs.putString("wifi", password.c_str());
    hasNetwork = !ssid.empty();
    if (hasNetwork)
        WiFi.begin(ssid.c_str(), password.c_str());
    lastTry = millis();
}
void light(int p) {
    ledcWrite(0, p * 255 / 100);
}
bool linked() {
    return UsbLink::connected() || WiFi.isConnected();
}
std::string info() {
    char b[256];
    std::string link = UsbLink::connected() ? "USB linked; " : "";
    link += WiFi.localIP().toString().c_str();
    snprintf(b, sizeof(b),
             "ESP32-S3   /   Flash %u MB   /   PSRAM %u MB\nFree heap %u KB   /   Free PSRAM %u "
             "KB\nGT911 0x%02X   /   PCA9557 %s   /   %s",
             ESP.getFlashChipSize() >> 20, ESP.getPsramSize() >> 20, ESP.getFreeHeap() >> 10,
             ESP.getFreePsram() >> 10, touch, v3 ? "yes" : "no", link.c_str());
    return b;
}
} // namespace Device
void setup() {
    UsbLink::begin();
    if (!psramFound()) {
        Serial.println("PSRAM unavailable. Check N4R8 / OPI selection.");
        while (true)
            delay(500);
    }
    heap_caps_malloc_extmem_enable(1024);
    ledcSetup(0, 5000, 8);
    ledcAttachPin(bl, 0);
    Device::light(0);
    panel();
    detectTouch();
    lv_init();
    lv_tick_set_cb([]() -> uint32_t { return millis(); });
    auto display = lv_display_create(800, 480);
    constexpr int bytes = 800 * 24 * 2;
    auto buf = ps_malloc(bytes);
    assert(buf);
    lv_display_set_buffers(display, buf, nullptr, bytes, LV_DISPLAY_RENDER_MODE_PARTIAL);
    lv_display_set_flush_cb(display, flush);
    auto pointer = lv_indev_create();
    lv_indev_set_type(pointer, LV_INDEV_TYPE_POINTER);
    lv_indev_set_read_cb(pointer, readTouch);
    App::start();
}
void loop() {
    UsbLink::poll();
    if (hasNetwork && !WiFi.isConnected() && millis() - lastTry > 20000) {
        lastTry = millis();
        WiFi.reconnect();
    }
    App::tick();
    lv_timer_handler();
    delay(5);
}
#endif
