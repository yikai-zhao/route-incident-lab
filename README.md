# Route Incident Lab

A Linux/C++17 lab for investigating networking failures, concurrent packet processing, and latency/CPU trade-offs using real sockets and reproducible controlled experiments.

[Local release validation](docs/RELEASE_VALIDATION_20261221.md)

## Measured results

| Experiment | Result |
|---|---|
| Concurrent TCP | 10,000,000 completed loopback handshakes and application acknowledgments |
| Batched UDP | 100,000,000 sent; 99,967,530 received and processed |
| Batch vs scalar | 58.5% fewer receive system calls per packet in paired trials |
| TCP endpoint faults | 1,000/1,000 classified; 0/250 healthy controls flagged |
| Static-route faults | Three documented Linux namespace runs with TCP/RTNETLINK evidence |

[Scale experiment and commands](docs/LOCAL_SCALE_20261221.md) · [Paired receive benchmark](docs/UDP_SCALE_20261221.md) · [Static-route lab](docs/CORE_EVIDENCE_20261108.md)

The data path uses nonblocking sockets, epoll, sendmmsg/recvmmsg and a bounded single-producer/single-consumer (SPSC) queue. The routing lab correlates kernel routing events with TCP outcomes.

## Dynamic BGP validation (2026-11-17)

Real FRR/Containerlab BGP failover **has not been executed in this development environment**. A new [nine-trial local campaign with an independent evidence gate](docs/FRR_LIVE_CAMPAIGN.md) turns that gap into a reproducible operator procedure. The existing Linux static-route fault experiment must not be described as dynamic BGP reconvergence.

## Two engineering problems

**1. Packet processing under load (C++17/Linux).** The two-thread UDP receiver uses nonblocking sockets, `epoll`, optional batched `recvmmsg`, a preallocated bounded SPSC queue, and per-stream sequence accounting. It independently tracks malformed messages, queue drops, available kernel RX overflow signals and application queue residence. A loopback-only C++ publisher paces with absolute `CLOCK_MONOTONIC` deadlines and measures the *actual* `sendto` rate and jitter.

**2. Routing failure and recovery.** A local Linux namespace lab injects primary-link failure, backup failover and a forwarding blackhole. It correlates Linux RTNETLINK observations with TCP connection outcomes. The separate FRRouting/Containerlab three-router BGP topology is provisioned as a reproducible target; **real live BGP failover has not been verified here**.

## What the experiments actually showed

- **Real backpressure control:** three paired paced Linux UDP trials (600 datagrams each) had 0 control queue drops versus 418 deliberately induced application queue drops per pressured run; full receiver accounting and matched achieved publisher rates passed in 3/3 pairs. This is a controlled failure reproduction, **not** wire loss or a throughput claim. [Method and raw-summary evidence](docs/UDP_BACKPRESSURE_CASE_STUDY.md).
- The SPSC ring transferred **200,000 ordered items** between threads in its correctness test, including explicit full/empty behavior. Targeted ThreadSanitizer and ASan/UBSan checks were performed. This is not a performance throughput claim.
- An earlier 5-pair, pinned, sender-paced-by-Python loopback experiment showed a median **queue-residence p99 of 366.8 us (sleep) vs 73.5 us (spin)** while process active CPU per frame increased **12.2 to 114.1 us**. It is one workload on one container, not a generally repeatable improvement.
- More recent C++ publisher tests found **no stable tail-latency winner** across run conditions. The publisher can miss a requested rate even when all frames arrive. The benchmark now rejects comparisons unless both runs have full frame integrity, each publisher is within **±10% of the target**, and the two achieved rates are within **5% of each other**. The latest 6/6 pairs passed these controls; an earlier high-load experiment had only 7/9 comparable pairs. See [experimental evidence and limitations](docs/NATIVE_PACING_VALIDATION.md). A [separate read-only raw-trial eligibility audit](docs/NATIVE_PAIR_ELIGIBILITY.md) rechecks archived pairs against the published ±10%/5% controls; it also records conditions where Spin is worse.
- **Event-driven consumer wakeup (2026-11-10):** added an opt-in Linux `eventfd` mode alongside Sleep and Spin. Across two randomized localhost campaigns (**54 real UDP socket trials; 18/18 rate-matched three-mode groups**), event-driven waiting reduced receiver active CPU versus Sleep, but queue-residence p99 varied substantially; **no stable low-latency speedup is claimed**. The implementation makes one notification syscall per accepted packet. [Complete reproducible methodology and caveats](docs/EVENTFD_WAKEUP_STUDY.md).
- The namespace lab has three documented successful local runs with TCP/RTNETLINK evidence, but those are **static-route failures**, not timed dynamic BGP reconvergence.

