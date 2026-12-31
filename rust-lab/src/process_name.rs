//! One-shot read-only process basename lookup for already-inspected visible windows.
//! No process enumeration, document titles, paths, command lines or handles exposed.
#[cfg(windows)]
fn basename(pid: u32) -> Option<String> {
    use windows::{
        core::PWSTR,
        Win32::Foundation::{CloseHandle, HANDLE},
        Win32::System::Threading::{
            OpenProcess, QueryFullProcessImageNameW, PROCESS_NAME_FORMAT,
            PROCESS_QUERY_LIMITED_INFORMATION,
        },
    };
    struct Process(HANDLE);
    impl Drop for Process {
        fn drop(&mut self) {
            let _ = unsafe { CloseHandle(self.0) };
        }
    }
    let process = Process(unsafe {
        OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid)
    }.ok()?);
    // Windows long path bound; use a small common-case buffer and retry only
    // for an insufficient buffer, never increase access permissions.
    let mut short = [0u16; 1024];
    let mut n = short.len() as u32;
    let result = unsafe {
        QueryFullProcessImageNameW(process.0, PROCESS_NAME_FORMAT(0), PWSTR(short.as_mut_ptr()), &mut n)
    };
    if result.is_ok() {
        return name_only(&short[..n as usize]);
    }
    if result.err()?.code().0 as u32 != 0x8007007a {
        return None;
    }
    let mut long = vec![0u16; 32768];
    let mut n = long.len() as u32;
    unsafe {
        QueryFullProcessImageNameW(process.0, PROCESS_NAME_FORMAT(0), PWSTR(long.as_mut_ptr()), &mut n)
    }.ok()?;
    name_only(&long[..n as usize])
}

#[cfg(any(windows, test))]
fn name_only(path: &[u16]) -> Option<String> {
    let part = path.rsplit(|&ch| ch == b'\\' as u16 || ch == b'/' as u16).next()?;
    if part.is_empty() || part.contains(&0) || part.contains(&(b':' as u16)) {
        return None;
    }
    Some(String::from_utf16_lossy(part))
}

/// Return only a UTF-8 basename, or 0 for inaccessible/invalid process.
/// # Safety
/// Output must be valid for writes of capacity bytes and not alias Rust data.
/// The caller must have discovered the PID in this request's visible-window scan.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn boer_process_name(
    pid: u32, output: *mut u8, capacity: usize
) -> usize {
    if pid == 0 || output.is_null() || !(32..=4096).contains(&capacity) {
        return 0;
    }
    #[cfg(not(windows))]
    { 0 }
    #[cfg(windows)]
    {
        std::panic::catch_unwind(|| {
            let Some(name) = basename(pid) else { return 0; };
            let bytes = name.as_bytes();
            if bytes.is_empty() || bytes.len() > capacity {
                return 0;
            }
            unsafe { std::ptr::copy_nonoverlapping(bytes.as_ptr(), output, bytes.len()); }
            bytes.len()
        }).unwrap_or(0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn never_return_path() {
        let path: Vec<u16> = r"C:\Private\Fixture.exe".encode_utf16().collect();
        assert_eq!(name_only(&path).as_deref(), Some("Fixture.exe"));
        assert!(name_only(&[]).is_none());
        let mut data = [0u8; 1024];
        assert_eq!(unsafe { boer_process_name(0,data.as_mut_ptr(),data.len()) },0);
        assert_eq!(unsafe { boer_process_name(1,std::ptr::null_mut(),data.len()) },0);
    }
}
