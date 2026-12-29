# OpenCoreX roadmap

## v1 — completed research baseline

- [x] Multicycle RISC-V subset CPU, scalar MUL and custom MAC.
- [x] Shared RAM transport, blocking MMIO digital accelerator, vector residency and one INT32 MAC lane.
- [x] Optional instruction cache and matched CPU/accelerator benchmarks.
- [x] Convolution operand-reuse, memory latency, full-layer and output-placement studies.
- [x] Integrated RTL output validation for the completed comparisons.
- [ ] Publish the research artifact after review.

See the [paper](../paper/OpenCoreX_v1.pdf), [evaluation](evaluation/README.md), and [historical milestone checklist](history/roadmap-v1.md).

## v1.x — infrastructure and realism (planned)

- [ ] Integrate AXI IP (define interface and legal transaction subset; verify protocol and backpressure).
- [ ] Evaluate realistic external DRAM modeling with configurable timing, bandwidth and request concurrency.
- [ ] Improve CPU/memory integration only where needed; preserve the original v1 baseline and the optional instruction cache.
- [ ] Add interface regressions and matched memory experiments before making performance claims.

## v2 — long-context attention architecture research (proposed)

- [ ] Narrow the literature review and identify a defensible accelerator research question.
- [ ] Build Python analytical models for batch-one decode attention: Q length 1, context lengths including 32K and 128K, head dimension 128.
- [ ] Compare operand distribution, memory bandwidth, static PE partitions, and online softmax/partial-sum scheduling; evaluate precision separately.
- [ ] Select a promising candidate using controlled analytical comparisons, then develop a cycle-level model and verified RTL.
- [ ] Evaluate physical implementation (synthesis, PnR, timing, area and post-PnR gate-level simulation where feasible).
- [ ] Revisit CPU integration and full LLM acceleration only if justified by scope and evidence.

The v2 architecture and physical-design targets are not yet implemented.
