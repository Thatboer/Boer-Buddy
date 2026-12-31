use boer_buddy_rust_link::{http::LocalBackend, monitor::NativeMonitor, *};
use serialport::{FlowControl, SerialPortType};
use std::{
    io::{self, Read, Write},
    thread,
    time::{Duration, Instant},
};
fn run<R: Read, W: Write, B: Backend>(
    input: R,
    mut output: W,
    backend: &mut B,
    serial: bool,
) -> io::Result<()> {
    let mut reader = WireReader::new(input);
    let mut session = Session::default();
    if serial {
        let deadline = Instant::now() + Duration::from_millis(3500);
        loop {
            let Some(l) = reader.line(deadline)? else {
                return Ok(());
            };
            if let Some(nonce) = hello_nonce(&l) {
                session.hello(nonce, &mut output)?;
                backend.linked(true);
                eprintln!("LINKED");
                break;
            }
        }
    }
    let mut last = Instant::now();
    loop {
        if serial && last.elapsed() >= Duration::from_secs(8) {
            return Ok(());
        }
        let deadline = Instant::now() + Duration::from_millis(300);
        match reader.line(deadline) {
            Ok(Some(line)) => {
                if session.process(&line, &mut reader, &mut output, backend)? {
                    last = Instant::now();
                }
            }
            Ok(None) => {}
            Err(e) if !serial && e.kind() == io::ErrorKind::UnexpectedEof => return Ok(()),
            Err(e) => return Err(e),
        }
    }
}
fn real<B: Backend>(port: &str, backend: &mut B) -> io::Result<()> {
    loop {
        let names = if port == "auto" {
            let mut p = serialport::available_ports()
                .unwrap_or_default()
                .into_iter()
                .filter_map(|p| match p.port_type {
                    SerialPortType::UsbPort(info) if UART_IDS.contains(&(info.vid, info.pid)) => {
                        Some(p.port_name)
                    }
                    _ => None,
                })
                .collect::<Vec<_>>();
            p.sort();
            p.dedup();
            p
        } else {
            vec![port.to_owned()]
        };
        for name in names {
            if let Ok(mut p) = serialport::new(&name, BAUD)
                .timeout(Duration::from_millis(200))
                .flow_control(FlowControl::None)
                .dtr_on_open(false)
                .open()
            {
                if p.write_request_to_send(false).is_err() {
                    continue;
                }
                if let Ok(read) = p.try_clone() {
                    let _ = run(read, p, backend, true);
                    backend.linked(false);
                    eprintln!("UNLINKED");
                }
            }
        }
        thread::sleep(Duration::from_secs(2));
    }
}
// Only enabled for the real backend worker spawned with a parent-owned pipe.
// Never read stdin concurrently with the stdio-test wire protocol.
fn watch_parent_pipe() {
    if std::env::var("BOER_RUST_PARENT_PIPE").as_deref() == Ok("1") {
        thread::spawn(|| {
            let _ = io::copy(&mut io::stdin().lock(), &mut io::sink());
            // The OS closes the serial and loopback handles, even if the worker
            // is blocked in its serial loop or waiting on a slow PC response.
            std::process::exit(0);
        });
    }
}
fn main() -> io::Result<()> {
    let args = std::env::args().skip(1).collect::<Vec<_>>();
    if args == ["--media-self-test"] {
        let status = media::request(media::Command::Status, "");
        println!(
            "Native media query (read-only): available={} active_sessions={}",
            status["available"], status["sources"]
        );
        if status["available"] != true {
            return Err(io::Error::other("Native media query unavailable"));
        }
        return Ok(());
    }
    if args == ["--self-test"] {
        let mut monitor = NativeMonitor::new();
        thread::sleep(Duration::from_millis(400));
        let metrics = monitor.metrics();
        for name in ["cpu", "memory"] {
            if !metrics[name].as_u64().is_some_and(|n| n <= 100) {
                return Err(io::Error::other("Native monitor metrics unavailable"));
            }
        }
        let wire=b"BUSB1 HELLO CROW5 0123456789abcdef\nBUSB1 REQ 0123456789abcdef 1 G /pc/status 0\nBUSB1 REQ 0123456789abcdef 1 G /pc/status 0\nBUSB1 REQ 0123456789abcdef 2 G /media/obs_start_stream 0\n";
        let mut out = Vec::new();
        run(io::Cursor::new(wire), &mut out, &mut monitor, false)?;
        let output = String::from_utf8_lossy(&out);
        for marker in [
            "BUSB1 READY 0123456789abcdef",
            "BUSB1 HEAD 0123456789abcdef 1 200",
            "BUSB1 HEAD 0123456789abcdef 1 409",
            "BUSB1 HEAD 0123456789abcdef 2 404",
        ] {
            if !output.contains(marker) {
                return Err(io::Error::other("Protocol self-test failed"));
            }
        }
        println!(
            "BOER Buddy Rust lab: PASS\nNative metrics: {metrics}\nNo physical USB, media, AI, or voice action was performed."
        );
        return Ok(());
    }
    if args == ["--stdio", "--mock"] {
        return run(io::stdin().lock(), io::stdout().lock(), &mut Mock, false);
    }
    if args == ["--stdio", "--native-monitor"] {
        return run(
            io::stdin().lock(),
            io::stdout().lock(),
            &mut NativeMonitor::new(),
            false,
        );
    }
    if args.len() == 3 && args[0] == "--port" && args[2] == "--native-monitor" {
        return real(&args[1], &mut NativeMonitor::new());
    }
    if args.len() == 4 && args[0] == "--port" && args[2] == "--backend-port" {
        let port = args[3]
            .parse::<u16>()
            .map_err(|_| io::ErrorKind::InvalidInput)?;
        let key = std::env::var("BOER_RUST_PANEL_KEY").map_err(|_| io::ErrorKind::InvalidInput)?;
        let mut b = LocalBackend::new(port, key)?;
        return if args[1] == "stdio-test" {
            run(io::stdin().lock(), io::stdout().lock(), &mut b, false)
        } else {
            watch_parent_pipe();
            real(&args[1], &mut b)
        };
    }
    eprintln!(
        "BOER Buddy Rust Link v{} experimental. Use --self-test, --media-self-test, --stdio --mock, --port auto --native-monitor, or --port auto --backend-port PORT with authenticated original service.",
        env!("CARGO_PKG_VERSION")
    );
    Err(io::ErrorKind::InvalidInput.into())
}
