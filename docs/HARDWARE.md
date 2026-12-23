# CrowPanel 5.0-inch hardware and flashing

## Check the board first

This build targets the **[Elecrow CrowPanel 5.0-inch HMI, DIS07050H-1](https://m.elecrow.com/pages/shop/product/details?id=205990)**, 800 × 480 capacitive RGB display with ESP32-S3-WROOM-1-N4R8, 4 MB flash and 8 MB octal PSRAM. Read the board marking and module marking before flashing. A CrowPanel Pro, a different size, or another controller needs its own pin and timing review.

The code and images have been built and checked offline. No panel was connected. The setup below is based on Elecrow documentation and the V2/V3 drawing archive.

| Interface | Firmware configuration |
| --- | --- |
| Display | ILI6122/ILI5960 panel drivers. ESP-IDF RGB peripheral with 16 parallel data lines, RGB565, landscape |
| Blue D0–D4 | GPIO 8, 3, 46, 9, 1 |
| Green D5–D10 | GPIO 5, 6, 7, 15, 16, 4 |
| Red D11–D15 | GPIO 45, 48, 47, 21, 14 |
| Synchronization | DE 40, VSYNC 41, HSYNC 39, PCLK 0 |
| Pixel timing | 15 MHz, falling-edge active. Front porch / pulse / back porch is 8 / 4 / 43 horizontal and 8 / 4 / 12 vertical. Active-low sync, DE and pixel clock idle low |
| Backlight | GPIO2, active-high PWM using LEDC channel 0 at 5 kHz, 8 bits. Display sleep sets duty to zero |
| Touch | GT911 on SDA 19, SCL 20, 400 kHz. Probe I²C addresses 0x5D then 0x14. Poll status 0x814E and the first touch at 0x814F |
| Revision 3 reset | PCA9557 at 0x18. P0 drives reset and P1 selects interrupt level during reset. Drive both low for 20 ms, release P0 high, wait 100 ms, restore P1 to input and wait for startup |
| Programming | USB-C data cable through USB-to-UART0. RX GPIO44, TX GPIO43. V3 drawing shows CH340C. Native USB CDC at boot is disabled because GPIO19/20 are in use for touch |
| Memory | 240 MHz CPU, QIO 80 MHz flash setting, OPI PSRAM at 80 MHz. PlatformIO memory type `qio_opi`, `BOARD_HAS_PSRAM`. The generated boot header reports DIO at 80 MHz with 4 MB size. Keep the bootloader and image settings produced by PlatformIO |
| Audio | No panel microphone or speaker is assumed. The PC companion supplies audio input and output. No speech hardware needs to be wired to the panel for this route |

Elecrow lists I²S LRCLK on 18, BCLK on 42 and speaker data on 17. These are reserved here. The speaker connector does not establish that a speaker is fitted. A future on-panel microphone needs a verified free data input, compatible clocking, a suitable digital microphone and a capture driver. For speaker output confirm amplifier, connector, load and power against the exact revision before attaching any transducer. The current firmware does not drive these pins. Focus completion sends a gentle adjustable chime to a paired PC. An offline panel still shows visual completion. The on-screen timer dial and UI-thread rotateFocus hook support future rotary input, but no unverified hardware pins are assigned.

## Revision-specific behavior

- **V1.0** may need manual BOOT and RESET for each upload.
- **V2.0** adds automatic download circuitry.
- **V3.0** adds touch reset timing through a PCA9557. The firmware looks for an ACK at 0x18 and applies the sequence if found. Earlier revisions skip this step. Disconnect other I²C devices during bring-up to avoid an address collision. The probe is a heuristic.
- GPIO0 doubles as pixel clock and boot strap. Release BOOT after entering the bootloader. Leave the shared I²C and RGB pins free. A display that works with reversed touch axes will need a coordinate transform in `src/board.cpp`.

## Power and initial connection

Use a known-good USB-C data cable and a stable 5 V USB supply. Connect the panel directly to the PC, leaving batteries and expansion peripherals disconnected during the first test. Locate its serial port in Windows Device Manager under **Ports (COM & LPT)**. If there is no port, check the cable and the USB-to-serial chip and use the matching manufacturer's driver. Close the BOER PC manager/helper and any serial monitor before flashing. USB-C is a UART0 data link; use [the wired PC setup](USB-LINK.md) after installation.

**Back up existing firmware first.** Writing the merged file replaces the bootloader, table and application and overwrites the NVS region with padding. Settings there will be lost. Protect the backup because it may contain secrets. The example assumes a standard, unlocked 4 MB board. If secure boot or flash encryption is active, use the provisioning process for that board instead.

In PowerShell, open the extracted firmware ZIP folder (the folder containing both .bin files and SHA256SUMS.txt), replace `COM5` with the observed port. These commands use a separate virtual environment and the esptool 4.x command names.

```powershell
py -3 -m venv .flash
.\.flash\Scripts\python.exe -m pip install "esptool>=4.7,<5"
.\.flash\Scripts\python.exe -m esptool --chip esp32s3 --port COM5 flash_id
.\.flash\Scripts\python.exe -m esptool --chip esp32s3 --port COM5 read_flash 0x0 0x400000 original-crowpanel.bin
```

Check that flash identification reports 4 MB and the backup is 4,194,304 bytes. To enter download mode manually, hold BOOT, press and release RESET, then release BOOT when esptool starts connecting. Retry at 115200 baud if 460800 is unreliable.

### First installation

Use the merged file at offset **0x0000**. Verify the file hash against the SHA256SUMS.txt beside the selected images before writing. Do not mix manifests or older repository binaries. If building from source, first enter the repository’s release folder for the image files.

```powershell
Get-FileHash .\BOER-CrowPanel5-full.bin -Algorithm SHA256
.\.flash\Scripts\python.exe -m esptool --chip esp32s3 --port COM5 --baud 460800 write_flash 0x0 .\BOER-CrowPanel5-full.bin
.\.flash\Scripts\python.exe -m esptool --chip esp32s3 --port COM5 verify_flash 0x0 .\BOER-CrowPanel5-full.bin
```

Reset once. The device should open the simulated desk. If programming fails, inspect the serial output at 460800 baud after boot (bootloader logs may use 115200), check power and re-enter download mode.

### Later app update

Use the app image and its matching manifest from the same extracted ZIP. Verify with Get-FileHash before flashing.

Only use the following after the matching BOER bootloader and partition table are installed. This writes the application slot at **0x10000** and leaves NVS in place.

```powershell
.\.flash\Scripts\python.exe -m esptool --chip esp32s3 --port COM5 --baud 460800 write_flash 0x10000 .\BOER-CrowPanel5-app.bin
```

### Source build with PlatformIO

No device is required for the compile or merge commands. Use Python 3.11 or 3.12. PlatformIO downloads its free framework and toolchain on the first build.

```powershell
py -3 -m venv .pioenv
.\.pioenv\Scripts\python.exe -m pip install platformio==6.2.0
.\.pioenv\Scripts\pio.exe run -e crowpanel5
.\.pioenv\Scripts\python.exe tools\merge.py
```

The build pins Espressif32 6.10.0 and uses Arduino-ESP32 2.0.17. The merge script updates both release binaries. For a direct source upload after backup, use `.\.pioenv\Scripts\pio.exe run -e crowpanel5 -t upload --upload-port COM5`. Runtime UART uses 460800 baud. Close the PC helper before opening a serial monitor.

## Verified storage layout

[partitions.csv](../partitions.csv) uses the Arduino 2.0.17 Huge APP layout. There is only one application slot, so a two-slot OTA update is unavailable. These offsets were read back from the compiled partition table.

| Region | Offset | Allocation |
| --- | --- | --- |
| Bootloader | 0x0000 | Before partition table |
| Partition table | 0x8000 | 4 KiB sector |
| NVS preferences | 0x9000 | 20 KiB |
| OTA selection metadata with boot_app0 | 0xE000 | 8 KiB |
| app0, ota_0 | 0x10000 | 3 MiB |
| SPIFFS, reserved | 0x310000 | 896 KiB |
| Core dump | 0x3F0000 | 64 KiB |

## Bring-up checklist

1. Confirm stable power, expected boot logs and PSRAM initialization. Check the firmware-reported flash and PSRAM sizes in **Diagnostics**. A missing PSRAM device stops initialization.
2. Verify color order, both screen edges, lack of rolling or tearing, and stable backlight from 10–100%. Check that the moon blanks the panel and touch wakes it.
3. Confirm GT911 detection in the serial log. Tap all four corners, type on the keyboard, drag a transcript and hold the microphone. Check cold and warm resets.
4. Verify USB handshake and clock sync first, then Wi-Fi association, reconnection after an access-point restart, NTP, and preference retention through a power cycle. The clock uses an adjustable fixed UTC offset on hardware.
5. Run **Diagnostics → Test assistant states** for several minutes. Check temperature, free heap and PSRAM before and after long chats. The single RGB scanout buffer needs a physical test for tearing during Wi-Fi and NVS activity.
6. Test the companion over USB, then on an isolated paired LAN. Verify playback volume on the PC first. Confirm the wake listener turns off when the feature is disabled.

## Official references

- [Elecrow product page](https://www.elecrow.com/esp32-display-5-inch-hmi-display-rgb-tft-lcd-touch-screen-support-lvgl.html) identifies the N4R8 display.
- [Elecrow 5.0-inch hardware wiki](https://www.elecrow.com/wiki/esp32-display-502727-intelligent-touch-screen-wi-fi26ble-800480-hmi-display.html) gives RGB pins, timings, backlight, touch and revision differences.
- [Elecrow V2/V3 drawings](https://www.elecrow.com/download/product/CrowPanel/ESP32-HMI/5.0-DIS07050H/5.0-DIS07050H-SCH&PCB.zip) show the V3 USB bridge, IO2 backlight control and PCA9557 address.
- [Elecrow Arduino setup](https://www.elecrow.com/wiki/ESP32_Display_5.0-inch_HMI_Arduino_Tutorial.html) specifies QIO 80 MHz, 4 MB, Huge APP and OPI PSRAM.
- [Elecrow PlatformIO guide](https://www.elecrow.com/wiki/5-inch-esp32-dispaly-platformio-tutorial.html) covers GT911 address discovery, USB programming and the RGB565 display.
