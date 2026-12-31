"""Explicit download and offline voice tests. No mic or provider account required."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"companion"))
import local_voice as m
from audio import AudioError, RATE

class Reply(io.BytesIO):
    def geturl(self):return "https://test.example/model"
class LocalVoiceTests(unittest.TestCase):
    def test_sha_and_length_and_redirect_validation(self):
        good=b"test model"
        spec=("model","https://official.example/model",len(good),hashlib.sha256(good).hexdigest())
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"model"
            m.download_file(spec,dest,lambda *_a,**_k:Reply(good))
            self.assertEqual(dest.read_bytes(),good);dest.unlink()
            for bad in (b"not model",good+b"x"):
                with self.assertRaises(ValueError):
                    m.download_file(spec,dest,lambda *_a,**_k:Reply(bad))
                self.assertFalse(dest.exists())
            class Insecure(Reply):
                def geturl(self):return "http://test.example/model"
            with self.assertRaises(ValueError):m.download_file(spec,dest,lambda *_a,**_k:Insecure(good))
            self.assertFalse(dest.exists())

    def test_archive_rejects_traversal_and_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);archive=root/"bad.zip"
            for name in ("../unsafe.exe","C:/unsafe.exe","/unsafe.exe"):
                with zipfile.ZipFile(archive,"w") as z:z.writestr(name,b"malicious")
                with self.assertRaises(ValueError):m.extract_archive(archive,root/"out")
            self.assertFalse((root/"unsafe.exe").exists())
            info=zipfile.ZipInfo("symlink");info.external_attr=(0o120777 << 16)
            with zipfile.ZipFile(archive,"w") as z:z.writestr(info,b"../target")
            with self.assertRaises(ValueError):m.extract_archive(archive,root/"out")

    def test_settings_default_no_network_and_missing_pack(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(m,"download_file") as download:
            root=Path(tmp)
            self.assertEqual(m.load_selection(root),{"stt":"windows","tts":"windows"})
            speech=m.LocalSpeech(root,windows=Mock())
            self.assertEqual(speech.backend_status()["stt_engine"],"Windows speech")
            self.assertEqual(speech.transcribe(b"\0\0"*RATE),"")
            self.assertEqual(m.estimated_download("whisper","john",root),m.WHISPER[2]+m.WHISPER_MODEL[2]+m.PIPER[2]+sum(x[2] for x in m.voice_files("john")))
            with self.assertRaisesRegex(ValueError,"Install Whisper"):m.save_selection("whisper","windows",root)
            with self.assertRaises(ValueError):m.save_selection("arbitrary","windows",root)
            self.assertEqual(m.save_selection("windows","windows",root),m.load_selection(root))
            download.assert_not_called()

    def test_whisper_uses_wav_stdin_cpu_and_no_download(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(m,"download_file") as download:
            root=Path(tmp);exe=root/"whisper-cli.exe"
            runner=Mock(return_value=Mock(stdout=b"  Who made you? \n",stderr=b"read_audio_data: read 32044 bytes from stdin"))
            speech=m.LocalSpeech(root,windows=Mock(),runner=runner)
            with patch.object(speech,"selection",return_value={"stt":"whisper","tts":"windows"}),patch.object(m,"whisper_available",return_value=True),patch.object(m,"_engine_ready",return_value=True),patch.object(m,"_exe",return_value=exe),patch.object(m,"_valid_file",return_value=True):
                samples=(b"\x00\x03\x00\xfd")*(RATE//2)
                self.assertEqual(speech.transcribe(samples),"Who made you?")
                args=runner.call_args.args[0];cfg=runner.call_args.kwargs
                self.assertIn("-ng",args);self.assertEqual(args[args.index("-f")+1],"-")
                self.assertEqual(args[args.index("-l")+1],"en")
                # Upstream v1.8.3 stdin must not also be the default output
                # basename: that disables its segment callback. No output
                # format can be enabled, otherwise it would write a file.
                self.assertNotEqual(args[args.index("-of")+1],"-")
                self.assertTrue(set(args).isdisjoint({"-otxt","-ovtt","-osrt","-owts","-ocsv","-oj","-ojf","-olrc"}))
                self.assertLessEqual(int(args[args.index("-t")+1]),4)
                with wave.open(io.BytesIO(cfg["input"]),"rb") as w:
                    self.assertEqual(w.getframerate(),RATE)
                    self.assertEqual(w.readframes(RATE),samples)
                self.assertEqual(speech.transcribe(b"\0\0"*RATE),"")
                self.assertEqual(runner.call_count,1)
                runner.return_value=Mock(stdout=b"",stderr=b"error: failed to read audio file '-'")
                with self.assertRaisesRegex(AudioError,"Whisper unavailable"):speech.transcribe(samples)
                runner.side_effect=subprocess.TimeoutExpired("whisper",38)
                with self.assertRaisesRegex(AudioError,"Whisper unavailable"):speech.transcribe(samples)
            download.assert_not_called()

    def test_kokoro_tar_valid_and_rejects_unsafe_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            archive=root/"fixture.tar.bz2"
            for path,kind in (("../traversal",tarfile.REGTYPE),("C:/unsafe",tarfile.REGTYPE),("link",tarfile.SYMTYPE),("hard",tarfile.LNKTYPE)):
                with tarfile.open(archive,"w:bz2") as tar:
                    entry=tarfile.TarInfo(path);entry.type=kind
                    if kind!=tarfile.REGTYPE:entry.linkname="../outside"
                    tar.addfile(entry)
                with self.assertRaises(ValueError):m.extract_tar_archive(archive,root/"out")
            with tarfile.open(archive,"w:bz2") as tar:
                entry=tarfile.TarInfo("model/tokens.txt");entry.size=3;tar.addfile(entry,io.BytesIO(b"abc"))
            m.extract_tar_archive(archive,root/"safe")
            self.assertEqual((root/"safe/model/tokens.txt").read_bytes(),b"abc")

    def test_kokoro_shared_pack_selection_and_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertEqual(m.estimated_download("windows","kokoro_heart",root),m.KOKORO_RUNTIME[2]+m.KOKORO_MODEL[2])
            self.assertEqual(m.estimated_download("windows","kokoro_onyx",root),m.estimated_download("windows","kokoro_heart",root))
            with self.assertRaisesRegex(ValueError,"Install the selected"):m.save_selection("windows","kokoro_heart",root)
            model=root/m.KOKORO_MODEL[0]/m.KOKORO_DIR
            for name in m.KOKORO_REQUIRED:
                f=model/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b"fixture")
            (model/"dict").mkdir()
            directory=root/m.KOKORO_MODEL[0]
            hashes={f.relative_to(directory).as_posix():m.hash_file(f) for f in model.rglob("*") if f.is_file()}
            (directory/".installed.json").write_text(json.dumps({"archive_sha256":m.KOKORO_MODEL[3],"file_hashes":hashes}))
            with patch.object(m,"_engine_ready",return_value=True),patch.object(m,"download_file") as download:
                for voice in m.KOKORO_VOICES:
                    self.assertTrue(m.tts_available(voice,root))
                    self.assertEqual(m.estimated_download("windows",voice,root),0)
                    self.assertEqual(m.save_selection("windows",voice,root)["tts"],voice)
                self.assertTrue(m.kokoro_available(root,True))
                marker=directory/".installed.json"
                marker.write_text(json.dumps({"archive_sha256":m.KOKORO_PREVIOUS_ARCHIVE_SHA256,"file_hashes":hashes}))
                self.assertTrue(m.kokoro_available(root,True))
                marker.write_text(json.dumps({"archive_sha256":"untrusted","file_hashes":hashes}))
                self.assertFalse(m.kokoro_available(root,True))
                marker.write_text(json.dumps({"archive_sha256":m.KOKORO_PREVIOUS_ARCHIVE_SHA256,"file_hashes":hashes}))
                (model/"voices.bin").write_bytes(b"corrupt")
                self.assertFalse(m.kokoro_available(root,True));download.assert_not_called()

    def test_kokoro_voice_id_no_switch_injection_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);exe=root/"sherpa-onnx-offline-tts.exe";windows=Mock()
            captured=[]
            def runner(args,**kwargs):
                captured.append(args)
                output=Path(next(v.split("=",1)[1] for v in args if v.startswith("--output-filename=")))
                self.assertTrue(output.parent.is_dir())
                output.write_bytes(m.wave_bytes(b"\x01\x00"*RATE))
            speech=m.LocalSpeech(root,windows=windows,runner=runner,selection_override={"stt":"windows","tts":"kokoro_george"})
            with patch.object(m,"kokoro_available",return_value=True),patch.object(m,"_exe",return_value=exe),patch.object(m,"download_file") as download:
                data=speech.synthesize("--help")
                self.assertTrue(data.startswith(b"RIFF"))
                args=captured[0]
                self.assertIn("--sid=26",args);self.assertTrue(any("lexicon-gb-en.txt" in arg for arg in args))
                self.assertEqual(args[-2:],["--","--help"])
                out=Path(next(v.split("=",1)[1] for v in args if v.startswith("--output-filename=")))
                self.assertFalse(out.exists())
                windows.synthesize.assert_not_called();download.assert_not_called()

    def test_pocket_shared_model_sizes_explicit_install_and_no_cloning(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);selected="pocket_alba"
            total=m.POCKET_RUNTIME[2]+sum(v[2] for v in m.pocket_files(selected))
            self.assertEqual(m.estimated_download("windows",selected,root),total)
            self.assertIn("without-voice-cloning",m.POCKET_SHARED[0][1])
            self.assertEqual(list(m.POCKET_VOICES),["pocket_alba","pocket_anna","pocket_mary","pocket_vera","pocket_charles","pocket_michael","pocket_george"])
            self.assertEqual(set(m.POCKET_VOICES),set(m.POCKET_PINS))
            for v in m.POCKET_VOICES:
                self.assertEqual(m.pocket_files(v)[-1][0],v.removeprefix("pocket_")+".safetensors")
                self.assertEqual(m.estimated_download("windows",v,root),m.POCKET_RUNTIME[2]+sum(f[2] for f in m.pocket_files(v)))
            for removed in ("pocket_marius","pocket_javert"):
                with self.assertRaises(ValueError):m.validate_selection("whisper",removed)
                config=root/"selection.json";old=json.dumps({"stt":"whisper","tts":removed});config.write_text(old)
                self.assertEqual(m.load_selection(root),{"stt":"whisper","tts":"windows"})
                self.assertEqual(config.read_text(),old)
            with self.assertRaisesRegex(ValueError,"Install the selected"):m.save_selection("windows",selected,root)
            with patch.object(m,"_engine_ready",return_value=True),patch.object(m,"_valid_file",side_effect=lambda p,s,*a:s in m.POCKET_SHARED):
                for v in m.POCKET_VOICES:self.assertEqual(m.estimated_download("windows",v,root),m.POCKET_PINS[v][0])

    def test_pocket_uses_local_config_safe_args_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);exe=root/"pocket-tts.exe";windows=Mock();captured=[]
            def runner(args,**kwargs):
                captured.append(args)
                config=Path(args[args.index("--config")+1]);body=config.read_text()
                self.assertNotIn("hf://",body);self.assertNotIn("https://",body)
                self.assertIn("model.safetensors",body);self.assertIn("tokenizer.json",body)
                self.assertEqual(kwargs["env"]["HF_HUB_OFFLINE"],"1")
                self.assertEqual(args[-1],"--text=--help")
                self.assertTrue(args[args.index("--voice")+1].endswith("alba.safetensors"))
                Path(args[args.index("--output-path")+1]).write_bytes(m.wave_bytes(b"\x01\x00"*RATE))
            speech=m.LocalSpeech(root,windows=windows,runner=runner,selection_override={"stt":"windows","tts":"pocket_alba"})
            with patch.object(m,"pocket_pack_root",return_value=root),patch.object(m,"_exe",return_value=exe),patch.object(m,"download_file") as download:
                self.assertTrue(speech.synthesize("--help").startswith(b"RIFF"))
                for flag in ("--config","--output-path"):
                    self.assertFalse(Path(captured[0][captured[0].index(flag)+1]).exists())
                windows.synthesize.assert_not_called();download.assert_not_called()

    def test_bundle_preferred_fresh_default_existing_preferences_no_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"fresh profile";bundle=Path(tmp)/"BOER Buddy package"/"voice-packs"
            bundle.mkdir(parents=True)
            with patch.object(m,"bundled_voice_root",return_value=bundle),patch.object(m,"_whisper_ready",side_effect=lambda p,*a:p==bundle),patch.object(m,"_pocket_ready",side_effect=lambda v,p,*a:v in m.POCKET_VOICES and p==bundle),patch.object(m,"download_file") as download:
                self.assertEqual(m.load_selection(root),{"stt":"whisper","tts":"pocket_alba"})
                self.assertFalse(root.exists(),"fresh default must not write AppData")
                self.assertEqual(m.whisper_pack_root(root,True),bundle)
                for voice in m.POCKET_VOICES:
                    self.assertEqual(m.pocket_pack_root(voice,root,True),bundle)
                    self.assertEqual(m.estimated_download("whisper",voice,root),0)
                self.assertEqual(m.install("whisper","pocket_anna",root),{"stt":"whisper","tts":"pocket_anna"})
                self.assertEqual(list(root.iterdir()),[root/"selection.json"])
                self.assertEqual(m.load_selection(root),{"stt":"whisper","tts":"pocket_anna"})
                m.save_selection("windows","windows",root)
                self.assertEqual(m.load_selection(root),{"stt":"windows","tts":"windows"})
                download.assert_not_called()

    def test_missing_bundle_falls_back_to_verified_user_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"user";bundle=Path(tmp)/"bundle"
            with patch.object(m,"bundled_voice_root",return_value=bundle),patch.object(m,"_whisper_ready",side_effect=lambda p,*a:p==root),patch.object(m,"_pocket_ready",side_effect=lambda v,p,*a:p==root),patch.object(m,"download_file") as download:
                self.assertEqual(m.whisper_pack_root(root,True),root)
                self.assertEqual(m.pocket_pack_root("pocket_alba",root,True),root)
                self.assertEqual(m.load_selection(root),{"stt":"windows","tts":"windows"})
                download.assert_not_called()

    def test_missing_neural_voice_falls_back_with_diagnostic(self):
        with tempfile.TemporaryDirectory() as tmp:
            windows=Mock();windows.synthesize.return_value=b"windows-wav"
            speech=m.LocalSpeech(Path(tmp),windows=windows)
            with patch.object(speech,"selection",return_value={"stt":"windows","tts":"john"}):
                self.assertEqual(speech.synthesize("test"),b"windows-wav")
                self.assertIn("using Windows voice",speech.last_error)
            windows.synthesize.assert_called_once_with("test")

    def test_explicit_engine_install_and_verified_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data=io.BytesIO()
            with zipfile.ZipFile(data,"w") as z:z.writestr("bin/test.exe",b"fake engine")
            archive=data.getvalue()
            spec=("fixture","https://test.example/archive",len(archive),hashlib.sha256(archive).hexdigest())
            with patch.object(m,"download_file",side_effect=lambda s,d: d.write_bytes(archive)):
                m._install_engine(root,spec,"test.exe")
                self.assertTrue(m._engine_ready(root,spec,"test.exe",True))
                (root/"fixture/bin/test.exe").write_bytes(b"changed")
                self.assertFalse(m._engine_ready(root,spec,"test.exe",True))
                m._install_engine(root,spec,"test.exe")
                self.assertTrue(m._engine_ready(root,spec,"test.exe",True))

if __name__=="__main__":
    if "--build-bundle" in sys.argv:
        m.build_voice_bundle(Path(sys.argv[sys.argv.index("--build-bundle")+1]))
    elif "--install-optional-real" in sys.argv:
        for voice in ("john","ljspeech",*m.KOKORO_VOICES):m.install("windows",voice)
        print("Installed optional legacy voice packs for separate regression.",flush=True)
    elif "--install-real" in sys.argv:
        # Explicit, authorized CI setup; the packaged executable runs separately.
        for voice in ("john","ljspeech",*m.KOKORO_VOICES,*m.POCKET_VOICES):m.install("whisper",voice)
        print("Installed and verified Whisper, Piper, Kokoro and Pocket voice packs.",flush=True)
    elif "--real" in sys.argv:
        m.self_test()
    else:
        unittest.main()

