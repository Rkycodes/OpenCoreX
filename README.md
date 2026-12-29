# OpenCoreX

**An open SystemVerilog CPU–accelerator research platform for studying operand reuse, memory latency, and hardware–software codesign.**

[![RTL verification](https://github.com/Rkycodes/OpenCoreX/actions/workflows/verify.yml/badge.svg)](https://github.com/Rkycodes/OpenCoreX/actions/workflows/verify.yml)

[Research paper](paper/OpenCoreX_v1.pdf) · [Architecture](docs/architecture/README.md) · [Evaluation and reproduction](docs/evaluation/README.md) · [Verification](docs/verification/README.md) · [Roadmap](docs/roadmap.md)

## Research

**OpenCoreX: Exploring Operand Reuse and Output Placement in a CPU–Accelerator System**
Robel Kidus Yaee · University of Virginia · 2026
Independent study report | [Read the paper (PDF)](paper/OpenCoreX_v1.pdf)

OpenCoreX investigates when digital near-memory offload improves whole-job execution, and how that benefit depends on operand residency, shared-memory timing, and software output organization. The same datapath supports activation-retaining and weight-retaining convolution mappings.

## Architecture

![OpenCoreX system architecture](paper/figures/system.svg)

The multicycle RISC-V-subset CPU submits blocking MMIO commands to a digital INT32 matrix–vector accelerator. Both engines use shared single-port RAM; the accelerator retains one operand vector in its private buffer.

![Digital accelerator datapath](paper/figures/accelerator.svg)

| Component | v1 design |
|---|---|
| CPU | Multicycle RV32 subset, scalar MUL, custom MAC |
| Instruction cache | Optional 512 B; CPU data accesses bypass it |
| Accelerator | One INT32 MAC lane; 32-bit modular accumulation |
| Private vector buffer | Parameterized; 128 × 32 bits (512 B) in the CIFAR experiments |
| Memory | Shared single-port RAM, one outstanding read; 1 or 16 MiB in the evaluated convolution configurations |
| Control | MMIO descriptor, command validation, blocking execution and completion |

[Architecture details](docs/architecture/README.md) · [MMIO contract](docs/architecture/mmio-memory.md) · [Paper figures](paper/figures/)

## Main findings

- On 128 × 128 GEMM with 20-cycle backing reads, CPU MAC fusion reduces tiled CPU cycles by 9.63%. Accelerator offload achieves **1.73×** speedup over the fused CPU baseline in that configuration.
- Weight retention becomes preferable as backing-memory delay increases across the evaluated convolution slices. Full-layer output handling can reverse this ranking.
- Direct placement eliminates a separate CPU gather without changing the accelerator RTL. At L=2, it reduces full Conv2_1 cycles by **0.65%** versus weight retention with gather and puts weight retention **0.024%** ahead of activation retention. The significance is the mapping reversal, not a large speedup.

![Operand reuse policy reversals](paper/figures/policy-reversals.svg)

| Full Conv2_1 at L=2 | Measured whole-job cycles |
|---|---:|
| Activation retention | 195,935,188 |
| Weight retention + separate gather | 197,169,660 |
| Weight retention + direct placement | **195,888,951** |

All 32,768 output elements pass in the completed direct-placement comparisons at L=1 and L=2; all 1,280 accelerator command intervals match the separate-gather weight control at each delay.

[Output-placement evidence](docs/evaluation/cifar-output-results/README.md) · [Evaluation guide](docs/evaluation/README.md)

Results are RTL simulation cycles under the stated configurations, not silicon measurements. L=3–5 full-layer direct-placement totals are replay-based projections; modeled energy is not measured physical energy.

## Quick start

Use Linux or WSL, GNU Make, Bash, Python 3, Git and a C++ compiler. The recorded studies used Verilator 5.032. A checkout with Git history is required for historical evidence audits.

```sh
git clone https://github.com/Rkycodes/OpenCoreX.git
cd OpenCoreX
make cold-warm
make verify
make gemm-large-audit
make help
```

The cold/warm test verifies all 32 outputs and checks vector residency. The cold command reads 16 vector words; the warm command reads none. Both read 512 matrix words.

## Repository

| Path | Contents |
|---|---|
| [rtl/](rtl/) | CPU, memory, accelerator and integrated system RTL |
| [tb/](tb/) | Unit, integration and benchmark testbenches |
| [programs/](programs/) | Program images and benchmark inputs |
| [scripts/](scripts/README.md) | Verification, reproduction and analysis tools |
| [paper/](paper/) | Research report and canonical figures |
| [docs/architecture/](docs/architecture/README.md) | Datapaths, interfaces and architecture |
| [docs/evaluation/](docs/evaluation/README.md) | Experimental studies, results and reproduction |
| [docs/verification/](docs/verification/README.md) | Verification boundaries and regressions |
| [docs/history/](docs/history/) | Historical design decisions and development log |

## Future work

v1 is the completed RTL research study. v1.x will focus on infrastructure and memory-interface realism; v2 is a separate proposed architecture study of long-context attention and KV-cache workloads. See the [roadmap](docs/roadmap.md). Neither planned work nor physical design is represented as completed.

## Acknowledgments

OpenCoreX v1 was developed as an independent research project at the University of Virginia under the supervision of Professor Xiaoxuan Yang. The author gratefully acknowledges her guidance in architecture, experimental methodology, literature review, and interpretation of research findings.

## License

OpenCoreX's original RTL, verification and benchmark code, scripts, and associated technical documentation are licensed under the [MIT License](LICENSE). Copyright (c) 2026 Robel Kidus Yaee.

The research paper and its canonical figures in `paper/` (including rendered copies elsewhere in the repository) are excluded from the MIT license and are copyright Robel Kidus Yaee, 2026; all rights reserved. Third-party materials remain subject to their respective terms.
