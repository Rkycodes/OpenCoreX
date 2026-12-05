# Conv2_1 output placement

The weight-major schedule can store each reduced word at its final position-major address. This fuses layout conversion into the existing CPU partial-sum reduction. The 128-word accelerator buffer, INT32 arithmetic, workload and required output layout are the same for both schedules.

## End-to-end RTL at L=1 and L=2

Both full-layer checks passed all 32,768 output checks. They matched the earlier replay-based totals exactly. At each delay, all 1,280 accelerator command intervals matched the separate-gather weight control. Direct placement used 73,565 fewer backing reads and the same number of backing writes as activation retention.

| RAM delay (cycles) | Activation retention | Weight retention with separate gather | Weight retention with direct placement | Direct minus activation |
|---:|---:|---:|---:|---:|
| 1 | 176,613,908 | 177,889,292 | 176,641,236 | +27,328 |
| 2 | 195,935,188 | 197,169,660 | 195,888,951 | −46,237 |

The preferred schedule switches between the two tested delays. [End-to-end counters](end-to-end-programs.csv) · [Comparisons](end-to-end-comparisons.csv) · [Provenance](end-to-end-provenance.json)

The retained [batch status](whole-run-status.json) records an interrupted exploratory batch. It is partial-run history, not the status of the later completed L=1 and L=2 checks above. No completed full-layer direct-placement measurement is archived here for L=3–5; those totals are projections from the output-phase replays.

## Output-phase replays

[RTL output replays](output-replay.csv) cover three kernels at each of five RAM delays. Each replay runs the original executable from the phase-3 marker, with the reset jump redirected, a cold instruction cache and 163,840 oracle partials seeded in the producer's layout. The monitor checks each partial read, each reduced store address and value, any gather traffic and the complete final 32,768-word tensor. Replay setup cycles precede the reported output interval.

[Comparisons](comparisons.csv) give the measured difference between the two weight-retaining output kernels. The existing activation and weight controls each reproduce their archived reduction-plus-output cycles exactly at all five delays. The estimated full direct-placement total equals the archived full weight-retaining cycles minus the measured output-phase saving. The separate full-run boundary includes the common packing and accelerator work; the replay itself executes zero accelerator commands. [Original full-layer runs](../cifar-inference-results/full-conv2_1-sweep.csv) · [Replay provenance](output-replay-provenance.json)

Direct placement eliminates 32,768 gather-source reads and 32,768 intermediate writes. Extra address/control activity brings the net RAM read saving to 32,653. At L=3–5, the replay-based full-layer comparison projects 73,565 fewer full-job RAM reads and equal writes versus activation retention. Average energy and power still depend on the physical implementation. [Energy model](energy-model.md)

To reproduce, run the original schedules at L=1 and L=2 and the direct-placement weight-retaining schedule at the same delays. Each build uses a fresh run directory. The audit compares all accelerator command intervals to the original weight-retaining runs and checks the new results against the archived full-layer controls and replay projections.

```sh
base=obj_dir/verification/cifar_chunked/runs
python3 scripts/run_cifar_chunked.py conv2_1_full --ram-mib 16 --delay 1 2 --timeout 1800 --run-id output-reference
python3 scripts/run_cifar_chunked.py conv2_1_full --ram-mib 16 --delay 1 2 \
  --direct-output --policy weight-retaining-direct --workers 2 --timeout 1800 --run-id output-direct
python3 scripts/audit_cifar_output_e2e.py "$base/output-direct" \
  --weight-reference-l1 "$base/output-reference/conv2_1_full/weight-retaining-L1.log" \
  --weight-reference-l2 "$base/output-reference/conv2_1_full/weight-retaining-L2.log"
python3 scripts/replay_cifar_output.py \
  --reference "$base/output-reference/conv2_1_full" --direct "$base/output-direct/conv2_1_full" \
  --build "$base/output-replay" --output docs/evaluation/cifar-output-results
```
