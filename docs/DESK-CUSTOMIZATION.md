# Desk details
Open **Settings → Display → Desk & clock → Desk details**, or open **Settings → Characters → Desk aura**. Each row has minus/plus controls and its own locally saved value. Use Preview desk to see your choices, or Reset to restore the original room details. No account, downloads, or network access is required.

| Detail | Choices |
| --- | --- |
| Desk surface | Room default, oak grain, slate matte, soft rose |
| Task lamp | Follow room, always off, always on |
| Desk object | Heart mug, cactus, mini speaker, clear |
| Workstation | Laptop, retro terminal, sketchbook, clear |
| Buddy aura | None, soft glow, orbit stars, desk halo |

These 768 combinations are independent of room, weather, theme, clock, and character choices. Follow room preserves the original automatic night/day lamp behavior. The aura stays behind the selected character and does not modify imported skin pixels. The existing room artwork is restored by choosing Reset. Legacy settings without desk details continue to render the original default room; malformed or out-of-range selections are safely reset or clamped.

The ESP32 and simulator share the same RGB565 pixel-art drawing, existing buffers, and 2x integer expansion. Static accessory changes rebuild the cached backplate only when a selection changes; aura animation remains within the existing Buddy/weather dirty region. No new texture assets or network calls are introduced.
