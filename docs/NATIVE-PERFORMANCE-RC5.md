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
  refresh is 3 s (same scale as the native monitor). Both native and legacy
  CPU delta samplers rewarm after gaps longer than 5 s, avoiding a misleading
  long-idle average. The first request after an idle gap pays only one fresh
  interval. No background polling.
- Windows explicit awareness requests reuse successful existing basename
  lookups only within a single snapshot. The experimental native FFI basename
  lookup was measured and removed because it was slower than psutil.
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

## Initial measured results

These are measurements of the initial optimized candidate `86bf9439e002403d5ac9fd6e951a7d88b7854a42`
in [CI run 52980642968](https://github.com/Thatboer/Boer-Buddy/actions/runs/52980642968).
The later 5-second freshness bound does not intentionally change the regular
polling workload; rerun the same comparison when evaluating the follow-up.

| Linux CI workload | Exact RC5 | Candidate |
|---|---:|---:|
| Legacy full status median | 121.620 ms | 0.531 ms |
| Legacy overview median | 121.695 ms | 0.590 ms |
| Legacy 25 requests, 4 concurrent threads | 3020.014 ms | 11.821 ms |
| Native warmed full status median | 0.558 ms | 0.552 ms |
| Native readiness from spawn | 306.888 ms | 102.201 ms |
| Native first status **after readiness** | 1.261 ms | 112.733 ms |
| Approximate combined native cold (ready + first) | 308.149 ms | 214.934 ms |
| Legacy idle process RSS | 32.652 MiB | 32.770 MiB |
| Native idle process RSS | 33.293 MiB | 33.305 MiB |
| Idle CPU (all four source-process cases) | 0% | 0% |
| Rust wire writes, 1,000 JSON replies | 14,005 | 3,001 |
| Rust wire writes, 128 artwork replies | 37,888 | 6,400 |
| 1 MiB synthetic line-noise scan median | 24.978 ms | 0.312 ms |
| Synthetic loopback GET median | 286.304 µs | 283.791 µs |
| Synthetic loopback POST median | 325.553 µs | 311.306 µs |
| Synthetic loopback artwork median | 450.558 µs | 428.099 µs |
| Worker CPU time for each 664-request workload | 0.120 s | 0.080 s |
| Worker RSS | 2.426 MiB | 2.410 MiB |

Source service fixture timings are not guarantees on Jesse's PC. Native
steady-state status and memory are effectively unchanged. A first-use CPU
interval is moved from launch to the first cold status when necessary; the
combined cold interval is shorter but the first status after readiness is
not. On the local test host the worker's binary-artwork median was slightly
worse despite a lower p95 and fewer writes. The in-memory writer benchmark
counts Write calls, not OS syscalls, and the additional frame copy can cost
CPU even with fewer serial API calls. No real UART benchmark is claimed.

A separate local experiment avoiding allocation of a full Rust JSON Value
tree showed approximately 1 ms saved per synthetic 65 KiB request. It was
deliberately not included: at physical serial speed the gain is small and
existing malformed JSON semantics are more valuable than that optimization.

## Actual Windows CI evidence and deliberately discarded optimization

The same initial candidate's Windows job also passed all three 2161-case PC
regressions, three 55-case native integrations, and the actual packaged
BOER-PC.exe native/USB self-tests and live system-awareness check with USB
disabled. The helper's measured readiness was approximately 2.01 s on that
runner; there is no comparable packaged RC5 startup measurement in this run.

| Windows CI source/worker workload | Exact RC5 | Initial candidate |
|---|---:|---:|
| Legacy full status median | 136.008 ms | 12.636 ms |
| Legacy overview median | 135.608 ms | 11.748 ms |
| Legacy 25-request concurrent batch | 3040.184 ms | 47.347 ms |
| Native startup readiness | 739.914 ms | 545.067 ms |
| Native first status after readiness | 12.714 ms | 12.234 ms |
| Approximate combined native cold | 752.628 ms | 557.301 ms |
| Native warmed status median | 1.518 ms | 13.928 ms |
| Native warmed status p95 | 16.187 ms | 17.297 ms |
| Native concurrent batch | 62.933 ms | 62.626 ms |
| Native RSS | 39.379 MiB | 39.363 MiB |
| Legacy RSS | 34.109 MiB | 34.102 MiB |
| Idle CPU all cases | 0% | 0% |
| Worker artwork median | 1720.6 µs | 1463.8 µs |
| Worker CPU time per 664-request workload | 0.281 s | 0.234 s |
| Worker RSS | 7.172 MiB | 7.156 MiB |

Windows source timings show scheduler/timer jitter even on identical
pc/status paths. Native steady-state latency did **not** improve reliably;
only the faster cold path and unchanged concurrent batch are supported.

Most importantly, the experimental Rust basename FFI was **slower** than
the existing psutil call (26.843 vs 9.586 µs per fixture PID). The initial
eight-window snapshot's total scan improved from 550.013 to 508.133 µs
because repeated queries for the same PID dropped from 8 to 1. The final
candidate removes that FFI and preserves only the existing basename lookup
with a bounded request-local cache. Actual Windows cache-only measurements
are collected by the final branch workflow. No user process names, paths,
screen pixels or window titles are stored in performance reports.
