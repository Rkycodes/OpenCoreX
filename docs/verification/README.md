# Verification

Run `make verify` from the repository root for lint, unit and integration regressions, expected-failure cases and historical checks.

- [CPU-driven accelerator regression](pim-system-regression.md): warm reuse, invalidation, rejected commands and reset behavior.
- [Matched memory latency](matched-memory-latency.md): verification of controlled RAM delay experiments.
- [Experiment integration](experiment-integration.md): benchmark reference and integration boundaries.
- [Testbench tree](../../tb/): CPU, memory, accelerator, system and benchmark benches.
- [CI workflow](../../.github/workflows/verify.yml): automated Verilator regression and saved-evidence audit.

See [evaluation](../evaluation/README.md) for experiment-specific validation and limits.