The main lesson is that lowering application queue residence with busy-spin consumes CPU and can lose its advantage under scheduling contention. We deliberately keep failed trials rather than present a selectively favorable p99 number.

## Reproduce (local Linux, no paid infrastructure)

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j2
ctest --test-dir build --output-on-failure
python3 -m unittest discover -s tests -p test_udp_pipeline.py -v
python3 -m unittest discover -s tests -p test_native_sender.py -v
python3 scripts/benchmark_native_sender.py \
  --receiver build/udp_pipeline --sender build/udp_publisher \
  --output lab-output/native-pacing --pin --rates 1000 3000 5000 \
  --repeats 3 --count 600
```

`--pin` needs at least three permitted logical CPUs. The script writes each sender/receiver result and its failure reasons, plus a complete paired summary, to `lab-output/` (intentionally not checked in). CPU load, Linux scheduling and container quotas affect results. The full repository check is `bash scripts/verify_local.sh`; some tests need Linux namespace privileges or optional Docker/Containerlab and cannot be presumed green just because the UDP tests pass.

For routing reproduction, see [isolated kernel lab](docs/CORE_EVIDENCE_20261108.md), [kernel observability](docs/KERNEL_OBSERVABILITY.md), and [three-router BGP instructions](labs/three-router/README.md).

**Latest correctness audit (2026-11-10):** A final batched `recvmmsg` call previously could remove extra kernel datagrams beyond the target without counting them. The receiver now bounds the last batch and enforces syscall-consumed versus processed-datagram accounting. This is a reliability correction, **not** a latency improvement. [Reproduction and limits](docs/UDP_RECEIVE_TARGET_AUDIT.md).

**New real-socket measurement (2026-11-10):** Two independently repeated, randomized 4-mode receiver experiments (48 actual Linux UDP trials; all 12 matched mode-groups passed pacing/integrity checks) compared `recvmsg`/`recvmmsg` and sleep/spin under the same C++ parser and queue. Busy spin consistently cost far more active CPU, while queue p99 rankings varied markedly between campaigns; at 1k–5k paced pps `recvmmsg` rarely batched multiple packets. **No general speedup claimed.** [Reproduction, rejected claims and source-hash-linked evidence](docs/UDP_NATIVE_RECEIVER_COMPARISON.md).

**Measured hot-path storage change (2026-11-10).** In three matched real UDP receiver pairs, bounded preallocation eliminated 9 per-trial latency-sample vector capacity growth events (9 → 0). This is not evidence of a stable CPU or p99 latency improvement. [Reproduction and raw comparison](docs/HOTPATH_STORAGE_20261110.md).

## Important boundaries

- **Not measured:** NIC hardware timestamps, exchange market data, wire-to-wire latency, maximum sustainable line rate, cross-host time synchronization, `perf` flamegraphs, or real BGP convergence times.
- C++ publisher `sendto()` success is not proof of receiver delivery; a gap in sequence IDs is not automatically network packet loss.
- Data is synthetic and local. No production/customer or employer data is included. No GitHub Actions, hosted CI, paid cloud, or external API required.

[Measurement details](docs/LOW_LATENCY_RECEIVE_BENCHMARK.md) · [SPSC architecture](docs/SPSC_PIPELINE.md) · [Test status](docs/TEST_STATUS.md) · [License](LICENSE)
