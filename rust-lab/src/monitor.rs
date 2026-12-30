//! A read-only native monitor. This is intentionally not the full PC Manager;
//! no API credentials, media controls, microphone, or screen capture exist here.
use crate::{Backend, Reply};
use serde_json::{Value, json};
use std::{
    io::{self, Write},
    path::PathBuf,
    time::{Duration, Instant},
};
use sysinfo::{Disks, MINIMUM_CPU_UPDATE_INTERVAL, System};
pub struct NativeMonitor {
    sys: System,
    disks: Disks,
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
impl NativeMonitor {
    pub fn new() -> Self {
        let mut sys = System::new();
        sys.refresh_cpu_usage();
        sys.refresh_memory();
        let home = std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" })
            .map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from(if cfg!(windows) { "C:\\" } else { "/" }));
        let disks = Disks::new_with_refreshed_list();
        let mut obj = Self {
            sys,
            disks,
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
        self.disk = self
            .disks
            .iter()
            .filter(|d| self.home.starts_with(d.mount_point()))
            .max_by_key(|d| d.mount_point().as_os_str().len())
            .and_then(|d| {
                percentage(
                    d.total_space().saturating_sub(d.available_space()),
                    d.total_space(),
                )
            });
    }
    fn update(&mut self) {
        if self.last_cpu.elapsed() >= MINIMUM_CPU_UPDATE_INTERVAL {
            self.sys.refresh_cpu_usage();
            self.sys.refresh_memory();
            self.last_cpu = Instant::now();
            self.has_sample = true;
            self.cpu = self.sys.global_cpu_usage().clamp(0.0, 100.0).round() as u64;
        }
        self.memory = percentage(
            self.sys
                .total_memory()
                .saturating_sub(self.sys.available_memory()),
            self.sys.total_memory(),
        );
        if self.last_disk.elapsed() >= Duration::from_secs(3) {
            self.disks.refresh(true);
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
