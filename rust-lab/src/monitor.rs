//! A read-only native monitor. This is intentionally not the full PC Manager;
//! no API credentials, media controls, microphone, or screen capture exist here.
use crate::{Backend, Reply};
use serde_json::{Value, json};
use std::{
    io::{self, Write},
    path::{Path, PathBuf},
    time::{Duration, Instant},
};
use sysinfo::{MINIMUM_CPU_UPDATE_INTERVAL, System};
const MAX_CPU_SAMPLE_AGE: Duration = Duration::from_secs(5);
pub struct NativeMonitor {
    sys: System,
    last_cpu: Instant,
    last_disk: Instant,
    home: PathBuf,
    connected: bool,
    has_sample: bool,
    cpu: u64,
    memory: Option<u64>,
    disk: Option<u64>,
}
fn percentage(used: u64, total: u64) -> Option<u64> {
    if total == 0 {
        None
    } else {
        Some((100.0 * (used.min(total) as f64) / (total as f64)).round() as u64)
    }
}
// Query only the volume containing HOME/USERPROFILE, not every mounted disk.
// No directory traversal, file content, drive label, or process data is read.
#[cfg(unix)]
fn volume_usage(path: &Path) -> Option<u64> {
    use std::{ffi::CString, mem::MaybeUninit, os::unix::ffi::OsStrExt};
    let path = CString::new(path.as_os_str().as_bytes()).ok()?;
    let mut stats = MaybeUninit::<libc::statvfs>::uninit();
    if unsafe { libc::statvfs(path.as_ptr(), stats.as_mut_ptr()) } != 0 {
        return None;
    }
    let stats = unsafe { stats.assume_init() };
    let total = stats.f_blocks as u64;
    let available = stats.f_bavail as u64;
    percentage(total.saturating_sub(available), total)
}

#[cfg(windows)]
fn volume_usage(path: &Path) -> Option<u64> {
    use std::os::windows::ffi::OsStrExt;
    use windows::{core::PCWSTR, Win32::Storage::FileSystem::GetDiskFreeSpaceExW};
    let mut path: Vec<u16> = path.as_os_str().encode_wide().collect();
    if path.is_empty() || path.contains(&0) {
        return None;
    }
    path.push(0);
    let (mut available, mut total) = (0u64, 0u64);
    unsafe {
        GetDiskFreeSpaceExW(PCWSTR(path.as_ptr()), Some(&mut available), Some(&mut total), None)
    }.ok()?;
    percentage(total.saturating_sub(available), total)
}

#[cfg(not(any(unix, windows)))]
fn volume_usage(path: &Path) -> Option<u64> {
    sysinfo::Disks::new_with_refreshed_list().iter()
        .filter(|d| path.starts_with(d.mount_point()))
        .max_by_key(|d| d.mount_point().as_os_str().len())
        .and_then(|d| percentage(d.total_space().saturating_sub(d.available_space()), d.total_space()))
}

