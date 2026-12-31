"""Byte-exact conversion, fallback and end-to-end thumbnail benchmark."""
import ctypes,io,os,random,statistics,sys,time,unittest
from pathlib import Path
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"companion"))
from artwork import NativeArtwork,panel_artwork,BYTE_COUNT,SIZE
class Artwork(unittest.TestCase):
    def test_parity_and_benchmark(self):
        lib=os.environ.get("BOER_ARTWORK_LIB")
        if not lib:
            exe=os.environ.get("BOER_RUST_EXE")
            if exe:
                path=Path(exe).parent/("boer_buddy_rust_link.dll" if sys.platform=="win32" else "libboer_buddy_rust_link.so")
                if path.exists():lib=str(path.resolve())
        if not lib:self.skipTest("native library not built")
        native=NativeArtwork(Path(lib).resolve())
        random.seed(2026)
        rgb=random.randbytes(220*220*3)
        self.assertEqual(len(native(rgb)),BYTE_COUNT)
        self.assertEqual(native(bytes([255,0,0])*(SIZE*SIZE)),b"\x00\xf8"*(SIZE*SIZE))
        self.assertEqual(native(bytes([0,255,0])*(SIZE*SIZE)),b"\xe0\x07"*(SIZE*SIZE))
        self.assertEqual(native(bytes([0,0,255])*(SIZE*SIZE)),b"\x1f\x00"*(SIZE*SIZE))
        with self.assertRaises(ValueError):native(b"x")
        self.assertEqual(native.fn(rgb,len(rgb)-1,None,0),0)
        for w,h,mode in [(220,220,"RGB"),(80,320,"RGB"),(601,320,"RGB"),(31,45,"RGBA"),(1,1,"L")]:
            image=Image.frombytes(mode,(w,h),random.randbytes(w*h*len(mode)))
            out=io.BytesIO();image.save(out,format="PNG");raw=out.getvalue()
            self.assertEqual(panel_artwork(raw),panel_artwork(raw,native))
            self.assertEqual(panel_artwork(raw),panel_artwork(raw,lambda _:b"bad"))
        image=Image.frombytes("RGB",(220,220),rgb)
        out=io.BytesIO();image.save(out,format="PNG");raw=out.getvalue()
        results=[[],[]]
        for i in range(100):
            for j in (i%2,1-i%2):
                start=time.perf_counter();panel_artwork(raw,native if j else None)
                results[j].append((time.perf_counter()-start)*1000)
        med=[statistics.median(r) for r in results]
        print(f"RGB565 full PNG thumbnail legacy/native median ms: {med[0]:.3f} / {med[1]:.3f}; byte exact")
if __name__=="__main__":unittest.main()
