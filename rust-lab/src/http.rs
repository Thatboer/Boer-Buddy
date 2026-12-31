use crate::{Backend, MAX_ERROR, MAX_FRAME, Reply, reply_limit};
use std::{
    io::{self, BufRead, BufReader, Read, Write},
    net::{Ipv4Addr, SocketAddrV4, TcpStream},
    time::{Duration, Instant},
};
const DEFAULT_READ_TIMEOUT: Duration = Duration::from_secs(45);
const SLOW_READ_BUDGET: Duration = Duration::from_secs(52);

// Match the slow USB routes in src/transport.cpp (55-second panel deadline).
// All other routes retain their original 45-second per-read socket timeout.
fn slow_route(path: &str) -> bool {
    path.contains("chat/completions")
        || matches!(path, "/voice/stop" | "/voice/speak" | "/voice/preferences" | "/screen/ask")
}

struct BackendReader {
    socket: TcpStream,
    deadline: Option<Instant>,
}
impl Read for BackendReader {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        if let Some(deadline) = self.deadline {
            let remaining = deadline.saturating_duration_since(Instant::now());
            if remaining.is_zero() {
                return Err(io::Error::new(io::ErrorKind::TimedOut, "PC reply deadline elapsed"));
            }
            // A trickling reply cannot restart the entire slow-request budget.
            self.socket.set_read_timeout(Some(remaining))?;
        }
        self.socket.read(buf)
    }
}

