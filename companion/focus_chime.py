"""Gentle three-note glass bell, independent of speech and media mixer."""
import io
import math
import struct
import wave

def chime_wave(volume):
    if type(volume) is not int or not 0 <= volume <= 100:
        raise ValueError("Invalid chime volume")
    rate = 22050
    frames = bytearray()
    for i in range(rate * 16 // 10):
        t, sample = i / rate, 0.0
        for note, freq in enumerate((523.251, 659.255, 783.991)):
            u = t - note * 0.21
            if 0 <= u <= 1.14:
                attack, tail = min(1, u / .035), min(1, (1.14-u)/.20)
                env = attack**2 * math.exp(-u * 3.6) * tail
                phase = 2*math.pi*freq*u
                sample += env * (math.sin(phase) + .17*math.exp(-u*7)*math.sin(phase*2.01) + .045*math.exp(-u*12)*math.sin(phase*3.98))
        value = int(max(-1, min(1, sample * volume * .0028)) * 32767)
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
