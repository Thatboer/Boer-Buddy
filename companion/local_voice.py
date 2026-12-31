"""Optional local Windows voice packs; pinned downloads, offline inference, no resident model."""
from __future__ import annotations

from array import array
import hashlib
import io
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import wave
import zipfile

from audio import AudioError, MAX_SECONDS, RATE
from windows_speech import WindowsSpeech

WHISPER_RELEASE = "https://github.com/ggml-org/whisper.cpp/releases/download/v1.8.3/whisper-bin-x64.zip"
PIPER_RELEASE = "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_windows_amd64.zip"
HF_WHISPER = "https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-base.en-q5_1.bin"
HF_VOICES = "https://huggingface.co/rhasspy/piper-voices/resolve/97f2183611472245675bc257b5849a85ad0e853e/en/en_US/"
STT = {"windows": "Windows speech (built-in)", "whisper": "Whisper Base English (local)"}
# Official v1.0 speaker IDs, documented in sherpa-onnx Kokoro model guide.
KOKORO_VOICES = {
    "kokoro_heart": (3, "Heart · US female (Kokoro)"),
    "kokoro_bella": (2, "Bella · US female (Kokoro)"),
    "kokoro_nova": (7, "Nova · US female (Kokoro)"),
    "kokoro_echo": (12, "Echo · US male (Kokoro)"),
    "kokoro_michael": (16, "Michael · US male (Kokoro)"),
    "kokoro_onyx": (17, "Onyx · US male (Kokoro)"),
    "kokoro_emma": (21, "Emma · UK female (Kokoro)"),
    "kokoro_george": (26, "George · UK male (Kokoro)"),
}
POCKET_VOICES = {
    "pocket_alba": "Alba · conversational (Pocket)",
    "pocket_anna": "Anna · conversational (Pocket)",
    "pocket_mary": "Mary · conversational (Pocket)",
    "pocket_vera": "Vera · conversational (Pocket)",
    "pocket_charles": "Charles · conversational (Pocket)",
    "pocket_michael": "Michael · conversational (Pocket)",
    "pocket_george": "George · conversational (Pocket)",
}
TTS = {"windows": "Windows voice (built-in)", **POCKET_VOICES, **{k: v[1] for k,v in KOKORO_VOICES.items()},
       "john": "John · US male (Piper)", "ljspeech": "LJ Speech · US female (Piper)"}
