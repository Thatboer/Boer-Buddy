//! Coarse local idle status, never exposes input timestamps or identifiers.
pub fn classify(now: u32, last: u32) -> &'static str {
    let elapsed = now.wrapping_sub(last);
    if elapsed > 0x7fff_ffff {
        "unknown"
    } else if elapsed < 60_000 {
        "active"
    } else {
        "idle"
    }
}
pub fn activity() -> &'static str {
    #[cfg(windows)]
    {
        use windows::Win32::System::SystemInformation::GetTickCount;
        use windows::Win32::UI::Input::KeyboardAndMouse::{GetLastInputInfo, LASTINPUTINFO};
        let mut info = LASTINPUTINFO {
            cbSize: std::mem::size_of::<LASTINPUTINFO>() as u32,
            dwTime: 0,
        };
        if unsafe { GetLastInputInfo(&mut info) }.as_bool() {
            return classify(unsafe { GetTickCount() }, info.dwTime);
        }
    }
    "unknown"
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn wrap_and_threshold() {
        assert_eq!(classify(10, 9), "active");
        assert_eq!(classify(60000, 0), "idle");
        assert_eq!(classify(59999, 0), "active");
        assert_eq!(classify(0, 1), "unknown");
        assert_eq!(classify(2, u32::MAX), "active");
    }
}
