# CPU and accelerator baselines

Establish correctness and fair whole-job comparisons before changing operand retention.

| Study | Evidence / commands |
|---|---|
| Cold/warm residency | [Comparison contract](../comparison-contract.md); `make cold-warm` |
| Small GEMM (16, 32) | [Report](../gemm-results/README.md); `make gemm-study` |
| Large GEMM (64, 128) | [Report](../gemm-large-results/README.md); `make gemm-large-study`, `make gemm-large-audit` |
| CPU MAC instruction fusion | [Report](../mac-results/README.md); `make mac-study` |

Match matrix size, cache setting, read delay, and whole-job boundary. Compare tiled MUL+ADD with tiled MAC to isolate instruction fusion. The fused-CPU comparison is not a comparison against arbitrary production RISC-V CPUs. See [GEMM contract](../gemm-contract.md) and [large GEMM contract](../gemm-large-contract.md).

[Back to evaluation](../README.md)
