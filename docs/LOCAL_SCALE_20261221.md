# Local scale and fault evidence (2026-12-21)
The new C++17 epoll TCP load generator creates actual TCP sockets, verifies the handshake and a one-byte application acknowledgment, and independently counts server accepts and greetings. Abortive client close limits TIME_WAIT; this is not a graceful-close benchmark or WAN/FRR test. Four concurrent 256-inflight runs of 2.5M each completed 10M/10M handshakes and acks, zero errors. Per-run p99 ack latency 5.0–5.44 ms, approximately 60K connections/s per run; four processes share a host. Latency histogram is floored to 1 us and capped at 100 ms; raw samples every 1,024 successes and all errors.
1,250 fresh socket/listener episodes (500 refused, 500 listener backlog without accept, 250 healthy), 64 attempts each. Classification uses acknowledgment count and errno, with 1,000/1,000 injected endpoint faults distinguished and 0/250 false alarms; this is a deliberately constrained classifier, not routing diagnosis.
New UDP batch publisher uses sendmmsg with 64-datagram bursts. Receiver uses configurable recvmmsg batch and fixed duplicate history with constant-time ascending-sequence path. At offered 350K packets/s per trial, ten 10M trials, three concurrent: 100M sent, 99,967,530 received and processed, 32,470 missing before application queue; zero application queue drops; 7/10 complete. Earlier 500K target pilot lost 849 of 2M, 1/2 complete. No claim of physical NIC or lossless 100M.
FRR remains **blocked**: no local daemon/container runner, network namespace creation does not permit the required RTNETLINK operations. See preflight output. Existing static-route evidence is inherited, not newly reproduced. No paid machines used.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j2
ctest --test-dir build --output-on-failure
python scripts/tcp_scale_campaign.py --binary build/tcp_scale --out lab-output/tcp10m --scale --parallel 4
python scripts/tcp_scale_campaign.py --binary build/tcp_scale --out lab-output/tcpfault --parallel 4
python scripts/benchmark_sendmmsg_scale.py --receiver build/udp_pipeline --sender build/udp_sendmmsg --out lab-output/udp100m --count 10000000 --rate 350000 --batch 64 --trials 10 --parallel 3
python scripts/benchmark_sendmmsg_scale.py --receiver build/udp_pipeline --sender build/udp_sendmmsg --out lab-output/udp-pilot --count 1000000 --rate 500000 --trials 2
```
All trial reports, including failed delivery, are in [evidence](../evidence/scale-20261221/); archived raw TCP samples have per-trial SHA-256. No per-datagram payload archive was collected; native counters and latency summaries are the raw UDP observations.
