# Release validation — 2026-12-21

Local Linux, Python 3.12, g++ 12-compatible C++17.

`PYTHONPATH=src:. python -m unittest discover -s tests -v`

**177 tests run: 173 passed, 4 skipped.**

All C++ sources compiled directly with g++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -pthread; native SPSC passed 200,000 ordered transfers. New real TCP healthy, refused and backlog tests passed. Two live RTNETLINK tests skipped on explicit EPERM; one namespace integration is opt-in and one local evidence fixture was absent. All 11 scale source/evidence/archive manifest entries matched SHA-256.

No paid infrastructure or remote CI was started. Test results are local, not an independent third-party certification.
