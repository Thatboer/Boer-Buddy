use serde_json::Value;
use std::io::{self, BufRead, BufReader, Read, Write};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const BAUD: u32 = 460800;
pub const MAX_LINE: usize = 192;
pub const MAX_REQUEST: usize = 65536;
pub const MAX_FRAME: usize = 2048;
pub const MAX_JSON: usize = 65536;
pub const MAX_ARTWORK: usize = 220 * 220 * 2;
pub const MAX_PREVIEW: usize = 54560;
pub const MAX_ERROR: usize = 4096;
pub const GET_ROUTES: &[&str] = &[
    "/status",
    "/pc/status",
    "/media/status",
    "/avatar/skin",
    "/voice/status",
    "/voice/preferences",
    "/voice/wake",
    "/deck/layout",
    "/screen/status",
    "/v1/models",
    "/gemini/v1/models",
    "/claude/v1/models",
];
pub const POST_ROUTES: &[&str] = &[
    "/media/toggle",
    "/media/next",
    "/media/previous",
    "/media/source",
    "/media/volume",
    "/media/louder",
    "/media/quieter",
    "/media/calculator",
    "/media/notepad",
    "/media/obs_open",
    "/media/obs_start_stream",
    "/media/obs_stop_stream",
    "/media/obs_start_record",
    "/media/obs_stop_record",
    "/voice/start",
    "/voice/stop",
    "/voice/speak",
    "/voice/preferences",
    "/voice/wake",
    "/weather/current",
    "/focus/chime",
    "/deck/launch",
    "/v1/chat/completions",
    "/gemini/v1/chat/completions",
    "/claude/v1/chat/completions",
    "/pc/awareness", "/screen/capture",
    "/screen/ask",
    "/screen/discard",
    "/room/editor/start",
    "/room/editor/pending",
];
pub const UART_IDS: &[(u16, u16)] = &[
    (0x1a86, 0x7523),
    (0x1a86, 0x5523),
    (0x1a86, 0x55d4),
    (0x1a86, 0x55d3),
    (0x10c4, 0xea60),
    (0x10c4, 0xea70),
    (0x0403, 0x6001),
    (0x0403, 0x6015),
    (0x067b, 0x2303),
];
fn hex(s: &str, n: usize) -> bool {
    s.len() == n
        && s.bytes()
            .all(|b| b.is_ascii_digit() || matches!(b, b'a'..=b'f'))
}
fn artwork(p: &str) -> bool {
    p.strip_prefix("/media/artwork/")
        .is_some_and(|s| hex(s, 64))
}
fn preview(p: &str) -> bool {
    p.strip_prefix("/screen/preview/")
        .is_some_and(|s| hex(s, 32))
}
pub fn allowed(m: &str, p: &str) -> bool {
    match m {
        "GET" => GET_ROUTES.contains(&p) || artwork(p) || preview(p),
        "POST" => POST_ROUTES.contains(&p),
        _ => false,
    }
}
pub fn reply_limit(p: &str) -> usize {
    if artwork(p) {
        MAX_ARTWORK
    } else if preview(p) {
        MAX_PREVIEW
    } else if p == "/avatar/skin" {
        7 + 24 + 64 * 64 * 4
    } else {
        MAX_JSON
    }
}
fn invalid() -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, "invalid wire frame")
}
fn timeout() -> io::Error {
    io::Error::new(io::ErrorKind::TimedOut, "wire timeout")
}
pub struct WireReader<R> {
    inner: BufReader<R>,
    partial: Vec<u8>,
    discard: bool,
}
impl<R: Read> WireReader<R> {
    pub fn new(input: R) -> Self {
        Self {
            inner: BufReader::with_capacity(4096, input),
            partial: Vec::with_capacity(MAX_LINE + 1),
            discard: false,
        }
    }
    pub fn line(&mut self, deadline: Instant) -> io::Result<Option<Vec<u8>>> {
        // Scan the bounded read-ahead buffer, not one byte/clock read at a
        // time. Keep the same partial-line and noise-discard semantics.
        while Instant::now() < deadline {
            let chunk = match self.inner.fill_buf() {
                Ok([]) => return Err(io::ErrorKind::UnexpectedEof.into()),
                Ok(chunk) => chunk,
                Err(e) if matches!(e.kind(), io::ErrorKind::TimedOut
                    | io::ErrorKind::WouldBlock | io::ErrorKind::Interrupted) => continue,
                Err(e) => return Err(e),
            };
            if Instant::now() >= deadline {
                return Ok(None);
            }
            let newline = chunk.iter().position(|&byte| byte == b'\n');
            let length = newline.unwrap_or(chunk.len());
            if !self.discard {
                if length > MAX_LINE + 1 - self.partial.len() {
                    self.partial.clear();
                    self.discard = true;
                } else {
                    self.partial.extend_from_slice(&chunk[..length]);
                }
            }
            self.inner.consume(length + usize::from(newline.is_some()));
            if newline.is_some() {
                while self.partial.last() == Some(&b'\r') {
                    self.partial.pop();
                }
                let discard = self.discard || self.partial.len() > MAX_LINE;
                self.discard = false;
                if !discard {
                    return Ok(Some(std::mem::take(&mut self.partial)));
                }
                self.partial.clear();
            }
        }
        Ok(None)
    }
    pub fn exact(&mut self, n: usize, deadline: Instant) -> io::Result<Vec<u8>> {
        if n > MAX_REQUEST {
            return Err(invalid());
        }
        let mut data = vec![0; n];
        let mut pos = 0;
        while pos < n {
            if Instant::now() >= deadline {
                return Err(timeout());
            }
            match self.inner.read(&mut data[pos..]) {
                Ok(0) => return Err(io::ErrorKind::UnexpectedEof.into()),
                Ok(k) => pos += k,
                Err(e)
                    if matches!(
                        e.kind(),
                        io::ErrorKind::TimedOut
                            | io::ErrorKind::WouldBlock
                            | io::ErrorKind::Interrupted
                    ) =>
                {
                    continue;
                }
                Err(e) => return Err(e),
            }
        }
        Ok(data)
    }
}
pub fn hello_nonce(line: &[u8]) -> Option<&str> {
    let s = std::str::from_utf8(line)
        .ok()?
        .strip_prefix("BUSB1 HELLO CROW5 ")?;
    hex(s, 16).then_some(s)
}
struct Request<'a> {
    nonce: &'a str,
    id: u64,
    method: &'static str,
    path: &'a str,
    size: usize,
}
fn parse_request(line: &[u8]) -> Option<Request<'_>> {
    let line = std::str::from_utf8(line).ok()?;
    let mut p = line.split(' ');
    if p.next()? != "BUSB1" || p.next()? != "REQ" {
        return None;
    }
    let nonce = p.next()?;
    let id = p.next()?;
    let m = p.next()?;
    let path = p.next()?;
    let len = p.next()?;
    if p.next().is_some()
        || !hex(nonce, 16)
        || id.is_empty()
        || id.len() > 10
        || !id.bytes().all(|b| b.is_ascii_digit())
        || path.is_empty()
        || path.len() > 110
        || !path
            .bytes()
            .all(|b| matches!(b,b'a'..=b'z'|b'0'..=b'9'|b'_'|b'/'|b'-'))
        || len.is_empty()
        || len.len() > 5
        || !len.bytes().all(|b| b.is_ascii_digit())
    {
        return None;
    }
    let method = match m {
        "G" => "GET",
        "P" => "POST",
        _ => return None,
    };
    Some(Request {
        nonce,
        id: id.parse().ok()?,
        method,
        path,
        size: len.parse().ok()?,
    })
}
// Serial Write::write_fmt may emit each formatted fragment separately.
// Assemble one bounded frame and flush once, preserving streaming boundaries.
fn write_frame<W: Write>(
    out: &mut W,
    header: std::fmt::Arguments<'_>,
    body: &[u8],
) -> io::Result<()> {
    let mut bytes = [0u8; MAX_LINE + MAX_FRAME + 1];
    if body.len() > MAX_FRAME {
        return Err(invalid());
    }
    let mut frame = io::Cursor::new(&mut bytes[..]);
    frame.write_fmt(header)?;
    frame.write_all(body)?;
    let length = frame.position() as usize;
    out.write_all(&bytes[..length])?;
    out.flush()
}

