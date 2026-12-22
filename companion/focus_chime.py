"""Gentle two-note PCM chime, independent of speech and media mixer."""
import io
import math
import struct
import wave

def chime_wave(volume):
    if type(volume) is not int or not 0 <= volume <= 100:
        raise ValueError("Invalid chime volume")
    rate = 22050
    frames = bytearray()
    for i in range(rate * 7 // 10):
        t, sample = i / rate, 0.0
        for note, freq in enumerate((523.251, 659.255)):
            u = t - note * 0.20
            if 0 <= u <= .48:
                env = min(1, u / .015) * math.exp(-u * 9) * min(1, (.48-u)/.04)
                sample += env * (math.sin(2*math.pi*freq*u) + .12*math.sin(4*math.pi*freq*u))
        value = int(max(-1, min(1, sample * volume * .0032)) * 32767)
        frames.extend(struct.pack("<h", value))
    result = io.BytesIO()
    with wave.open(result, "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", ""))
        out.writeframes(frames)
    return result.getvalue()

def play_chime(volume):
    data = chime_wave(volume)
    if volume == 0:
        return
    import sys
    if sys.platform == "win32":
        import winsound
        winsound.PlaySound(data, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
    else:
        import sounddevice as sd
        with wave.open(io.BytesIO(data), "rb") as wav:
            with sd.RawOutputStream(samplerate=wav.getframerate(), channels=1, dtype="int16") as stream:
                stream.write(wav.readframes(wav.getnframes()))
