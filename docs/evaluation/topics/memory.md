# Memory and execution sensitivity

Isolate memory latency and instruction fetch effects before attributing a speedup to computation.

| Study | Evidence / commands |
|---|---|
| Instruction cache | [Report](../cache-results/README.md); `make cache-study` |
| Matched RAM latency | [Report](../latency-results/README.md); `make latency-sweep` |
| Output scaling | [Report](../scaling-results/README.md); `make scaling-study` |
| Tiling | [Report](../tiling-results/README.md); `make tiling-study` |

Distinguish the uniform shared-memory policy from fixed-fetch sensitivity; do not mix timing windows. See [memory response policy](../memory-response-policy.md), [tiling contract](../tiling-contract.md), and [matched memory verification](../../verification/matched-memory-latency.md).

## Scaling-study figure guide

All plots use the 60 measured rows in [programs.csv](../scaling-results/programs.csv).
Markers are measured configurations; connecting lines guide the eye and do not
represent additional measurements. Ratio means CPU cycles divided by offload
cycles: values above one favor offload. No confidence intervals are shown because
these are deterministic cycle simulations.

- [Offload advantage](../scaling-results/graphs/offload-advantage.png): bypass and cached ratios at every latency and output count.
- [Cache benefit](../scaling-results/graphs/cache-benefit.png): percentage cycle reduction relative to each method's own bypass baseline. Negative values mean caching hurts.
- [Whole-program cycles](../scaling-results/graphs/whole-program-cycles.png): all 60 configurations on a common absolute cycle scale.
- [Output scaling](../scaling-results/graphs/output-scaling.png): total cycles and cycles per output at L=20 with caching.

Each figure also has a matching SVG (editable vector) export.
Regenerate from the repository root with:

```sh
python3 scripts/figures/plot_scaling.py
```

Requires Matplotlib. The script reads recorded counters and does not run simulations
or modify the measured source manifest. The graphs retain vector length 16, one
MAC lane, and fixed 1 MiB RAM; they do not measure larger vector working sets.

[Back to evaluation](../README.md)