# Official Kyutai v4.0.1 runtime and only the explicitly ungated, no-cloning
# weights + vendor-defined voice embeddings, no arbitrary reference audio.
POCKET_RUNTIME = ("pocket-tts-4.0.1", "https://github.com/kyutai-labs/pocket-tts/releases/download/v4.0.1/pocket-tts-3.3.0-x86_64-pc-windows-msvc.zip", 7914990, "98753041f2e65744b989776f87bccb93f1f574a08afe1890c5427ec94cd6309c")
POCKET_EXE = "pocket-tts.exe"
POCKET_FOLDER = "pocket-english-2026-10"
POCKET_HF = "https://huggingface.co/kyutai/pocket-tts-without-voice-cloning/resolve/a7056f505a4a8ca72d8b5fb1440071d6f1a35739/languages/english_2026-10/"
POCKET_SHARED = (
    ("model.safetensors",POCKET_HF+"model.safetensors",219029196,"4c56cbd171c63e8a26ea61f5d48b8a0cd8f3c51f4652c0ab9a19bfcced8c931d"),
    ("tokenizer.json",POCKET_HF+"tokenizer.json",245020,"f498428e1eafee50492f7be13dc9bfafcfc12e508cd0eb1b01c92ecd5d8c6687"),
)
POCKET_PINS = {
    "pocket_alba": (6244152,"5850f417028fb2bf6de31e5e395e56ee7a21ac0e52ef31aebd4a6a2847d72e9c"),
    "pocket_anna": (7620408,"626a19a37e3cbf5cac1e6893748c3f0dd2081b26b1ce787ae0deb42cb1ddb7f6"),
    "pocket_mary": (5949240,"fc75f7c7cefa8c0b1957ac564037dfaac053dd067ceeffff27982f87314b5a35"),
    "pocket_vera": (6686520,"fe136ebb9c88b65803e73ab8fc04fcc7faaa5aa790559bdab3d2382826eea44a"),
    "pocket_charles": (6195000,"007c66f069aa3a564139974e5d4e1e1902ae95d91e76963bee64f4309a75cf8f"),
    "pocket_michael": (7128888,"9f6538650ed3b664ab847d05244f51f04db22ce7ea00e2b285f51d91d6308ce0"),
    "pocket_george": (5900088,"566330f66e20f95efd4fbea1e399e26dd84cf8e3ab1606e0114604e473dbc9fd"),
}
# Adapted from official v4.0.1 English config (paths localized; model/license
# details in docs/LOCAL-VOICE.md). No hf:// URLs, remote config or voice input.
POCKET_CONFIG = r"""
# english_2026-09_2 recipe (teacher and student on re-aligned Dora data, EMA weights) retrained with the training-loader fix
# for unaligned last words (#394): reads sentence-final numbers and years (#393).

weights_path: model.safetensors
weights_path_without_voice_cloning: model.safetensors
# Human evals preferred this model at 0.3 (equal WER/similarity/speech rate).
default_temperature: 0.3


# Replace characters that are absent from the training data.
replace_characters:
  '’': "'"
  '‘': "'"

flow_lm:
  insert_bos_before_voice: true
  dtype: float32
  flow:
    depth: 6
    dim: 512
  transformer:
    d_model: 1024
    hidden_scale: 4
    max_period: 10000
    num_heads: 16
    num_layers: 6
  lookup_table:
    dim: 1024
    n_bins: 4000
    tokenizer: tokenizers
    tokenizer_path: tokenizer.json
  #weights_path: final.safetensors

mimi:
  dtype: float32
  sample_rate: 24000
  inner_dim: 32
  outer_dim: 512
  channels: 1
  frame_rate: 12.5
  seanet:
    dimension: 512
    channels: 1
    n_filters: 64
    n_residual_layers: 1
    ratios:
    - 6
    - 5
    - 4
    kernel_size: 7
    residual_kernel_size: 3
    last_kernel_size: 3
    dilation_base: 2
    pad_mode: constant
    compress: 2
  transformer:
    d_model: 512
    num_heads: 8
    num_layers: 2
    layer_scale: 0.01
    context: 250
    dim_feedforward: 2048
    input_dimension: 512
    output_dimensions:
    - 512
  quantizer:
    dimension: 32
    output_dimension: 512
  #weights_path: codec.safetensors

"""
KOKORO_RUNTIME = ("sherpa-onnx-1.12.39", "https://github.com/k2-fsa/sherpa-onnx/releases/download/v1.12.39/sherpa-onnx-v1.12.39-win-x64-shared-MT-Release.tar.bz2", 23270427, "faf9ede03fa62dd3252bd06d890e7c0d348cdf198beb682c03b36a9165013343")
KOKORO_MODEL = ("kokoro-int8-v1.0", "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-int8-multi-lang-v1_0.tar.bz2", 132371493, "986f8279096a8feeba7debbb229c9d878cb52caed46ad53279b2a0557bf121d7")
# Upstream refreshed the same release asset on 2026-12-26. Old explicitly
# installed copies retain their verified file hashes; new installs use the new pin.
KOKORO_PREVIOUS_ARCHIVE_SHA256 = "72c347230107ef8a31098ec4d468a605244beef5f1ed00db97efa13518800653"
KOKORO_EXE = "sherpa-onnx-offline-tts.exe"
KOKORO_DIR = "kokoro-int8-multi-lang-v1_0"
KOKORO_REQUIRED = ("model.int8.onnx","voices.bin","tokens.txt","lexicon-us-en.txt","lexicon-gb-en.txt","lexicon-zh.txt","espeak-ng-data/phontab","LICENSE","README.md")
# Source releases and model cards are documented in docs/LOCAL-VOICE.md.
# Sizes and SHA-256 pins protect the complete archives/files, including config and card.
WHISPER = ("whisper-1.8.3", WHISPER_RELEASE, 3968674, "d824b1e37599f882b396e73f1ee0bfd5d0529f700314c48311dcbd00b803321d")
PIPER = ("piper-2023.11.14-2", PIPER_RELEASE, 22477236, "f3c58906402b24f3a96d92145f58acba6d86c9b5db896d207f78dc80811efcea")
WHISPER_MODEL = ("ggml-base.en-q5_1.bin", HF_WHISPER, 59721011, "4baf70dd0d7c4247ba2b81fafd9c01005ac77c2f9ef064e00dcf195d0e2fdd2f")
VOICE_PINS = {
    "john": ((63531379, "789c6c875726e627ddee93d51d8727859abe9c091c3d141591f4b83c2072e988"),
             (4965, "af60f177b6b550f3d7a302720c0fb89e7f94a82b5dca464775ef63b1c69ba09a"),
             (498, "a056da65cd70dcbda96fc3420fe8d3442dbf3c8b75f49cdf800a715b42e299d1")),
    "ljspeech": ((63531379, "6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22"),
                 (4972, "141d612cc0a95ed7efc1ca936b845c2364967f2e9217c5dbfcf69fc4d6c65860"),
                 (517, "fbee1529c89d36b3fe76d7e9f3f832dce17f44900a52d76a9bda735654766b4d")),
}

def voice_root():
    local = os.environ.get("LOCALAPPDATA")
    return (Path(local) if local else Path.home() / "AppData/Local") / "BOER-AI" / "voice-packs"

def bundled_voice_root():
    """Immutable package siblings, not PyInstaller extraction or user data."""
    if not getattr(sys,"frozen",False):return None
    candidate=Path(sys.executable).resolve().parent/"voice-packs"
    return candidate if candidate.is_dir() else None

def _asset_roots(root):
    package=bundled_voice_root()
    # Prefer shipped pinned assets; user cache remains optional explicit repair.
    if package is not None and package!=root:yield package
    yield root

