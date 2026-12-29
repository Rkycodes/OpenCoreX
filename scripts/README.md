# Verification and experiment tools

Run commands from the repository root. Most readers can start with `make cold-warm`, `make verify`, or a command from the [evaluation index](../docs/evaluation/README.md).

| Tool | Role |
|---|---|
| [verify.sh](verify.sh) | RTL lint, unit and integration regressions, expected failures, and historical simulation checks |
| `run_*.py` | Build and run a workload, collect counters, and check measured outputs |
| `generate_*.py` and `*_trace.py` | Build program images and derive or replay expected behavior independently of RTL |
| `audit_*.py`, `check_*.py`, and reporting helpers | Validate or summarize benchmark evidence |
| [figures/](figures/) | Plot recorded results with Matplotlib |

The runners, generators, and trace tools stay at their recorded paths because some replay checks validate source hashes and paths. Historical receipts preserve the commands used at their recorded commit. The current figure commands use `scripts/figures/`.

Simulation builds and raw run logs go under `obj_dir/`. Some study and plot commands regenerate checked-in files under `docs/evaluation/` or `programs/`. Use a clean checkout or worktree when rerunning a study for the paper.

## Benchmark navigation

| Research topic | Entry points |
|---|---|
| [CPU and accelerator baselines](../docs/evaluation/topics/baselines.md) | `make cold-warm`, `make gemm-study`, `make gemm-large-audit`, `make mac-study` |
| [Memory and execution sensitivity](../docs/evaluation/topics/memory.md) | `make cache-study`, `make latency-sweep`, `make scaling-study`, `make tiling-study` |
| [Convolution and operand reuse](../docs/evaluation/topics/operand-reuse.md) | `make conv1-study`, `make conv1-weight-reuse-study`, `make cifar-conv1-study`, `run_cifar_chunked.py` |
| [Output placement and inference](../docs/evaluation/topics/output-placement.md) | `run_cifar_inference.py`, `audit_cifar_output_e2e.py`, `replay_cifar_output.py` |

See the study's report before executing regeneration commands. Study-specific figure paths and instructions are retained next to the measured evidence.
