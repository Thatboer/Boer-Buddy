# Third-party software

- [LVGL v9.2.2](https://github.com/lvgl/lvgl/tree/v9.2.2), distributed with its [MIT license](../vendor/lvgl/LICENCE.txt). The ZIP contains the library source used by both builds. The examples, tests and demos are omitted.
- [ArduinoJson v7.3.1](https://github.com/bblanchon/ArduinoJson/tree/v7.3.1), distributed with its [MIT license](../vendor/ArduinoJson/LICENSE.txt).
- The simulator uses Windows system APIs and the [MinGW-w64 runtime](https://www.mingw-w64.org/). See [runtime notices](mingw-notices.txt) and the [GCC Runtime Library Exception](https://www.gnu.org/licenses/gcc-exception-3.1.html).
- Firmware uses [Arduino-ESP32 2.0.17](https://github.com/espressif/arduino-esp32/tree/2.0.17), LGPL-2.1-or-later, and the included Espressif SDK components under their own licenses. PlatformIO installs this source and the toolchain when rebuilding. See the [Arduino core license](https://github.com/espressif/arduino-esp32/blob/2.0.17/LICENSE.md) and [ESP-IDF license](https://github.com/espressif/esp-idf/blob/v4.4.7/LICENSE).
- Optional dependencies installed separately include psutil, sounddevice, Vosk and a compatible local media player. Review the licenses for your chosen speech and wake models before distribution. No model weights, API keys, commercial software or recording assets are bundled.

The scene and icons are original programmatic artwork. The supplied reel informed interaction design. The executable contains no frames or audio copied from it.
