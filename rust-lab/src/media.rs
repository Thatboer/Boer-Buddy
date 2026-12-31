//! Native Windows media-session transport. The experimental companion uses this
//! for explicit media controls only; original metadata/artwork/Spotify remain.
use serde_json::{Value, json};
pub const MAX_SOURCE: usize = 2048;
pub const MAX_RESPONSE: usize = 32768;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Command {
    Status,
    Toggle,
    Next,
    Previous,
    Source,
}
impl Command {
    pub fn from_code(code: u32) -> Option<Self> {
        Some(match code {
            0 => Self::Status,
            1 => Self::Toggle,
            2 => Self::Next,
            3 => Self::Previous,
            4 => Self::Source,
            _ => return None,
        })
    }
}
#[cfg(any(windows, test))]
fn choose_session(
    ids: &[String],
    selected: &str,
    current: Option<&str>,
    cmd: Command,
) -> Option<usize> {
    if ids.is_empty() {
        return None;
    }
    let index = ids
        .iter()
        .position(|s| !selected.is_empty() && s == selected)
        .or_else(|| current.and_then(|id| ids.iter().position(|s| s == id)))
        .unwrap_or(0);
    Some(if cmd == Command::Source {
        (index + 1) % ids.len()
    } else {
        index
    })
}
fn unavailable() -> Value {
    json!({"available":false,"result":"Native media session unavailable","source":""})
}

#[cfg(windows)]
mod native {
    use super::*;
    use std::time::{Duration, Instant};
    use windows::Foundation::{AsyncStatus, IAsyncOperation};
    use windows::Media::Control::{
        GlobalSystemMediaTransportControlsSession as Session,
        GlobalSystemMediaTransportControlsSessionManager as Manager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Playback,
    };
    use windows::Win32::System::WinRT::{RO_INIT_MULTITHREADED, RoInitialize, RoUninitialize};
    use windows::core::{Error, HRESULT, Result, RuntimeType};
    struct Apartment(bool);
    impl Apartment {
        fn new() -> Result<Self> {
            match unsafe { RoInitialize(RO_INIT_MULTITHREADED) } {
                Ok(()) => Ok(Self(true)),
                Err(e) if e.code().0 as u32 == 0x80010106 => Ok(Self(false)),
                Err(e) => Err(e),
            }
        }
    }
    impl Drop for Apartment {
        fn drop(&mut self) {
            if self.0 {
                unsafe { RoUninitialize() }
            }
        }
    }
    fn bounded<T: RuntimeType>(op: IAsyncOperation<T>) -> Result<T> {
        let deadline = Instant::now() + Duration::from_millis(2500);
        loop {
            match op.Status()? {
                AsyncStatus::Completed => return op.GetResults(),
                AsyncStatus::Started if Instant::now() < deadline => {
                    std::thread::sleep(Duration::from_millis(10))
                }
                AsyncStatus::Started => {
                    let _ = op.Cancel();
                    return Err(Error::from(HRESULT(0x800705b4u32 as i32)));
                }
                _ => return op.GetResults(),
            }
        }
    }
    fn playing(s: &Session) -> bool {
        s.GetPlaybackInfo()
            .and_then(|i| i.PlaybackStatus())
            .is_ok_and(|v| v == Playback::Playing)
    }
    pub fn request(cmd: Command, selected: &str) -> Result<Value> {
        let _apartment = Apartment::new()?;
        let manager = bounded(Manager::RequestAsync()?)?;
        let list = manager.GetSessions()?;
        let size = list.Size()?;
        if size > 256 {
            return Ok(unavailable());
        }
        let mut sessions = Vec::new();
        let mut ids = Vec::new();
        for n in 0..size {
            let s = list.GetAt(n)?;
            ids.push(s.SourceAppUserModelId()?.to_string_lossy());
            sessions.push(s);
        }
        let current = manager
            .GetCurrentSession()
            .and_then(|s| s.SourceAppUserModelId())
            .ok()
            .map(|s| s.to_string_lossy());
        let Some(index) = choose_session(&ids, selected, current.as_deref(), cmd) else {
            return Ok(
                json!({"available":true,"media_ready":true,"source":"","sources":0,"playing":false,"track":"Nothing playing","artist":"Start a song in your music app","result":if cmd==Command::Status {""} else {"No active player"}}),
            );
        };
        let session = &sessions[index];
        let mut result = "";
        if matches!(cmd, Command::Toggle | Command::Next | Command::Previous) {
            // No retry: timeout or a failed async completion is ambiguous.
            let action = match cmd {
                Command::Toggle => {
                    let separate = session
                        .GetPlaybackInfo()
                        .and_then(|i| i.Controls())
                        .and_then(|c| c.IsPlayPauseToggleEnabled())
                        .is_ok_and(|v| !v);
                    if separate {
                        if playing(session) {
                            session.TryPauseAsync()
                        } else {
                            session.TryPlayAsync()
                        }
                    } else {
                        session.TryTogglePlayPauseAsync()
                    }
                }
                Command::Next => session.TrySkipNextAsync(),
                Command::Previous => session.TrySkipPreviousAsync(),
                _ => unreachable!(),
            };
            result = match action.and_then(bounded) {
                Ok(true) => "Command accepted",
                Ok(false) => "Player declined this control",
                Err(_) => "Control not confirmed",
            };
        }
        // Metadata is best effort after a dispatched action; never overwrite its result.
        let props = session.TryGetMediaPropertiesAsync().and_then(bounded).ok();
        let track = props
            .as_ref()
            .and_then(|p| p.Title().ok())
            .map(|s| s.to_string_lossy())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| "Untitled media".into());
        let artist = props
            .as_ref()
            .and_then(|p| {
                p.Artist()
                    .ok()
                    .filter(|s| !s.is_empty())
                    .or_else(|| p.AlbumArtist().ok())
            })
            .map(|s| s.to_string_lossy())
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| "Windows media".into());
        Ok(
            json!({"available":true,"media_ready":true,"source":ids[index],"sources":ids.len(),"playing":playing(session),"track":track,"artist":artist,"result":result}),
        )
    }
}
pub fn request(c: Command, source: &str) -> Value {
    if source.len() > MAX_SOURCE || source.contains('\0') {
        return unavailable();
    }
    #[cfg(windows)]
    {
        native::request(c, source).unwrap_or_else(|_| unavailable())
    }
    #[cfg(not(windows))]
    {
        let _ = c;
        unavailable()
    }
}

