# Native performance candidate | based on verified RC5

Baseline commit: `323454a1e719c69746f81d8f453de4eb391d070b`. This is an
isolated performance candidate, not a production release or a full Rust rewrite.

## Changes and boundaries

- The opt-in Rust USB relay scans bounded serial read-ahead buffers and builds
  one write per BUSB1 frame instead of formatting directly into the port.
  It preserves maximum frame size, flush boundaries, binary payloads, partial
  writes, malformed-line recovery, nonce/replay checks and deadlines.
- The loopback Rust HTTP adapter batches request headers and avoids small TCP
  delayed acknowledgements. It retains the fixed authenticated loopback,
  method/path allowlist, body/response limits, stream handling and no retries.
- Native aggregate metrics query the required home volume only. The native CPU
  sampler starts at launch without holding readiness for the first delta.
  The first status can still need a genuine CPU interval (up to 120 ms);
  no fabricated zero/instant answer is substituted for an unready native delta.
- Legacy fallback measures CPU from shared aggregate counters once per 120 ms
  interval rather than blocking every request; RAM refresh is 200 ms and disk
  refresh is 3 s (same scale as the native monitor). No background polling.
- Windows explicit awareness requests reuse successful basename lookups only
  within a single snapshot and use the verified packaged Rust basename
  lookup when available. It uses the same already-discovered PID with limited
  query rights, discards the path, and falls back to the existing Python call.
  Window enumeration, focus, titles/game marker, display policy, and all
  media and privacy boundaries remain unchanged. No cache spans questions.
- Native USB remains opt-in, and no physical device behavior is claimed here.

## Reproduction and reporting

The branch-only `BOER Buddy native performance verification` workflow builds
baseline and candidate with Rust 1.101.0 on the same Linux/Windows runner,
runs the deterministic wire benchmark and three full regression rounds,
and uploads JSON performance evidence. It does not publish executables.

`tests/performance_benchmark.py` alternates three fresh processes per
configuration, uses temporary settings, synthetic media and visible-window
facts, actual authenticated local HTTP routes, 25 requests each, and four
request threads. It records process start to ready, first response after
ready, warmed median and p95, total concurrent request time, 1.5 s of idle
CPU and RSS (not full installed desktop memory). Compare end-to-end cold
latency using ready + first response; **do not confuse a faster readiness
signal with faster first status after readiness.**

`tests/performance_worker_benchmark.py` compares native workers with one
loopback fixture server and five alternating runs of 300 GETs, 300 small
POSTs and 64 precomputed artwork replies. `rust-lab/tests/perf_wire.rs`
also counts exact writes and bytes in memory and measures a 1 MiB synthetic
noise stream. These are software-path timings, not physical UART throughput.

`tests/windows_native_awareness_performance.py` uses an explicitly generated
fixture PID and synthetic visible windows; it records aggregate times and
lookup counts only. `tests/windows_native_perf_packaged.py` invokes the
actual packaged helper's native self-test and USB self-test, launches with USB
disabled, and checks the live local status and system-awareness route.

No provider account, screen capture, live media action, microphone, physical
USB, cloud inference, or actual user private activity is part of this
benchmark. Native media actions remain unchanged. Physical CrowPanel,
real user Windows performance and final publisher trust remain release gates.
