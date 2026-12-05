# Full Conv2_1 activation-tile study

The [measured counters](programs.csv) contain 15 published full-width controls and 12 new activation-tile runs. The new runs compare cold and warm vector-buffer commands at filter tile widths 32 and 64, each at backing-read delays 1, 3 and 5. All 12 cases passed; three full-width controls were replayed at delay 3. The [receipts](provenance.json) record the input and oracle hashes, source identities, commands and log hashes, with no pending cases.

Each full-layer run checks 32,768 canonical output words and performs 18,874,368 INT32 MACs. Warm commands retain the same activation vector across filter tiles. Relative to cold commands, they save 442,368 backing reads at width 32 and 147,456 at width 64 at each measured delay. These are RTL simulation counters; the [energy sensitivity](../cifar-output-results/energy-model.md) uses assumed event costs.

Run from a fresh checkout with the research runner and template changes. Use fresh run IDs to preserve existing receipts. The commands below regenerate the 12-case study and a delay-3 reference replay; the archive also includes the published [15-case baseline](../cifar-inference-results/full-conv2_1-sweep.csv).

```sh
base=obj_dir/verification/cifar_chunked/runs
python3 scripts/run_cifar_chunked.py conv2_1_full --ram-mib 16 --delay 3 --timeout 1800 --run-id tile-reference-l3
python3 scripts/run_cifar_chunked.py conv2_1_full --ram-mib 16 --activation-tile 32 --delay 1 3 5 --timeout 1800 --run-id tile32-audit
python3 scripts/run_cifar_chunked.py conv2_1_full --ram-mib 16 --activation-tile 64 --delay 1 3 5 --timeout 1800 --run-id tile64-audit
python3 scripts/audit_cifar_design_space.py --reference-replay "$base/tile-reference-l3" \
  --output docs/evaluation/cifar-design-space-results "$base/tile32-audit" "$base/tile64-audit"
```

The audit checks hashed receipts and raw logs, matched input/weight tensors and oracles, phase totals, command counts, cold/warm counts and traffic. Keep historical receipts unchanged when adding new replays. The separate [output-placement study](../cifar-output-results/README.md) evaluates writing reduced results directly to their canonical addresses.