def validate_selection(stt, tts):
    if stt not in STT or tts not in TTS:
        raise ValueError("Choose a listed microphone and voice backend")
    return {"stt": stt, "tts": tts}

def load_selection(root=None):
    path = Path(root or voice_root()) / "selection.json"
    try:
        if path.stat().st_size > 4096:
            raise ValueError("Invalid voice config")
        obj = json.loads(path.read_text(encoding="utf-8"))
        # A removed experimental voice never triggers a download or rewrites
        # the saved settings; retain the valid recognizer and safe Windows reply.
        if obj.get("tts") in ("pocket_marius","pocket_javert"):
            return validate_selection(obj["stt"],"windows")
        return validate_selection(obj["stt"], obj["tts"])
    except FileNotFoundError:
        # No previous settings: default to the bundled offline engines without
        # creating AppData or triggering any installation.
        bundle=bundled_voice_root()
        return {"stt":"whisper" if bundle and _whisper_ready(bundle) else "windows",
                "tts":"pocket_alba" if bundle and _pocket_ready("pocket_alba",bundle) else "windows"}
    except Exception:
        # Broken local settings must never prevent the default microphone.
        return {"stt": "windows", "tts": "windows"}

def save_selection(stt, tts, root=None):
    choices = validate_selection(stt, tts)
    base = Path(root or voice_root()); base.mkdir(parents=True, exist_ok=True)
    if stt == "whisper" and not whisper_available(base):
        raise ValueError("Install Whisper first, then save")
    if tts != "windows" and not tts_available(tts, base):
        raise ValueError("Install the selected neural voice first, then save")
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=base, delete=False) as f:
        tmp = Path(f.name)
        json.dump(choices, f)
    try:
        os.replace(tmp, base / "selection.json")
    finally:
        tmp.unlink(missing_ok=True)
    return choices

def voice_files(voice):
    if voice not in VOICE_PINS:
        raise ValueError("Unknown neural voice")
    model = f"en_US-{voice}-medium.onnx"
    return [(name, HF_VOICES + voice + "/medium/" + name, n, sha)
            for name,(n,sha) in zip((model, model+".json","MODEL_CARD"), VOICE_PINS[voice])]