pub struct Reply<'a, W: Write> {
    out: &'a mut W,
    token: String,
    limit: usize,
    total: usize,
    started: bool,
    finished: bool,
}
impl<'a, W: Write> Reply<'a, W> {
    fn new(out: &'a mut W, nonce: &str, id: u32, path: &str) -> Self {
        Self {
            out,
            token: format!("{nonce} {id}"),
            limit: reply_limit(path),
            total: 0,
            started: false,
            finished: false,
        }
    }
    pub fn head(&mut self, code: u16) -> io::Result<()> {
        if self.started || !(100..=599).contains(&code) {
            return Err(invalid());
        }
        if code != 200 {
            self.limit = MAX_ERROR;
        }
        write_frame(self.out, format_args!("BUSB1 HEAD {} {code}\n", self.token), &[])?;
        self.started = true;
        Ok(())
    }
    pub fn data(&mut self, data: &[u8]) -> io::Result<()> {
        if !self.started || self.finished || data.len() > self.limit.saturating_sub(self.total) {
            return Err(invalid());
        }
        self.total += data.len();
        for chunk in data.chunks(MAX_FRAME) {
            write_frame(self.out, format_args!("BUSB1 DATA {} {}\n", self.token, chunk.len()), chunk)?;
        }
        Ok(())
    }
    pub fn end(&mut self) -> io::Result<()> {
        if !self.started || self.finished {
            return Err(invalid());
        }
        write_frame(self.out, format_args!("BUSB1 END {}\n", self.token), &[])?;
        self.finished = true;
        Ok(())
    }
    pub fn fail(&mut self, code: u16) -> io::Result<()> {
        if !self.finished {
            write_frame(self.out, format_args!("BUSB1 FAIL {} {code}\n", self.token), &[])?;
            self.finished = true;
        }
        Ok(())
    }
    pub fn answer(&mut self, mut code: u16, mut b: &[u8]) -> io::Result<()> {
        if b.len() > if code == 200 { self.limit } else { MAX_ERROR } {
            code = 413;
            b = br#"{"error":"PC reply too large"}"#;
        }
        self.head(code)?;
        self.data(b)?;
        self.end()
    }
}
pub trait Backend {
    fn linked(&mut self, _linked: bool) {}
    fn request<W: Write>(
        &mut self,
        method: &str,
        path: &str,
        body: &[u8],
        reply: &mut Reply<'_, W>,
    ) -> io::Result<()>;
}
#[derive(Default)]
pub struct Session {
    nonce: Option<String>,
    last: Option<u32>,
}
impl Session {
    pub fn hello<W: Write>(&mut self, nonce: &str, out: &mut W) -> io::Result<()> {
        if self.nonce.as_deref() != Some(nonce) {
            self.last = None;
            self.nonce = Some(nonce.to_owned());
        }
        let epoch = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs();
        write_frame(out, format_args!("BUSB1 READY {nonce} {epoch}\n"), &[])
    }
    pub fn process<R: Read, W: Write, B: Backend>(
        &mut self,
        line: &[u8],
        reader: &mut WireReader<R>,
        out: &mut W,
        backend: &mut B,
    ) -> io::Result<bool> {
        if let Some(nonce) = hello_nonce(line) {
            self.hello(nonce, out)?;
            return Ok(true);
        }
        let Some(req) = parse_request(line) else {
            return Ok(false);
        };
        let raw = reader.exact(req.size, Instant::now() + Duration::from_secs(8))?;
        if self.nonce.as_deref() != Some(req.nonce) || req.id == 0 || req.id > u32::MAX as u64 {
            return Ok(false);
        }
        let id = req.id as u32;
        let mut reply = Reply::new(out, req.nonce, id, req.path);
        if let Some(last) = self.last {
            let d = id.wrapping_sub(last);
            if d == 0 || d >= 0x80000000 {
                reply.answer(409, br#"{"error":"Stale USB request"}"#)?;
                return Ok(true);
            }
        }
        self.last = Some(id);
        if !allowed(req.method, req.path) {
            reply.answer(404, br#"{"error":"Unavailable USB route"}"#)?;
            return Ok(true);
        }
        let valid = if req.method == "GET" {
            raw.is_empty()
        } else {
            matches!(serde_json::from_slice::<Value>(&raw), Ok(Value::Object(_)))
        };
        if !valid {
            reply.answer(400, br#"{"error":"Invalid USB request"}"#)?;
            return Ok(true);
        }
        if backend
            .request(req.method, req.path, &raw, &mut reply)
            .is_err()
        {
            if reply.started {
                reply.fail(502)?;
            } else {
                reply.answer(503, br#"{"error":"Check PC companion setup"}"#)?;
            }
        } else if !reply.finished {
            reply.fail(502)?;
        }
        Ok(true)
    }
}
pub struct Mock;
impl Backend for Mock {
    fn request<W: Write>(
        &mut self,
        _: &str,
        path: &str,
        _: &[u8],
        r: &mut Reply<'_, W>,
    ) -> io::Result<()> {
        if artwork(path) || preview(path) {
            static ART: std::sync::OnceLock<Vec<u8>> = std::sync::OnceLock::new();
            static PRE: std::sync::OnceLock<Vec<u8>> = std::sync::OnceLock::new();
            let cell = if artwork(path) { &ART } else { &PRE };
            let data = cell.get_or_init(|| {
                (0..reply_limit(path))
                    .map(|i| (i % 256) as u8)
                    .collect::<Vec<_>>()
            });
            r.answer(200, data)
        } else if path == "/screen/ask" {
            r.answer(403, br#"{"error":"Review preview first"}"#)
        } else {
            r.answer(
                200,
                &serde_json::to_vec(&serde_json::json!({"ok":true,"route":path}))
                    .map_err(|_| invalid())?,
            )
        }
    }
}

pub mod http;

pub mod monitor;

/// Read-only metrics ABI for the existing manager. The caller provides a valid,
/// writable buffer of `capacity` bytes. Returns bytes written, or 0 on failure.
/// No credentials, filenames, inputs, or external network access are involved.
///
/// # Safety
/// The pointer must be valid for writes of `capacity` bytes and not alias memory
/// used by Rust. The ABI is intended only for the bundled trusted ctypes loader.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn boer_metrics_json(output: *mut u8, capacity: usize) -> usize {
    if output.is_null() || !(32..=4096).contains(&capacity) {
        return 0;
    }
    std::panic::catch_unwind(|| {
        static STATE: std::sync::OnceLock<std::sync::Mutex<monitor::NativeMonitor>> =
            std::sync::OnceLock::new();
        let state = STATE.get_or_init(|| std::sync::Mutex::new(monitor::NativeMonitor::new()));
        let Ok(mut monitor) = state.lock() else {
            return 0;
        };
        let mut metrics = monitor.metrics();
        metrics["pc_activity"] = serde_json::json!(presence::activity());
        let Ok(bytes) = serde_json::to_vec(&metrics) else {
            return 0;
        };
        if bytes.len() > capacity {
            return 0;
        }
        unsafe {
            std::ptr::copy_nonoverlapping(bytes.as_ptr(), output, bytes.len());
        }
        bytes.len()
    })
    .unwrap_or(0)
}

pub mod media;

pub mod presence;


/// ABI contract for the packaged native core.
#[unsafe(no_mangle)]
pub extern "C" fn boer_core_abi_version() -> u32 {
    1
}


// Fixed 220x220 RGB888 to little-endian RGB565. Pillow still performs all
// image decoding, aspect scaling and EXIF handling; no native image parser.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn boer_artwork_rgb565(input: *const u8, len: usize, output: *mut u8, capacity: usize) -> usize {
    if input.is_null() || output.is_null() || len != 220*220*3 || capacity != MAX_ARTWORK {
        return 0;
    }
    // Caller supplies initialized input and non-overlapping output buffers.
    let src = unsafe { std::slice::from_raw_parts(input, len) };
    let dst = unsafe { std::slice::from_raw_parts_mut(output, capacity) };
    for (rgb, pixel) in src.chunks_exact(3).zip(dst.chunks_exact_mut(2)) {
        let value = ((u16::from(rgb[0]) >> 3) << 11)
            | ((u16::from(rgb[1]) >> 2) << 5) | (u16::from(rgb[2]) >> 3);
        pixel.copy_from_slice(&value.to_le_bytes());
    }
    capacity
}
