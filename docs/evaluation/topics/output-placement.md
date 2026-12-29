# Output placement and inference

Evaluate the complete output path, not only accelerator command cycles.

| Study | Evidence / commands |
|---|---|
| Full Conv2_1 separate-gather sweep | [Full-layer counters](../cifar-inference-results/full-conv2_1-sweep.csv) |
| Direct output placement | [Integrated measurements, replay and reproduction commands](../cifar-output-results/README.md) |
| Forward-pass validation | [Inference report](../cifar-inference-results/inference.json); `python3 scripts/run_cifar_inference.py --run-id v1-replay` |
| Modeled energy | [Energy assumptions](../cifar-output-results/energy-model.md) |

At L=2 direct placement reduces the weight-retaining whole-job count by 1,280,709 cycles (0.65%) and changes the ordering relative to activation retention by 46,237 cycles (0.024%). Completed integrated measurements exist only at L=1 and L=2. The L=3–5 estimates combine original full-layer runs with output-only RTL replay savings.

The [provenance](../cifar-output-results/end-to-end-provenance.json) records the completed measured comparisons. The [replay receipt](../cifar-output-results/output-replay-provenance.json) records the separate output-phase experiment.

[Back to evaluation](../README.md)
