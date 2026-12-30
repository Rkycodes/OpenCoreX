# Verification

Run `make verify` from the repository root for lint, unit and integration regressions, expected-failure cases and historical checks.

- [CPU-driven accelerator regression](pim-system-regression.md): warm reuse, invalidation, rejected commands and reset behavior.
- [Matched memory latency](matched-memory-latency.md): verification of controlled RAM delay experiments.
- [Experiment integration](experiment-integration.md): benchmark reference and integration boundaries.
- [Testbench tree](../../tb/): CPU, memory, accelerator, system and benchmark benches.
- [CI workflow](../../.github/workflows/verify.yml): automated Verilator regression and saved-evidence audit.

See [evaluation](../evaluation/README.md) for experiment-specific validation and limits.

## Standalone AXI fabric smoke test

Run `make axi-ip-smoke` in WSL2 with Git, Python 3, Make, a C++ compiler, and Verilator 5.032. Set `VERILATOR` to the executable path if needed. The first run fetches the pinned PULP AXI and dependency revisions into the ignored `obj_dir/axi-ip-smoke/deps` directory. Their original notices stay with those checkouts. Compiler warnings are recorded in `obj_dir/axi-ip-smoke/build.log`.

Two synthetic initiators exercise the PULP crossbar, the AXI4-to-AXI4-Lite converter, and accelerator-port isolation against RAM and register stubs. The test covers request contention, staggered write channels, response backpressure, error routing, exactly-once register writes, and isolation after a partially issued write while the CPU path stays live. The ordinary `make verify` flow is independent of this target.
