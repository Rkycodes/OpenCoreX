# Evaluation

Each result page links its measured data and explains its workload and timing boundary. See the [methodology](evaluation-methodology.md) and [event accounting](pim-event-accounting.md) for counter definitions.

| Study | What it measures | Run |
|---|---|---|
| [CIFAR backing-memory sweep](cifar-ram-latency-results/README.md) | Retention crossovers, capacity, and full-layer endpoints | `python3 scripts/run_cifar_chunked.py conv1_2 conv2_1 conv2_2 --delay 1 2 3 4 5 --run-id matched-1mib` |
| [Full CIFAR Conv1_1](cifar-conv1-results/programs.csv) | Full-layer CPU and offload endpoints | `make cifar-conv1-study` |
| [Full Conv2_1 activation tiles](cifar-design-space-results/README.md) | Cold versus warm activation tiles at widths 32 and 64 | See the study's reproduction commands |
| [Direct output placement](cifar-output-results/README.md) | Full-layer endpoints at L=1/2 and output-phase replays at L=1–5 | See the study's reproduction commands |
| [CIFAR forward pass](cifar-inference-results/inference.json) | Deterministic tiled forward-pass validation | `python3 scripts/run_cifar_inference.py --run-id v1-replay` |
| [Small Conv1_1](conv1-results/README.md) and [weight reuse](conv1-weight-reuse-results/README.md) | Mapping and output-layout costs | `make conv1-study conv1-weight-reuse-study` |
| [CPU MAC](mac-results/README.md) | Instruction fusion on tiled GEMM | `make mac-study` |
| [GEMM 16/32](gemm-results/README.md) and [GEMM 64/128](gemm-large-results/README.md) | End-to-end matrix multiplication | `make gemm-study gemm-large-study` |
| [Tiling](tiling-results/README.md) and [scaling](scaling-results/README.md) | Reduction-length and output-count sensitivity | `make tiling-study scaling-study` |
| [Instruction cache](cache-results/README.md) and [matched RAM latency](latency-results/README.md) | Instruction-refill and shared-memory timing effects | `make cache-study latency-sweep` |

Use a fresh checkout or worktree when regenerating tracked results. See `make help` for saved-evidence checks and offline audits.

## Paper evidence

| Claim to support | Primary evidence | Comparison boundary |
|---|---|---|
| CPU instruction fusion narrows the GEMM offload gap | [Measured cycles and traffic](mac-results/programs.csv) and [source and command provenance](mac-results/provenance.json) | Match matrix size, memory delay, cache policy, and timing window. Compare tiled MUL+ADD with tiled MAC to isolate instruction fusion. |
| Backing-read delay changes which operand should be retained | [Matched slice runs](cifar-ram-latency-results/programs.csv), [phase breakdown](cifar-ram-latency-results/crossover-phases.svg), and [run receipts](cifar-ram-latency-results/provenance.json) | Keep the slice, RAM size, arithmetic, and canonical output layout fixed. Include packing, partial sums, and output gathering. |
| Full-layer scheduling can reverse a slice result | [Capacity and full-layer results](cifar-ram-latency-results/capacity-programs.csv) and [run receipts](cifar-ram-latency-results/capacity-provenance.json) | Report the full Conv2_1 endpoints at L=1 and L=5 with the 16 MiB model and distinguish them from the 32-filter slice. |

The follow-up [output-placement study](cifar-output-results/README.md) tests a different output schedule from the separate-gather capacity results above. Its completed full-layer measurements cover L=1 and L=2; L=3–5 direct-placement totals are replay-based projections. The [activation-tile study](cifar-design-space-results/README.md) separately isolates resident-vector reuse across narrower filter tiles.

Start with the measured CSV and its corresponding receipt for each paper figure. Check the receipt's revision, recorded working-tree changes, source hashes, and invocation before replaying. A revision alone does not identify the exact measured source when the receipt records local changes. Report energy estimates separately from measured cycles and traffic. Use the [tooling index](../../scripts/README.md) for figure regeneration and output locations.

The CIFAR sweep and capacity receipts include runs made with uncommitted source changes. Five distinct recorded source hashes across `generate_conv1.py`, `run_cifar_chunked.py`, and `opencorex_chunked_conv_tb.sv.in` are not recoverable from the v1 candidate's reachable Git history. The CSVs and receipts remain the historical evidence; those runs cannot be claimed as exact source reconstructions from a commit alone. Use the clean replay cases identified in the [study report](cifar-ram-latency-results/README.md#matched-sweep-results) to distinguish verified replays from original measurements.
