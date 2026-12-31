#pragma once
#include <lvgl.h>
#include <cstdint>
#include "presence.hpp"
#include "desk_decor.hpp"
#include "room_editor.hpp"
enum class Mood { Idle, Listening, Processing, Speaking, Disconnected, Error };
namespace Scene {
void setCharacter(int character);
void setPresence(Presence::Frame frame);
void setTheme(int theme);
void setBackground(int mode);
void setRoomStyle(int style);
void setCustomRoom(bool enabled, RoomEditor::Layout layout);
void setDeskDecor(DeskDecor::Options options);
bool setSkin(const uint8_t* rgba, int w, int h);
bool hasSkin();
void clearSkin();
void setSlim(bool slim);
int skinHeight();
const uint8_t* skinData();
const lv_image_dsc_t* render(uint32_t ms, Mood mood, int hour, int minute, bool showTime);
const lv_image_dsc_t* portrait(int character);
const lv_image_dsc_t* avatar(uint32_t ms, Mood mood);
void animate(lv_obj_t* view, uint32_t ms, Mood mood,bool full=false);
} // namespace Scene


