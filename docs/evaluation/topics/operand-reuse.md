# Convolution and operand reuse

Compare activation retention, weight retention, and weight reload on the same accelerator with matched arithmetic and whole-job boundaries.

| Study | Evidence / commands |
|---|---|
| Small Conv1_1 | [Report](../conv1-results/README.md); `make conv1-study` |
| Conv1_1 weight reuse | [Report](../conv1-weight-reuse-results/README.md); `make conv1-weight-reuse-study` |
| Full CIFAR Conv1_1 | [Counters](../cifar-conv1-results/programs.csv); `make cifar-conv1-study` |
| Chunked CIFAR slices | [Report](../cifar-chunked-results/README.md) |
| Matched delay sweep and capacity | [Report and commands](../cifar-ram-latency-results/README.md) |
| Conv2_1 activation tiling | [Report and commands](../cifar-design-space-results/README.md) |

For the matched 1 MiB slice sweep, run `python3 scripts/run_cifar_chunked.py conv1_2 conv2_1 conv2_2 --delay 1 2 3 4 5 --run-id matched-1mib` from the repository root. Read the study's recorded provenance limitations before attempting exact reconstruction.

The [mapping](../vgg-conv1_1-mapping.md), [weight reuse](../vgg-conv1_1-weight-reuse.md) and [CIFAR latency contract](../cifar-ram-latency-contract.md) define consistent operand and output accounting.

[Back to evaluation](../README.md)