fn bad() -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, "bad local response")
}
fn line<R: BufRead>(r: &mut R, budget: &mut usize) -> io::Result<String> {
    let mut b = Vec::new();
    let n = r
        .take((*budget).min(8192) as u64)
        .read_until(b'\n', &mut b)?;
    if n == 0 || n > *budget || !b.ends_with(b"\r\n") {
        return Err(bad());
    }
    *budget -= n;
    let s = std::str::from_utf8(&b[..n - 2]).map_err(|_| bad())?;
    Ok(s.to_owned())
}
pub struct LocalBackend {
    port: u16,
    key: String,
}
impl LocalBackend {
    pub fn new(port: u16, key: String) -> io::Result<Self> {
        if port == 0
            || key.len() != 32
            || !key
                .bytes()
                .all(|x| x.is_ascii_digit() || matches!(x, b'a'..=b'f'))
        {
            return Err(bad());
        }
        Ok(Self { port, key })
    }
}
impl Backend for LocalBackend {
    fn request<W: Write>(
        &mut self,
        m: &str,
        path: &str,
        body: &[u8],
        reply: &mut Reply<'_, W>,
    ) -> io::Result<()> {
        if !crate::allowed(m, path) {
            return Err(bad());
        }
        // Fixed loopback socket. No proxies, redirects, DNS or user-controlled destination.
        let deadline = slow_route(path).then(|| Instant::now() + SLOW_READ_BUDGET);
        let addr = SocketAddrV4::new(Ipv4Addr::LOCALHOST, self.port);
        let mut sock = TcpStream::connect_timeout(&addr.into(), Duration::from_secs(2))?;
        sock.set_read_timeout(Some(DEFAULT_READ_TIMEOUT))?;
        sock.set_write_timeout(Some(Duration::from_secs(3)))?;
        // Small loopback calls should not wait for a delayed TCP ACK.
        sock.set_nodelay(true)?;
        use std::fmt::Write as _;
        let mut header = format!(
            "{m} {path} HTTP/1.1\r\nHost: 127.0.0.1:{}\r\nConnection: close\r\nX-Boer-Panel-Key: {}\r\n",
            self.port, self.key
        );
        if m == "POST" {
            write!(
                header,
                "Content-Type: application/json\r\nContent-Length: {}\r\n",
                body.len()
            ).map_err(|_| bad())?;
        }
        header.push_str("\r\n");
        sock.write_all(header.as_bytes())?;
        sock.write_all(body)?;
        sock.flush()?;
        let mut r = BufReader::with_capacity(4096, BackendReader { socket: sock, deadline });
        let mut budget = 16384;
        let status = line(&mut r, &mut budget)?;
        let mut s = status.splitn(3, ' ');
        if !matches!(s.next(), Some("HTTP/1.0" | "HTTP/1.1")) {
            return Err(bad());
        }
        let code = s
            .next()
            .ok_or_else(bad)?
            .parse::<u16>()
            .map_err(|_| bad())?;
        if !(200..=599).contains(&code) {
            return Err(bad());
        }
        let mut length = None;
        let mut chunked = false;
        loop {
            let h = line(&mut r, &mut budget)?;
            if h.is_empty() {
                break;
            }
            let (name, val) = h.split_once(':').ok_or_else(bad)?;
            let val = val.trim();
            if name.eq_ignore_ascii_case("content-length") {
                if length.is_some() {
                    return Err(bad());
                }
                length = Some(val.parse::<usize>().map_err(|_| bad())?);
            } else if name.eq_ignore_ascii_case("transfer-encoding") {
                if chunked || !val.eq_ignore_ascii_case("chunked") {
                    return Err(bad());
                }
                chunked = true;
            }
        }
        if chunked && length.is_some() {
            return Err(bad());
        }
        let limit = if code == 200 {
            reply_limit(path)
        } else {
            MAX_ERROR
        };
        if length.is_some_and(|n| n > limit) {
            return reply.answer(413, br#"{"error":"PC reply too large"}"#);
        }
        reply.head(code)?;
        let mut data = [0u8; MAX_FRAME];
        let mut total = 0usize;
        if chunked {
            loop {
                let mut b = 128;
                let text = line(&mut r, &mut b)?;
                if text.is_empty() || text.len() > 8 || !text.bytes().all(|c| c.is_ascii_hexdigit())
                {
                    return Err(bad());
                }
                let n = usize::from_str_radix(&text, 16).map_err(|_| bad())?;
                if n > limit.saturating_sub(total) {
                    return Err(bad());
                }
                if n == 0 {
                    let mut trailer = 8192;
                    loop {
                        if line(&mut r, &mut trailer)?.is_empty() {
                            break;
                        }
                    }
                    break;
                }
                let mut left = n;
                while left > 0 {
                    let take = left.min(data.len());
                    r.read_exact(&mut data[..take])?;
                    reply.data(&data[..take])?;
                    left -= take;
                    total += take;
                }
                let mut crlf = [0; 2];
                r.read_exact(&mut crlf)?;
                if crlf != *b"\r\n" {
                    return Err(bad());
                }
            }
        } else if let Some(n) = length {
            let mut left = n;
            while left > 0 {
                let take = left.min(data.len());
                r.read_exact(&mut data[..take])?;
                reply.data(&data[..take])?;
                left -= take;
            }
        } else {
            // Require explicit length or chunked framing. No ambiguous truncated response.
            if code != 204 && code != 304 {
                return Err(bad());
            }
        }
        reply.end()
    }
}

#[cfg(test)]
mod reliability_tests {
    use super::*;

    #[test]
    fn slow_routes_match_firmware_and_leave_transfer_margin() {
        for path in ["/v1/chat/completions", "/gemini/v1/chat/completions",
            "/claude/v1/chat/completions", "/voice/stop", "/voice/speak",
            "/voice/preferences", "/screen/ask"] {
            assert!(slow_route(path), "{path}");
        }
        for path in ["/v1/models", "/voice/start", "/pc/status", "/pc/awareness",
            "/media/toggle", "/screen/capture"] {
            assert!(!slow_route(path), "{path}");
        }
        assert_eq!(DEFAULT_READ_TIMEOUT.as_secs(), 45);
        assert!(SLOW_READ_BUDGET.as_secs() > 46 && SLOW_READ_BUDGET.as_secs() < 55);
    }

    #[test]
    fn expired_budget_stops_before_socket_read() {
        let listener = std::net::TcpListener::bind((Ipv4Addr::LOCALHOST, 0)).unwrap();
        let socket = TcpStream::connect(listener.local_addr().unwrap()).unwrap();
        let (_peer, _) = listener.accept().unwrap();
        let mut reader = BackendReader { socket, deadline: Some(Instant::now()) };
        assert_eq!(reader.read(&mut [0u8; 1]).unwrap_err().kind(), io::ErrorKind::TimedOut);
    }
}
