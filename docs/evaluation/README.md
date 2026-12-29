# Research evaluation

Start with the [paper](../../paper/OpenCoreX_v1.pdf). The evaluation progresses from controlled CPU/accelerator baselines to operand residency and whole-job output handling. The four topic guides organize the results without relocating recorded data or changing the paths used by historical scripts and provenance.

## Research progression

| Topic | Question | Main result |
|---|---|---|
| [1. CPU and accelerator baselines](topics/baselines.md) | What is a defensible comparison against offload? | Tiled CPU MAC fusion improves the CPU baseline; offload retains an advantage under the studied configurations. |
| [2. Memory and execution sensitivity](topics/memory.md) | How do read latency, instruction fetch, and tiling change execution? | Data traffic and overhead must be counted at the whole-job boundary. |
| [3. Convolution and operand reuse](topics/operand-reuse.md) | When should activations or weights be resident? | The preferred mapping changes with read latency and workload/output layout. |
| [4. Output placement and inference](topics/output-placement.md) | Can software output organization reverse the mapping ranking? | Direct placement removes a gather pass and reverses the measured full Conv2_1 ordering at L=2. |

## Main results

| Experiment | Result | Evidence |
|---|---|---|
| 128 × 128 GEMM, L=20 | MAC fusion: 9.63% fewer tiled CPU cycles; offload: 56,970,095 vs 98,390,864 fused CPU cycles | [MAC study](mac-results/README.md) |
| Three matched convolution slices | All favor weight retention at L=5; observed crossover delays between L=2 and L=4 | [RAM latency sweep](cifar-ram-latency-results/README.md#matched-sweep-results) |
| Full Conv2_1, separate gather, 16 MiB | Activation retention wins at the L=1 and L=5 capacity endpoints | [Capacity results](cifar-ram-latency-results/capacity-programs.csv) |
| Full Conv2_1, direct placement, L=2 | 195,888,951 cycles versus 197,169,660 with gather and 195,935,188 with activation retention | [End-to-end counters](cifar-output-results/end-to-end-programs.csv) |

## Paper figure and claim map

| Figure | Evidence / specification |
|---|---|
| [System architecture](../../paper/figures/system.pdf) | [Architecture](../architecture/README.md), [system RTL](../../rtl/system/) |
| [Accelerator datapath](../../paper/figures/accelerator.pdf) | [Accelerator RTL](../../rtl/pim/), [MMIO and memory interface](../architecture/mmio-memory.md) |
| [Reuse policies](../../paper/figures/reuse-policies.pdf) | [Convolution mapping](vgg-conv1_1-mapping.md), [weight reuse](vgg-conv1_1-weight-reuse.md) |
| [Output placement](../../paper/figures/output-placement.pdf) | [Direct placement study](cifar-output-results/README.md) |
| [Policy reversals](../../paper/figures/policy-reversals.pdf) | [Slice runs](cifar-ram-latency-results/programs.csv), [capacity endpoints](cifar-ram-latency-results/capacity-programs.csv), [integrated direct runs](cifar-output-results/end-to-end-comparisons.csv) |
| [Output cost](../../paper/figures/output-cost.pdf) | [Output replay](cifar-output-results/output-replay.csv), [replay comparisons](cifar-output-results/comparisons.csv), [integrated counters](cifar-output-results/end-to-end-programs.csv) |

## Reproduction

Read the [methodology](evaluation-methodology.md), [event accounting](pim-event-accounting.md), [comparison contract](comparison-contract.md), and [memory response policy](memory-response-policy.md). Each topic guide points to the existing study report and exact commands. Run from a checkout with Git history; use a fresh clone or worktree for commands that regenerate tracked output. See [script navigation](../../scripts/README.md) and `make help`.

Review the corresponding provenance receipt before replay: source revision, working-tree state, source hashes and invocation. The [CIFAR sweep and capacity report](cifar-ram-latency-results/README.md#matched-sweep-results) documents runs with uncommitted source changes: five distinct recorded hashes across `generate_conv1.py`, `run_cifar_chunked.py`, and `opencorex_chunked_conv_tb.sv.in` are not recoverable from the v1 candidate's reachable Git history. Those CSVs and receipts remain historical evidence, not exactly reconstructible measurements from a commit alone.

## Measurement limits

- Integrated direct-placement results exist at L=1 and L=2. L=3–5 direct-placement full-job totals are replay-based projections, not integrated measurements.
- Energy coefficients are assumptions; area, frequency, post-layout power and gate-level timing are not reported as measured.
- The convolution comparisons use synthetic CIFAR VGG-16 layer shapes and INT32 modular arithmetic. Do not interpret them as complete network latency or accuracy.
- Original CSVs, trace files, scripts, and receipts remain at their recorded paths to preserve reproducibility.

Two older offline audit targets, `make conv1-audit` (after `make conv1-proof`) and `make conv1-weight-reuse-audit`, reject the current research baseline because their archived source hashes for `scripts/generate_conv1.py` differ from the current file. This behavior is also present at the paper's cited commit. The archived results and receipts have been preserved; these targets do not certify an exact replay at this revision.

Likewise, the older `make gemm-check`, `make scaling-check`, and `make tiling-check` targets reject strict archived source/command identity comparisons at the paper's cited revision. The archived source hash lists contain five, four and four mismatching entries, respectively, relative to this baseline; the GEMM and tiling receipts also record absolute command paths and an earlier Verilator package build. Use the archived evidence, or reconstruct the recorded sources and environment before claiming exact reproduction. The separate `make gemm-large-audit` validates the historical large-GEMM evidence independently.