impl NativeMonitor {
    pub fn new() -> Self {
        let mut sys = System::new();
        sys.refresh_cpu_usage();
        sys.refresh_memory();
        let home = std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" })
            .map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from(if cfg!(windows) { "C:\\" } else { "/" }));
        let mut obj = Self {
            sys,
            last_cpu: Instant::now(),
            last_disk: Instant::now(),
            home,
            connected: false,
            has_sample: false,
            cpu: 0,
            memory: None,
            disk: None,
        };
        obj.update_storage();
        obj
    }
    fn update_storage(&mut self) {
        self.disk = volume_usage(&self.home);
    }
    fn update(&mut self) {
        let elapsed = self.last_cpu.elapsed();
        if elapsed >= MINIMUM_CPU_UPDATE_INTERVAL {
            self.sys.refresh_cpu_usage();
            self.sys.refresh_memory();
            self.last_cpu = Instant::now();
            // Discard an average spanning a long idle/resume gap. The packaged
            // companion supplies a fresh bounded fallback until this native
            // delta has warmed again; no background sampling is needed.
            self.has_sample = elapsed <= MAX_CPU_SAMPLE_AGE;
            if self.has_sample {
                self.cpu = self.sys.global_cpu_usage().clamp(0.0, 100.0).round() as u64;
            }
        }
        self.memory = percentage(
            self.sys
                .total_memory()
                .saturating_sub(self.sys.available_memory()),
            self.sys.total_memory(),
        );
        if self.last_disk.elapsed() >= Duration::from_secs(3) {
            self.update_storage();
            self.last_disk = Instant::now();
        }
    }
    pub fn metrics(&mut self) -> Value {
        self.update();
        json!({"cpu":if self.has_sample{Some(self.cpu)}else{None},"memory":self.memory,"disk":self.disk})
    }
    fn pc(&self) -> Value {
        json!({"protocol":4,"voice_protocol":3,"usb_connected":self.connected,"usb_status":if self.connected{"Rust monitor USB linked"}else{"Rust monitor simulation"},"lab_mode":true})
    }
    fn status(&mut self) -> Value {
        self.update();
        let now = chrono::Local::now();
        let mut v = self.pc();
        let map = v.as_object_mut().expect("object");
        map.extend(json!({"cpu":if self.has_sample{Some(self.cpu)}else{None},"memory":self.memory,"disk":self.disk,"pc_activity":crate::presence::activity(),"clock_epoch":now.timestamp(),"clock_offset_minutes":now.offset().local_minus_utc()/60,"track":"Rust monitor lab","artist":"Media and AI disabled in this test","playing":false,"source":"","sources":0,"media_ready":false,"volume_kind":"unavailable","voice_ready":false,"voice_error":"Rust monitor lab: voice engine not connected","voice_backend":"","wake_ready":false,"deck_layout":{"configured":false,"revision":"","tiles":[]},"screen_awareness":{"enabled":false,"ready":false}}).as_object().unwrap().clone());
        v
    }
}
impl Default for NativeMonitor {
    fn default() -> Self {
        Self::new()
    }
}
impl Backend for NativeMonitor {
    fn linked(&mut self, linked: bool) {
        self.connected = linked;
    }
    fn request<W: Write>(
        &mut self,
        method: &str,
        path: &str,
        _: &[u8],
        r: &mut Reply<'_, W>,
    ) -> io::Result<()> {
        if method != "GET" {
            return r.answer(
                501,
                br#"{"error":"Read-only Rust monitor; use Build 38 for integrations"}"#,
            );
        }
        let value = match path {
            "/pc/status" => self.pc(),
            "/status" | "/media/status" => self.status(),
            "/deck/layout" => json!({"configured":false,"revision":"","tiles":[]}),
            "/voice/status" => {
                json!({"voice_ready":false,"voice_error":"Rust monitor lab","backend":"","voice_protocol":3,"wake_ready":false})
            }
            "/voice/preferences" => json!({"supported":false}),
            "/screen/status" => json!({"enabled":false,"ready":false}),
            _ => {
                return r.answer(
                    501,
                    br#"{"error":"Integration not implemented in native monitor"}"#,
                );
            }
        };
        let data = serde_json::to_vec(&value).map_err(|_| io::ErrorKind::InvalidData)?;
        r.answer(200, &data)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn long_idle_gap_never_reports_stale_cpu() {
        let mut monitor = NativeMonitor::new();
        monitor.last_cpu = Instant::now() - Duration::from_secs(6);
        monitor.has_sample = true;
        monitor.cpu = 42;
        assert!(monitor.metrics()["cpu"].is_null());
        assert!(monitor.metrics()["memory"].as_u64().is_some());
        std::thread::sleep(MINIMUM_CPU_UPDATE_INTERVAL + Duration::from_millis(10));
        assert!(monitor.metrics()["cpu"].as_u64().is_some_and(|v| v<=100));
    }
    #[test]
    fn only_home_volume_and_invalid_path() {
        let current = std::env::current_dir().unwrap();
        assert!(volume_usage(&current).is_some_and(|v| v <= 100));
        // Synthetically invalid path; never scan alternate volumes on failure.
        assert_eq!(volume_usage(Path::new("")), None);
    }
}