def hash_file(path):
    h = hashlib.sha256()
    with open(path,"rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()

def download_file(spec, dest, opener=urlopen):
    """Only an explicit installer calls this. No model loading ever downloads."""
    _,url,size,digest=spec
    if urlsplit(url).scheme != "https":
        raise ValueError("Voice pack requires HTTPS")
    dest = Path(dest)
    h=hashlib.sha256(); total=0; deadline=time.monotonic()+600
    try:
        with opener(Request(url, headers={"User-Agent":"BOER-Buddy/Voice-Pack"}),timeout=30) as r, dest.open("xb") as out:
            if urlsplit(r.geturl()).scheme != "https":
                raise ValueError("Voice-pack download redirected away from HTTPS")
            while block:=r.read(1<<16):
                total += len(block)
                if total>size or time.monotonic()>deadline:
                    raise ValueError("Voice-pack download exceeded its limit")
                h.update(block);out.write(block)
        if total != size or h.hexdigest()!=digest:
            raise ValueError("Voice-pack checksum failed; retry later")
    except Exception:
        dest.unlink(missing_ok=True)
        raise

def extract_archive(archive, target):
    """Reject traversal, links, duplicates and implausibly large extraction."""
    total=0;seen=set()
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            path=PurePosixPath(info.filename.replace("\\","/"))
            if (path.is_absolute() or ".." in path.parts or not path.parts or
                any(":" in p or p.endswith((" ",".")) for p in path.parts) or
                stat.S_ISLNK(info.external_attr >> 16)):
                raise ValueError("Unsafe voice-pack archive")
            key=str(path).lower()
            if key in seen: raise ValueError("Duplicate voice-pack file")
            seen.add(key)
            total+=info.file_size
            if total>150*1024*1024: raise ValueError("Voice-pack archive too large")
            dest=target.joinpath(*path.parts)
            if info.is_dir():
                dest.mkdir(parents=True,exist_ok=True);continue
            dest.parent.mkdir(parents=True,exist_ok=True)
            with z.open(info) as src, dest.open("xb") as out: shutil.copyfileobj(src,out,1<<16)

def extract_tar_archive(archive,target):
    """Only regular files/directories, bounded sizes and unique safe paths."""
    total=0;seen=set()
    with tarfile.open(archive,"r:bz2") as tar:
        for info in tar:
            path=PurePosixPath(info.name.replace("\\","/"))
            if (path.is_absolute() or ".." in path.parts or not path.parts or
                any(":" in p or p.endswith((" ",".")) for p in path.parts) or
                not (info.isfile() or info.isdir())):
                raise ValueError("Unsafe voice-pack archive")
            key=str(path).lower()
            if key in seen:raise ValueError("Duplicate voice-pack file")
            seen.add(key);total+=info.size
            if len(seen)>5000 or total>250*1024*1024:raise ValueError("Voice-pack archive too large")
            dest=target.joinpath(*path.parts)
            if info.isdir():dest.mkdir(parents=True,exist_ok=True);continue
            dest.parent.mkdir(parents=True,exist_ok=True)
            with tar.extractfile(info) as src, dest.open("xb") as out:shutil.copyfileobj(src,out,1<<16)

def _extract_pack(archive,target,spec):
    if spec[1].endswith(".tar.bz2"):extract_tar_archive(archive,target)
    else:extract_archive(archive,target)

def _exe(dirpath,name):
    try:
        paths=list(Path(dirpath).rglob(name))
        return paths[0] if len(paths)==1 and paths[0].is_file() else None
    except OSError: return None

def _valid_file(path,spec,verify=False):
    try:
        return path.is_file() and path.stat().st_size==spec[2] and (not verify or hash_file(path)==spec[3])
    except OSError: return False

def _engine_ready(root,spec,exe,verify=False):
    directory=root/spec[0]
    try:
        marker=json.loads((directory/".installed.json").read_text(encoding="utf-8"))
        relative=marker.get("executable","")
        path=PurePosixPath(relative)
        ready=(marker.get("archive_sha256")==spec[3] and relative and not path.is_absolute() and ".." not in path.parts and path.name==exe and directory.joinpath(*path.parts).is_file())
        if ready and verify:
            current={p.relative_to(directory).as_posix():hash_file(p) for p in directory.rglob("*") if p.is_file() and p.suffix.lower() in (".exe",".dll")}
            ready=bool(current) and current==marker.get("binary_hashes")
        return ready
    except (OSError,ValueError,TypeError,AttributeError): return False

def _whisper_ready(base,verify=False):
    return _engine_ready(base,WHISPER,"whisper-cli.exe",verify) and _valid_file(base/"models"/WHISPER_MODEL[0],WHISPER_MODEL,verify)

def whisper_pack_root(root=None,verify=False):
    base=Path(root or voice_root())
    return next((path for path in _asset_roots(base) if _whisper_ready(path,verify)),None)

def whisper_available(root=None):
    return whisper_pack_root(root) is not None

def piper_available(voice,root=None):
    base=Path(root or voice_root())
    if voice not in VOICE_PINS:return False
    return _engine_ready(base,PIPER,"piper.exe") and all(
        _valid_file(base/"voices"/voice/spec[0],spec) for spec in voice_files(voice))

def _kokoro_model_ready(root,verify=False):
    directory=root/KOKORO_MODEL[0];model=directory/KOKORO_DIR
    try:
        marker=json.loads((directory/".installed.json").read_text(encoding="utf-8"))
        if marker.get("archive_sha256") not in (KOKORO_MODEL[3], KOKORO_PREVIOUS_ARCHIVE_SHA256) or not all((model/name).is_file() for name in KOKORO_REQUIRED):return False
        if not (model/"dict").is_dir():return False
        if verify:
            hashes={p.relative_to(directory).as_posix():hash_file(p) for p in model.rglob("*") if p.is_file()}
            return bool(hashes) and hashes==marker.get("file_hashes")
        return True
    except (OSError,ValueError,TypeError,AttributeError):return False

def kokoro_available(root=None,verify=False):
    base=Path(root or voice_root())
    return _engine_ready(base,KOKORO_RUNTIME,KOKORO_EXE,verify) and _kokoro_model_ready(base,verify)

def pocket_files(voice):
    size,sha=POCKET_PINS[voice]
    name=voice.removeprefix("pocket_")+".safetensors"
    return (*POCKET_SHARED,(name,POCKET_HF+"embeddings/"+name,size,sha))

def _pocket_ready(voice,base,verify=False):
    return voice in POCKET_VOICES and _engine_ready(base,POCKET_RUNTIME,POCKET_EXE,verify) and all(
        _valid_file(base/POCKET_FOLDER/spec[0],spec,verify) for spec in pocket_files(voice))

def pocket_pack_root(voice,root=None,verify=False):
    base=Path(root or voice_root())
    return next((path for path in _asset_roots(base) if _pocket_ready(voice,path,verify)),None)

def pocket_available(voice,root=None,verify=False):
    return pocket_pack_root(voice,root,verify) is not None

def tts_available(voice,root=None):
    if voice=="windows":return True
    if voice in POCKET_VOICES:return pocket_available(voice,root)
    return kokoro_available(root) if voice in KOKORO_VOICES else piper_available(voice,root)

def _install_kokoro_model(root):
    if _kokoro_model_ready(root,True):return
    with tempfile.TemporaryDirectory(prefix=".install-",dir=root) as work:
        stage=Path(work);archive=stage/"download.tar.bz2";data=stage/"contents";data.mkdir()
        download_file(KOKORO_MODEL,archive);extract_tar_archive(archive,data)
        model=data/KOKORO_DIR
        if not all((model/name).is_file() for name in KOKORO_REQUIRED) or not (model/"dict").is_dir():
            raise ValueError("Kokoro model files missing")
        hashes={p.relative_to(data).as_posix():hash_file(p) for p in model.rglob("*") if p.is_file()}
        (data/".installed.json").write_text(json.dumps({"archive_sha256":KOKORO_MODEL[3],"file_hashes":hashes}),encoding="utf-8")
        dest=root/KOKORO_MODEL[0]
        if dest.exists():
            if _kokoro_model_ready(root,True):return
            os.replace(dest,root/(KOKORO_MODEL[0]+".old-"+str(time.time_ns())))
        os.replace(data,dest)

def _install_engine(root,spec,exe):
    if _engine_ready(root,spec,exe,True): return
    with tempfile.TemporaryDirectory(prefix=".install-",dir=root) as work:
        stage=Path(work); archive=stage/"download.zip"; data=stage/"contents";data.mkdir()
        download_file(spec,archive);_extract_pack(archive,data,spec)
        executable=_exe(data,exe)
        if not executable:raise ValueError("Voice-pack executable missing")
        binary_hashes={p.relative_to(data).as_posix():hash_file(p) for p in data.rglob("*") if p.is_file() and p.suffix.lower() in (".exe",".dll")}
        (data/".installed.json").write_text(json.dumps({"archive_sha256":spec[3],"executable":executable.relative_to(data).as_posix(),"binary_hashes":binary_hashes}),encoding="utf-8")
        dest=root/spec[0]
        if dest.exists():
            if _engine_ready(root,spec,exe,True):return
            # Preserve an interrupted/corrupt old install, never overwrite arbitrary files.
            backup=root/(spec[0]+".old-"+str(time.time_ns()))
            os.replace(dest,backup)
        os.replace(data,dest)

def _install_file(folder,spec):
    folder.mkdir(parents=True,exist_ok=True)
    dest=folder/spec[0]
    if _valid_file(dest,spec,True):return
    with tempfile.TemporaryDirectory(prefix=".install-",dir=folder) as work:
        source=Path(work)/spec[0];download_file(spec,source)
        os.replace(source,dest)

def install(stt,tts,root=None):
    validate_selection(stt,tts)
    base=Path(root or voice_root());base.mkdir(parents=True,exist_ok=True)
    if stt=="whisper" and whisper_pack_root(base,True) is None:
        _install_engine(base,WHISPER,"whisper-cli.exe");_install_file(base/"models",WHISPER_MODEL)
    if tts in POCKET_VOICES:
        if pocket_pack_root(tts,base,True) is None:
            _install_engine(base,POCKET_RUNTIME,POCKET_EXE)
            for spec in pocket_files(tts):_install_file(base/POCKET_FOLDER,spec)
    elif tts in KOKORO_VOICES:
        _install_engine(base,KOKORO_RUNTIME,KOKORO_EXE);_install_kokoro_model(base)
    elif tts!="windows":
        _install_engine(base,PIPER,"piper.exe")
        for spec in voice_files(tts):_install_file(base/"voices"/tts,spec)
    return save_selection(stt,tts,base)

def estimated_download(stt,tts,root=None):
    base=Path(root or voice_root());n=0
    if stt=="whisper" and whisper_pack_root(base) is None:
        if not _engine_ready(base,WHISPER,"whisper-cli.exe"):n+=WHISPER[2]
        if not _valid_file(base/"models"/WHISPER_MODEL[0],WHISPER_MODEL):n+=WHISPER_MODEL[2]
    if tts in POCKET_VOICES:
        if pocket_pack_root(tts,base) is None:
            if not _engine_ready(base,POCKET_RUNTIME,POCKET_EXE):n+=POCKET_RUNTIME[2]
            for spec in pocket_files(tts):
                if not _valid_file(base/POCKET_FOLDER/spec[0],spec):n+=spec[2]
    elif tts in KOKORO_VOICES:
        if not _engine_ready(base,KOKORO_RUNTIME,KOKORO_EXE):n+=KOKORO_RUNTIME[2]
        if not _kokoro_model_ready(base):n+=KOKORO_MODEL[2]
    elif tts!="windows":
        if not _engine_ready(base,PIPER,"piper.exe"):n+=PIPER[2]
        for spec in voice_files(tts):
            if not _valid_file(base/"voices"/tts/spec[0],spec):n+=spec[2]
    return n

def wave_bytes(samples):
    out=io.BytesIO()
    with wave.open(out,"wb") as w:
        w.setparams((1,2,RATE,0,"NONE",""));w.writeframes(samples)
    return out.getvalue()

def has_signal(samples):
    # Refuse sub-quarter-second input and near-silence to reduce hallucinations.
    if len(samples)<RATE//2 or len(samples)%2:return False
    values=array("h");values.frombytes(samples)
    win=RATE//50;voiced=0
    for i in range(0,len(values),win):
        chunk=values[i:i+win]
        if chunk and sum(v*v for v in chunk)/len(chunk)>=60*60 and max(abs(v) for v in chunk)>=180:
            voiced+=1
            if voiced>=4:return True
    return False

def clean_transcript(text):
    text=" ".join(text.split())
    # Common non-speech tags are not user commands.
    if re.fullmatch(r"[\[(].+[\])]",text):return ""
    return text[:768]

class LocalSpeech:
    """Same Speech interface as WindowsSpeech; model subprocesses exit after use."""
    def __init__(self,root=None,windows=None,runner=subprocess.run,selection_override=None,synthetic_diagnostics=False):
        self.root=Path(root or voice_root());self.windows=windows or WindowsSpeech();self.run=runner
        self.selection_override=validate_selection(**selection_override) if selection_override is not None else None
        self.last_error=""
        self.synthetic_diagnostics=synthetic_diagnostics

    def selection(self): return self.selection_override or load_selection(self.root)
    def voice_preferences(self):
        cfg=self.selection()
        return {"supported": True, "selected": cfg["tts"],
                "voices": [{"id": voice, "ready": tts_available(voice, self.root)}
                           for voice in POCKET_VOICES]}

    def pocket_choice(self, voice, preview=False):
        if voice not in POCKET_VOICES:
            raise AudioError("Choose one of the seven included voices")
        if not tts_available(voice, self.root):
            raise AudioError("Voice files unavailable; extract the full current ZIP")
        current=self.selection()
        if preview:
            return LocalSpeech(self.root, self.windows, self.run,
                               selection_override={"stt":current["stt"],"tts":voice})
        try:
            save_selection(current["stt"],voice,self.root)
        except (ValueError,OSError) as error:
            raise AudioError("Could not save voice; check installed packs in PC Manager") from error
        return self.voice_preferences()

    def backend_status(self):
        cfg=self.selection()
        stt=("Whisper Base English" if whisper_available(self.root) else "Whisper unavailable") if cfg["stt"]=="whisper" else "Windows speech"
        tts=TTS[cfg["tts"]].replace(" · "," / ") if cfg["tts"]!="windows" and tts_available(cfg["tts"],self.root) else "Windows voice"
        issue="Local voice pack incomplete; open PC Manager Voice" if ((cfg["stt"]=="whisper" and stt=="Whisper unavailable") or (cfg["tts"]!="windows" and tts=="Windows voice")) else self.last_error
        return {"stt_engine":stt,"tts_engine":tts,"voice_pack_error":issue}

    def probe(self):
        cfg=self.selection()
        if cfg["stt"]=="whisper":
            if not whisper_available(self.root):raise AudioError("Whisper pack incomplete; reinstall in PC Manager Voice")
            return {"recognizers":["en-US"],"voices":[]}
        return self.windows.probe()

    def transcribe(self,samples):
        if not 0<len(samples)<=RATE*MAX_SECONDS*2 or len(samples)%2:
            raise AudioError("Invalid recording length")
        if not has_signal(samples):return ""
        cfg=self.selection()
        if cfg["stt"]!="whisper":
            return self.windows.transcribe(samples)
        assets=whisper_pack_root(self.root,True)
        if assets is None:
            raise AudioError("Whisper pack incomplete or corrupt; reinstall in PC Manager Voice or select Windows speech")
        exe=_exe(assets/WHISPER[0],"whisper-cli.exe");model=assets/"models"/WHISPER_MODEL[0]
        try:
            # v1.8.3 defaults output basename to the input filename. With stdin (-),
            # that disables the stdout segment callback unless an output format is set.
            # Supply a non-stdin basename without any output-format flags: the callback
            # stays enabled and upstream creates no transcript/audio files.
            result=self.run([str(exe),"-m",str(model),"-f","-","-of","boer-no-file-output","-l","en","-t",str(min(4,os.cpu_count() or 1)),
                "-ng","-np","-nt","-nf"],input=wave_bytes(samples),stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                cwd=exe.parent,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=38,check=True)
            diagnostics=result.stderr.decode("utf-8",errors="replace")
            if self.synthetic_diagnostics:
                print(f"Whisper synthetic fixture stderr: {diagnostics[-800:]!r}; stdout bytes={len(result.stdout)}",flush=True)
            # The upstream CLI can exit 0 when it skips an unreadable input.
            if "failed to read audio file" in diagnostics.lower() or "failed to open audio data" in diagnostics.lower():
                raise AudioError("Whisper could not read WAV input")
            self.last_error=""
            return clean_transcript(result.stdout.decode("utf-8",errors="replace"))
        except Exception as error:
            self.last_error="Whisper unavailable; retry or choose Windows speech in PC Manager"
            raise AudioError(self.last_error) from error

    def synthesize(self,text):
        cfg=self.selection();chosen=cfg["tts"]
        if chosen=="windows":return self.windows.synthesize(text)
        if chosen in POCKET_VOICES:return self.synthesize_pocket(chosen,text)
        if chosen in KOKORO_VOICES:return self.synthesize_kokoro(chosen,text)
        if not piper_available(chosen,self.root) or not _engine_ready(self.root,PIPER,"piper.exe",True) or not all(_valid_file(self.root/"voices"/chosen/spec[0],spec,True) for spec in voice_files(chosen)):
            self.last_error="Neural voice unavailable; using Windows voice"
            return self.windows.synthesize(text)
        exe=_exe(self.root/PIPER[0],"piper.exe")
        model=self.root/"voices"/chosen/voice_files(chosen)[0][0]
        try:
            with tempfile.TemporaryDirectory(prefix="boer-speech-") as folder:
                output=Path(folder)/"spoken.wav"
                # TTS output is a short-lived local WAV; microphone input is never written.
                self.run([str(exe),"--model",str(model),"--config",str(model)+".json","--output_file",str(output)],
                    input=(" ".join(text[:400].split())+"\n").encode("utf-8"),stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                    cwd=exe.parent,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=38,check=True)
                if not 44<=output.stat().st_size<=12*1024*1024:raise ValueError("Invalid speech output")
                data=output.read_bytes()
            with wave.open(io.BytesIO(data),"rb") as src:
                if src.getsampwidth()!=2 or src.getnchannels() not in (1,2) or not src.getnframes():
                    raise ValueError("Invalid neural WAV")
            self.last_error=""
            return data
        except Exception:
            self.last_error="Neural voice failed; using Windows voice"
            return self.windows.synthesize(text)

    def synthesize_pocket(self,chosen,text):
        assets=pocket_pack_root(chosen,self.root,True)
        if assets is None:
            self.last_error="Pocket voice pack incomplete; using Windows voice"
            return self.windows.synthesize(text)
        exe=_exe(assets/POCKET_RUNTIME[0],POCKET_EXE)
        model=assets/POCKET_FOLDER
        voice=model/pocket_files(chosen)[-1][0]
        try:
            with tempfile.TemporaryDirectory(prefix="boer-speech-") as folder:
                output=Path(folder)/"spoken.wav"
                cfg=Path(folder)/"local.yaml"
                # Absolute, application-owned local model paths, safely JSON
                # quoted (valid YAML scalars). No implicit network resolution.
                raw=POCKET_CONFIG.replace("model.safetensors",json.dumps(str(model/"model.safetensors"))).replace("tokenizer.json",json.dumps(str(model/"tokenizer.json")))
                cfg.write_text(raw,encoding="utf-8")
                env=dict(os.environ,HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",
                         RAYON_NUM_THREADS=str(min(4,os.cpu_count() or 1)),OMP_NUM_THREADS="4",MKL_NUM_THREADS="4")
                self.run([str(exe),"generate","--config",str(cfg),"--voice",str(voice),"--output-path",str(output),
                          "--quantize","--text="+" ".join(text[:400].split())],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                         cwd=model,env=env,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=60,check=True)
                if not 44<=output.stat().st_size<=12*1024*1024:raise ValueError("Invalid speech output")
                data=output.read_bytes()
            with wave.open(io.BytesIO(data),"rb") as src:
                if src.getsampwidth()!=2 or src.getnchannels()!=1 or not src.getnframes():raise ValueError("Invalid Pocket WAV")
            self.last_error=""
            return data
        except Exception:
            self.last_error="Pocket voice failed; using Windows voice"
            return self.windows.synthesize(text)

    def synthesize_kokoro(self,chosen,text):
        if not kokoro_available(self.root,True):
            self.last_error="Kokoro voice pack incomplete; using Windows voice"
            return self.windows.synthesize(text)
        exe=_exe(self.root/KOKORO_RUNTIME[0],KOKORO_EXE)
        model=self.root/KOKORO_MODEL[0]/KOKORO_DIR
        sid=KOKORO_VOICES[chosen][0]
        lexicon="lexicon-gb-en.txt" if sid>=20 else "lexicon-us-en.txt"
        try:
            with tempfile.TemporaryDirectory(prefix="boer-speech-") as folder:
                output=Path(folder)/"spoken.wav"
                args=[str(exe),"--debug=0",f"--kokoro-model={model/'model.int8.onnx'}",
                      f"--kokoro-voices={model/'voices.bin'}",f"--kokoro-tokens={model/'tokens.txt'}",
                      f"--kokoro-data-dir={model/'espeak-ng-data'}",
                      f"--kokoro-lexicon={model/lexicon},{model/'lexicon-zh.txt'}",f"--kokoro-dict-dir={model/'dict'}",
                      f"--num-threads={min(4,os.cpu_count() or 1)}",f"--sid={sid}",f"--output-filename={output}",
                      "--"," ".join(text[:400].split())]
                # Argument list (not shell); -- prevents response text being treated as switches.
                self.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=exe.parent,
                         creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),timeout=60,check=True)
                if not 44<=output.stat().st_size<=12*1024*1024:raise ValueError("Invalid speech output")
                data=output.read_bytes()
            with wave.open(io.BytesIO(data),"rb") as src:
                if src.getsampwidth()!=2 or src.getnchannels()!=1 or not src.getnframes():raise ValueError("Invalid Kokoro WAV")
            self.last_error=""
            return data
        except Exception:
            self.last_error="Kokoro voice failed; using Windows voice"
            return self.windows.synthesize(text)

    def play_audio(self,data):return self.windows.play_audio(data)


