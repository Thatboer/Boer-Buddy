//! Synthetic, in-memory serial performance evidence; no connected hardware.
use boer_buddy_rust_link::{Mock, Session, WireReader};
use std::{io::{self, Cursor, Write}, time::{Duration, Instant}};

#[derive(Default)]
struct Counter { writes: usize, bytes: usize }
impl Write for Counter {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        if !buf.is_empty() {
            self.writes += 1;
            self.bytes += buf.len();
        }
        Ok(buf.len())
    }
    fn flush(&mut self) -> io::Result<()> { Ok(()) }
}
#[test]
fn measure_wire_hot_paths() {
    // The same 1 MiB serial-noise stream must resynchronise after its newline.
    let mut noise = vec![b'X'; 1024 * 1024];
    noise.extend_from_slice(b"\nBUSB1 HELLO CROW5 0123456789abcdef\n");
    let mut measured = Vec::new();
    for _ in 0..9 {
        let mut reader = WireReader::new(Cursor::new(&noise));
        let start=Instant::now();
        let value=reader.line(start+Duration::from_secs(3)).unwrap().unwrap();
        assert_eq!(value,b"BUSB1 HELLO CROW5 0123456789abcdef");
        measured.push(start.elapsed().as_micros());
    }
    measured.sort();
    let mut reader = WireReader::new(Cursor::new(Vec::<u8>::new()));
    let mut session = Session::default();
    let mut sink = Counter::default();
    session.hello("0123456789abcdef",&mut sink).unwrap();
    let mut mock=Mock;
    let start=Instant::now();
    for id in 1..=1_000 {
        let line=format!("BUSB1 REQ 0123456789abcdef {id} G /status 0");
        assert!(session.process(line.as_bytes(),&mut reader,&mut sink,&mut mock).unwrap());
    }
    let small=start.elapsed().as_micros();
    let small_writes=sink.writes;
    let small_bytes=sink.bytes;
    let start=Instant::now();
    for id in 1_001..=1_128 {
        let line=format!("BUSB1 REQ 0123456789abcdef {id} G /media/artwork/{} 0","a".repeat(64));
        assert!(session.process(line.as_bytes(),&mut reader,&mut sink,&mut mock).unwrap());
    }
    println!("WIRE_BENCH noise_median_us={} status_1000_us={small} status_writes={small_writes} status_bytes={small_bytes} artwork_128_us={} artwork_writes={} artwork_bytes={}",measured[4],start.elapsed().as_micros(),sink.writes-small_writes,sink.bytes-small_bytes);
}

#[test]
fn exact_frame_count_and_byte_parity() {
    let mut sink = Counter::default();
    let mut reader = WireReader::new(Cursor::new(Vec::<u8>::new()));
    let mut session = Session::default();
    let mut mock = Mock;
    session.hello("0123456789abcdef", &mut sink).unwrap();
    assert_eq!(sink.writes,1);
    let line = b"BUSB1 REQ 0123456789abcdef 1 G /status 0";
    assert!(session.process(line,&mut reader,&mut sink,&mut mock).unwrap());
    assert_eq!(sink.writes,4); // one HELLO, then HEAD + DATA + END
    let before = sink.writes;
    let artwork = format!("BUSB1 REQ 0123456789abcdef 2 G /media/artwork/{} 0","a".repeat(64));
    assert!(session.process(artwork.as_bytes(),&mut reader,&mut sink,&mut mock).unwrap());
    assert_eq!(sink.writes-before,2+96800usize.div_ceil(2048)); // exact original framing

    // Even short writer calls must preserve every byte and flush only at frame
    // boundaries. This exercises write_all rather than assuming complete writes.
    #[derive(Default)]
    struct Short { data: Vec<u8>, flushes: usize }
    impl Write for Short {
        fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
            let n=buf.len().min(7);
            self.data.extend_from_slice(&buf[..n]); Ok(n)
        }
        fn flush(&mut self)->io::Result<()> { self.flushes+=1; Ok(()) }
    }
    let mut short=Short::default();
    let mut session=Session::default();
    session.hello("0123456789abcdef",&mut short).unwrap();
    let ready=short.data.len();
    session.process(line,&mut reader,&mut short,&mut mock).unwrap();
    assert_eq!(&short.data[ready..],
        b"BUSB1 HEAD 0123456789abcdef 1 200\nBUSB1 DATA 0123456789abcdef 1 29\n{\"ok\":true,\"route\":\"/status\"}BUSB1 END 0123456789abcdef 1\n");
    assert_eq!(short.flushes,4);
}

#[test]
fn parser_preserves_binary_and_resynchronises_fragmented_noise() {
    use std::io::Read;
    struct Fragment { inner: Cursor<Vec<u8>>, size: usize, calls: usize }
    impl Read for Fragment {
        fn read(&mut self, out:&mut [u8]) -> io::Result<usize> {
            self.calls+=1;
            if self.calls%7==0 { return Err(io::ErrorKind::WouldBlock.into()); }
            let n=out.len().min(self.size);
            self.inner.read(&mut out[..n])
        }
    }
    for size in [1,3,127,193,4096] {
        let mut data=vec![b'x';193];
        data.push(b'\n'); // 193-byte line (no CR) must be discarded.
        data.extend_from_slice(b"hello\r\n");
        data.extend_from_slice(b"REQ\n\x00\n\xff\r\n");
        let mut reader=WireReader::new(Fragment{inner:Cursor::new(data),size,calls:0});
        let deadline=Instant::now()+Duration::from_secs(3);
        assert_eq!(reader.line(deadline).unwrap().unwrap(),b"hello");
        assert_eq!(reader.line(deadline).unwrap().unwrap(),b"REQ");
        assert_eq!(reader.exact(5,deadline).unwrap(),b"\x00\n\xff\r\n");
    }
}
