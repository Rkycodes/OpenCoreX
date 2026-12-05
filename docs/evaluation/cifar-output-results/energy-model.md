# First-order energy model for the OpenCoreX schedule study

Use one verified full Conv2_1 invocation as the unit of work. The benchmark includes patch packing, 18,874,368 digital INT32 MACs, CPU reduction and delivery of 32,768 position-major raw outputs. Bias, ReLU and pooling belong to a different measurement boundary.

Section VII and Table I of ISAAC characterize each physical block separately. The authors use CACTI 6.5 at 32 nm for buffers and interconnect, a crossbar model for the array, and published ADC data for the converters. This provides a precedent for including support circuitry. ISAAC's converter power and 16-bit throughput apply to its analog architecture. OpenCoreX uses a digital multiplier and adder. [ISAAC, corrected author copy](https://svivek.com/research/publications/shafiee2016isaac.pdf)

Apply the Accelergy method by multiplying measured actions by component-specific costs. Add leakage over simulated time. Record the process, voltage, clock, memory organization and coefficient source with each scenario. [Wu et al., ICCAD 2019](https://accelergy.mit.edu/)

| Component | Measured activity | Coefficient basis |
|---|---|---|
| Backing RAM | `ram_reads`, `ram_writes` | For an on-chip SRAM scenario, configure CACTI with capacity, banks, access width, port count, node and temperature. Map each RTL word request to physical accesses. An off-chip scenario also needs burst, row and I/O assumptions. |
| 128 × 32-bit vector buffer | `buffer_loads` for writes, `buffer_reuses` for reads | Characterize the implemented data array. Account for metadata and control separately. |
| Digital MAC | `pim_macs` | At 45 nm and 0.9 V, Horowitz gives 3.1 pJ per 32-bit integer multiply and 0.1 pJ per add. Their sum gives an illustrative arithmetic-only coefficient. A mapped netlist with activity can characterize the actual datapath and registers. |
| CPU, instruction cache and control | CPU non-wait and wait cycles are available as proxies. Instruction fetches in RAM counters cover refills. | Characterize incremental active and stalled CPU costs, cache actions and controller activity, with one owner for every dynamic cost. |
| Leakage | Whole-job cycles divided by clock frequency | Multiply elapsed seconds by the included components' leakage power at the same operating point. |

CACTI reports memory dynamic energy and leakage. The Horowitz memory examples use different sizes and access widths from this benchmark. [HPE CACTI](https://github.com/HewlettPackard/cacti) · [Horowitz, ISSCC 2014, Fig. 1.1.9](https://pages.cs.wisc.edu/~markhill/restricted/isscc2014_horowitz_power_scaling.pdf)

```text
E_layer = RAM_reads × e_ram_read + RAM_writes × e_ram_write
        + buffer_reads × e_buffer_read + buffer_writes × e_buffer_write
        + MACs × e_mac + E_cpu_cache_control_dynamic
        + P_leak × cycles / frequency
P_average = E_layer / (cycles / frequency)
```

Gather, partial-sum and instruction-refill RAM traffic already contributes to the backing-memory totals. Count a separate local access when the data also enters or leaves the vector buffer. Simulated RAM delay controls response timing. The existing nine normalized scenarios use illustrative coefficients.

## Full-layer check

At L=5, weight retention with a separate gather saves 40,912 RAM reads and adds 32,768 RAM writes against activation retention. Its backing-memory dynamic energy is lower when the write/read energy ratio is below 40,912 / 32,768, or 1.2485. It also trades 73,728 local writes for 73,728 local reads, adds 1,074,204 CPU non-wait cycles and takes 1,111,736 extra cycles. These terms can shift the whole-layer crossover. [Measured full-layer counters](../cifar-inference-results/full-conv2_1-sweep.csv)

Every matched schedule has 18,874,368 MAC starts. Applying the published 45 nm, 0.9 V arithmetic coefficients gives an illustrative subtotal of 60.4 µJ for each schedule. It cancels from pairwise differences. Absolute whole-layer joules and watts require characterized memory, CPU/cache/control, supply and clock.

## Normalized sensitivity

Run `python3 scripts/analyze_cifar_output_energy.py` from the repository root to regenerate the [energy comparisons](energy-comparisons.csv). One energy unit is the assumed cost of one 32-bit backing RAM read. Each table entry below gives the cost per event in that unit. CPU wait is a dynamic term and leakage is a separate per-cycle term.

| Event | Reference | Values swept |
|---|---:|---|
| Backing RAM read | 1 | 1 |
| Backing RAM write | 1.5 | 0.25, 1.5, 4 |
| Local vector buffer read | 0.02 | 0.005, 0.02, 0.2 |
| Local vector buffer write | 0.04 | 0.005, 0.04, 0.2 |
| Digital MAC | 0.25 | 0.25 |
| CPU non-wait cycle | 0.05 | 0, 0.05, 0.25, 1 |
| CPU wait cycle | 0 | 0, 0.01, 0.05 |
| Leakage per elapsed cycle | 0.002 | 0, 0.002, 0.1 |

The grid contains 972 illustrative combinations. The grid counts describe sensitivity to the stated ranges. For direct output at L=1 and L=2, the table uses [measured full-layer counts](end-to-end-programs.csv). For L=3–5, each projected count is the verified weight-retaining count plus the difference between the two measured weight-retaining output replays. This assumes the prefix is unchanged and that the measured tail differences carry over to the full run. The two end-to-end runs reproduced the corresponding replay-based cycle and traffic deltas.

Compared with separate gather, direct placement saves 32,653 backing reads, 32,768 backing writes and 1,050,915 CPU non-wait cycles in the output replay. It also saves wait cycles at every delay, with equal local-buffer and MAC counts. The energy sum therefore decreases for nonnegative coefficients whenever a saved event has a positive cost. The reference saving projected for the full layer is about 0.52%.

Against 128-filter activation retention, direct placement at L=1 and L=2 uses 73,565 fewer backing reads, equal backing writes, 73,728 more local reads, 73,728 fewer local writes and 23,289 more CPU non-wait cycles. The same event deltas are projected at L=3–5. The model gives lower energy in all 972 scenarios at each delay, with about 0.28% savings under the reference costs. This includes L=1, where direct placement took 27,328 more cycles. For narrower activation tiles, the measured cold-to-warm change saves 442,368 backing reads at width 32 and 147,456 at width 64. Their reference energy savings are about 1.68% and 0.57%, respectively.

## Physical scope

The benchmark implements one INT32 MAC lane, a 128 × 32-bit vector buffer (512 B plus metadata) and a direct-mapped instruction cache with 32 lines of four 32-bit words each (512 B plus tags and valid bits). Its single-port 16 MiB backing RAM is a behavioral testbench array with a programmable response delay. These are logical capacities. The experiments have no selected PDK, voltage, clock, die area, or placed-and-routed layout.

For a physical estimate, a research implementation could use OpenROAD with Nangate45/FreePDK45 for the CPU, accelerator, vector buffer, instruction cache and controller at the library's characterized corner. A matching backing-memory model would need its own banking, word-access granularity, physical access energy and leakage. The logic floorplan and its area would be results of that implementation. [OpenROAD platform and library documentation](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/master/flow/platforms/nangate45/README.md)

## Coefficient characterization before place and route

Aladdin §3.4 is the closest precedent for obtaining the coefficients. It synthesizes small functional-unit benchmarks with a standard-cell library to characterize switching, internal and leakage power. It characterizes SRAM and register-file memories with a memory compiler and compares their trends against CACTI. Accelergy provides the corresponding method for applying per-action coefficients to a workload trace. [Aladdin, ISCA 2014](https://vlsiarch.eecs.harvard.edu/sites/hwpi.harvard.edu/files/vlsiarch/files/aladdin_a_pre-rtl_power-performance_accelerator_simulator_enabling_large_design_space_exploration_of_customized_architectures.pdf?m=1650898295) · [Accelergy, ICCAD 2019](https://dspace.mit.edu/entities/publication/69ae8f1b-e637-4b71-90e5-c98e82d3f8b9)

1. **Backing RAM.** Choose a reference SRAM organization with declared capacity, banking, port count, access width, process assumptions and temperature. A memory compiler or CACTI provides modeled dynamic energy per read, dynamic energy per write and leakage power. Map each RTL request to the accesses that the chosen organization actually activates. The current 16 MiB simulation capacity alone specifies neither an SRAM organization nor a DRAM device. [CACTI 6.0 technical report](https://shiftleft.com/mirrors/www.hpl.hp.com/techreports/2009/HPL-2009-85.html) · [CACTI implementation](https://github.com/HewlettPackard/cacti)
2. **MAC and vector buffer.** Synthesize the actual registered INT32 lane and use representative operand transitions from the workload. Analyze gate-level switching for windows with known MAC counts. Characterize the vector buffer separately using read and write windows, or use the compiler model of a selected macro. If one modeled block includes the buffer and the lane, use its combined energy with the matching event boundary. [Aladdin, §3.4](https://people.eecs.berkeley.edu/~ysshao/assets/papers/shao2014-isca.pdf)
3. **CPU active and wait.** Run short windows of the existing packing and output code and a memory-stall window on the synthesized CPU and instruction cache. Obtain activity-annotated internal and switching power for each window. A uniform active-cycle coefficient is a coarse approximation. Check it against a held-out window and use phase-specific coefficients if packing and reduction differ materially. Hepola et al. use synthesized-netlist switching activity to estimate RISC-V core and instruction-cache power. Wattch supplies an architectural precedent for counting activity and treating residual dynamic power explicitly. [Hepola et al., IEEE Transactions on Computers 2024](https://doi.org/10.1109/TC.2023.3337313) · [Wattch, ISCA 2000](https://mrmgroup.cs.princeton.edu/papers/isca2000.pdf)
4. **Leakage.** Sum modeled leakage in watts for each included block at the declared operating point, then multiply by elapsed seconds. For dynamic energy use internal plus switching power from the gate-level model. Convert power to energy with the window duration, then divide by the counted events in that window. Subtract any dynamic baseline already charged elsewhere before deriving an incremental per-event coefficient. [Aladdin, §3.4](https://people.eecs.berkeley.edu/~ysshao/assets/papers/shao2014-isca.pdf) · [McPAT, MICRO 2009](https://storage.googleapis.com/google-code-archive-downloads/v2/code.google.com/mcpat/micro09.pdf)

This yields pre-layout estimates in joules at a declared technology and operating point. Record the library and corner, clock, memory assumptions, input activity and the blocks included in each coefficient. Use the modeled uncertainty to assess the schedule ranking. The current normalized result is sub-percent for direct placement versus full-width activation retention, so the measured traffic savings and the energy break-even remain central to the comparison.