def build_voice_bundle(root):
    """Explicit release-build step: stage verified assets, without preferences."""
    base=Path(root).resolve();base.mkdir(parents=True,exist_ok=True)
    _install_engine(base,WHISPER,"whisper-cli.exe");_install_file(base/"models",WHISPER_MODEL)
    _install_engine(base,POCKET_RUNTIME,POCKET_EXE)
    for voice in POCKET_VOICES:
        for spec in pocket_files(voice):_install_file(base/POCKET_FOLDER,spec)
    assert _whisper_ready(base,True)
    assert all(_pocket_ready(voice,base,True) for voice in POCKET_VOICES)
    assert not (base/"selection.json").exists()
    size=sum(p.stat().st_size for p in base.rglob("*") if p.is_file())
    print(f"Built verified offline voice bundle: {size:,} bytes; seven voices and Whisper",flush=True)

def self_test(root=None,bundle_only=False):
    """Offline after explicit CI install, use synthesized fixture only (no mic)."""
    import audioop
    base=Path(root or voice_root())
    previous=load_selection(base)
    bundle=bundled_voice_root()
    if bundle_only:
        assert bundle is not None and not base.exists(),"Fresh profile must have no copied model/settings directory"
        assert previous=={"stt":"whisper","tts":"pocket_alba"},previous
        assert whisper_pack_root(base,True)==bundle
        for voice in POCKET_VOICES:
            assert pocket_pack_root(voice,base,True)==bundle
            assert estimated_download("whisper",voice,base)==0
    # The shipped conversational voices are tested with the creator question.
    # Optional legacy engines are a separate compatibility smoke test, not
    # a benchmark of Whisper's ability to disambiguate short homophones.
    # A longer utterance with an exact multi-word expectation verifies real
    # synthesis and recognition without misclassifying Piper's "made you"
    # pronunciation as a packaging failure.
    outputs=[]
    try:
        voices=tuple(POCKET_VOICES) if bundle_only else ("john","ljspeech",*KOKORO_VOICES,*POCKET_VOICES)
        for voice in voices:
            pocket = voice in POCKET_VOICES
            phrase = ("Who made you? I am asking about my desktop companion." if pocket
                      else "I am asking about my desktop companion.")
            expected = ("who made you" if pocket else "i am asking about my desktop companion")
            if bundle_only:
                engine=LocalSpeech(base,synthetic_diagnostics=True,selection_override=None if voice=="pocket_alba" else {"stt":"whisper","tts":voice})
            else:
                save_selection("whisper",voice,base)
                engine=LocalSpeech(base,synthetic_diagnostics=True)
            started=time.monotonic()
            data=engine.synthesize(phrase)
            assert not engine.last_error,engine.last_error
            with wave.open(io.BytesIO(data),"rb") as w:
                count=w.getnframes();rate=w.getframerate();channels=w.getnchannels()
                assert count>rate and channels==1 and w.getsampwidth()==2
                samples=w.readframes(count)
            outputs.append(hashlib.sha256(data).hexdigest())
            pcm,_=audioop.ratecv(samples,2,1,rate,RATE,None)
            print(f"Synthetic {voice}: PCM {len(pcm)//2} samples at {RATE} Hz; signal={has_signal(pcm)}",flush=True)
            text=engine.transcribe(pcm)
            normalized=" ".join(re.findall(r"[a-z]+",text.lower()))
            assert expected in normalized, f"Unexpected transcript for {voice}: {text!r}"
            assert engine.transcribe(b"\0\0"*RATE)==""
            print(f"PASS local {voice} TTS -> Whisper transcript {text!r}; {time.monotonic()-started:.2f}s",flush=True)
        assert len(set(outputs))==len(outputs),"Each selected voice must produce different audio"
        if bundle_only:print("PASS fresh profile: default Alba + Whisper, seven shipped voices, zero extra download and no AppData copies",flush=True)
    finally:
        if bundle_only:
            assert not base.exists(),"Bundled voice use must not create settings or duplicate models in AppData"
        else:save_selection(**previous,root=base)
    if bundle_only:
        # A separate temporary preferences profile exercises actual packaged
        # model discovery and selection without altering the fresh-profile test.
        with tempfile.TemporaryDirectory(prefix="boer-voice-preferences-") as folder:
            engine=LocalSpeech(Path(folder))
            prefs=engine.voice_preferences()
            assert prefs["selected"]=="pocket_alba" and all(v["ready"] for v in prefs["voices"])
            for voice in POCKET_VOICES:
                result=engine.pocket_choice(voice)
                assert result["selected"]==voice and engine.selection()["stt"]=="whisper"
            preview=engine.pocket_choice("pocket_alba",preview=True)
            assert preview.selection()["tts"]=="pocket_alba" and engine.selection()["tts"]=="pocket_george"
            print("PASS packaged panel voice choices: seven ready, STT preserved, preview does not save",flush=True)

