"""Exercise installed Windows speech without accessing a real microphone."""
import io
import sys
import wave
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"companion"))
from windows_speech import WindowsSpeech
speech=WindowsSpeech()
capabilities=speech.probe()
print("Installed Windows voices and languages:", capabilities, flush=True)
if not capabilities.get("voices"):
    print("SKIP: Windows runner has no installed TTS voice.")
    sys.exit(0)
data=speech.synthesize("Hello. This is a BOER voice test.")
with wave.open(io.BytesIO(data)) as src:
    assert src.getsampwidth()==2 and src.getnframes()>1000
    assert src.getnchannels() in (1,2)
print("PASS: native Windows speech synthesized valid PCM WAV.",flush=True)
if not capabilities.get("recognizers"):
    print("SKIP: no installed speech recognizer on this runner.")
    sys.exit(0)
from array import array
with wave.open(io.BytesIO(data)) as src:
    n=src.getnchannels()
    samples=array('h',src.readframes(src.getnframes()))
    rate=src.getframerate()
mono=array('h',(samples[i] for i in range(0,len(samples),n)))
from audioop import ratecv
sample=ratecv(mono.tobytes(),2,1,rate,16000,None)[0]
import subprocess
try:
    text=speech.transcribe(sample)
except subprocess.CalledProcessError as error:
    # Fixed, synthetic CI phrase only: log the OS error rather than a long encoded script.
    print(error.stderr.decode("utf-8",errors="replace")[:4000],flush=True)
    raise RuntimeError("Native Windows recognition failed") from None
assert isinstance(text,str)
print("Native speech recognizer returned:",repr(text),flush=True)