/// Returns a bounded JSON snapshot. The caller supplies valid buffers; no paths,
/// shell commands, credentials, audio capture, or arbitrary network calls.
/// # Safety
/// Source must point to source_len readable bytes and output to capacity writable
/// bytes; the two buffers may not overlap. No operation with invalid arguments.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn boer_media_json(
    code: u32,
    source: *const u8,
    source_len: usize,
    output: *mut u8,
    capacity: usize,
) -> usize {
    let Some(cmd) = Command::from_code(code) else {
        return 0;
    };
    if source_len > MAX_SOURCE
        || source.is_null()
        || output.is_null()
        || !(MAX_RESPONSE..=65536).contains(&capacity)
    {
        return 0;
    }
    let Ok(s) = std::str::from_utf8(unsafe { std::slice::from_raw_parts(source, source_len) })
    else {
        return 0;
    };
    if s.contains('\0') {
        return 0;
    }
    let Ok(Ok(bytes)) = std::panic::catch_unwind(|| serde_json::to_vec(&request(cmd, s))) else {
        return 0;
    };
    if bytes.len() > capacity {
        return 0;
    }
    unsafe {
        std::ptr::copy_nonoverlapping(bytes.as_ptr(), output, bytes.len());
    }
    bytes.len()
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn source_selection() {
        let ids = vec!["a".into(), "b".into(), "c".into()];
        assert_eq!(
            choose_session(&ids, "b", Some("a"), Command::Status),
            Some(1)
        );
        assert_eq!(
            choose_session(&ids, "gone", Some("c"), Command::Status),
            Some(2)
        );
        assert_eq!(
            choose_session(&ids, "c", Some("a"), Command::Source),
            Some(0)
        );
        assert_eq!(choose_session(&ids, "gone", None, Command::Source), Some(1));
        assert_eq!(choose_session(&[], "", None, Command::Toggle), None);
    }
    #[test]
    fn abi_rejects_invalid_no_dispatch() {
        let mut out = [0u8; MAX_RESPONSE];
        let src = b"a";
        unsafe {
            assert_eq!(
                boer_media_json(99, src.as_ptr(), 1, out.as_mut_ptr(), out.len()),
                0
            );
            assert_eq!(boer_media_json(1, src.as_ptr(), 1, out.as_mut_ptr(), 8), 0);
            assert_eq!(
                boer_media_json(1, std::ptr::null(), 0, out.as_mut_ptr(), out.len()),
                0
            );
            assert_eq!(
                boer_media_json(1, b"\xff".as_ptr(), 1, out.as_mut_ptr(), out.len()),
                0
            );
            assert_eq!(
                boer_media_json(1, b"\0".as_ptr(), 1, out.as_mut_ptr(), out.len()),
                0
            );
        }
    }
}
