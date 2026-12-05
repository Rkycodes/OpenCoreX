# OpenCoreX

OpenCoreX is a SystemVerilog research platform for comparing a multicycle RISC-V CPU with digital near-memory offload. The CPU implements an RV32 instruction subset with scalar multiply and a custom multiply–accumulate instruction. It launches a single-lane INT32 matrix–vector accelerator through MMIO and waits for completion. Both engines share single-port RAM with one outstanding read. The accelerator can retain one operand vector between commands.

[Architecture and datapath](docs/architecture/README.md) · [MMIO and memory interface](docs/architecture/mmio-memory.md) · [Evaluation and paper evidence](docs/evaluation/README.md)

## Quick start

Use Linux or WSL with GNU Make, Bash, Python 3, and a C++ compiler. The recorded studies used Verilator 5.032. Run these commands from the root of a Git clone with history.

```sh
make cold-warm        # Check cold vector fill and warm reuse on the integrated design
make verify           # Run RTL lint, the regression suite, and historical counter checks
make gemm-large-audit # Check saved large-GEMM evidence without running RTL
make help             # List benchmark and replay targets
```

The cold/warm test compares two commands on the same operands and checks all 32 outputs. Its saved comparison records 16 vector RAM reads on the cold command and zero on the warm command. Both commands read 512 matrix words. [Comparison contract](docs/evaluation/comparison-contract.md)

## Selected results

| RTL experiment | Measured result |
|---|---|
| 128×128 GEMM, 20-cycle backing reads | CPU MAC fusion reduces tiled CPU cycles by 9.63%. Offload takes 56,970,095 cycles versus 98,390,864 for the fused CPU baseline, a 1.73× speedup. [GEMM and MAC comparison](docs/evaluation/mac-results/README.md) |
| Three synthetic CIFAR-shaped convolution slices | Weight retention wins at a five-cycle backing-read delay on all three slices. The measured crossovers against activation retention fall between two and four cycles. [Matched sweep](docs/evaluation/cifar-ram-latency-results/README.md#matched-sweep-results) |
| Full Conv2_1 on the 16 MiB RAM model | Activation retention wins at both measured delays. At five cycles it finishes 1,111,736 cycles ahead of weight retention, reversing the slice ranking. [Capacity study](docs/evaluation/cifar-ram-latency-results/README.md#storage-ledger-and-capacity) |

These are RTL simulation cycle counts for the specified configurations. Timing includes software packing and output handling where the workload requires them. The energy sensitivity analysis uses assumed cost coefficients.

## Repository layout

| Path | Contents |
|---|---|
| [rtl/](rtl/) | CPU, shared memory, accelerator, and integrated system |
| [tb/](tb/) | Self-checking unit tests, system tests, and benchmark benches |
| [programs/](programs/) | Checked-in program images and benchmark inputs |
| [scripts/](scripts/) | Verification, benchmark reproduction, and figure generation |
| [docs/](docs/) | Architecture, verification, recorded results, and development history |
