"""Compare first-order energy across the full Conv2_1 schedule study."""
from itertools import product
from audit_cifar_design_space import ROOT, csv_rows, require
from audit_cifar_ram_latency import write_csv

EVALUATION = ROOT / "docs/evaluation"
RESULTS = EVALUATION / "cifar-output-results"
ACTIVATION = "activation-retaining"
WEIGHT = "weight-retaining"
DIRECT = "weight-retaining-direct"
COUNTERS = ("ram_reads", "ram_writes", "buffer_reuses", "buffer_loads", "pim_macs",
            "cpu_non_wait_cycles", "cpu_wait_cycles", "cycles")
# Costs in units of one backing-memory word read. CPU active and wait costs
# exclude separately counted RAM, buffer and MAC activity.
COEFFICIENTS = ("ram_write", "buffer_read", "buffer_write", "mac", "cpu_active",
                "cpu_wait", "leakage_per_cycle")
REFERENCE = (1.5, .02, .04, .25, .05, 0, .002)
GRID = {
    "ram_write": (.25, 1.5, 4),
    "buffer_read": (.005, .02, .2),
    "buffer_write": (.005, .04, .2),
    "mac": (.25,),
    "cpu_active": (0, .05, .25, 1),
    "cpu_wait": (0, .01, .05),
    "leakage_per_cycle": (0, .002, .1),
}


def counts(row):
    require(int(row["outputs_checked"]) == 32768, f"Wrong output extent for {row['policy']}")
    values = {key: int(row[key]) for key in COUNTERS}
    require(values["cpu_wait_cycles"] + values["cpu_non_wait_cycles"] == values["cycles"],
            f"Invalid CPU-cycle accounting for {row['policy']}")
    require(values["buffer_loads"] + values["buffer_reuses"] == values["pim_macs"],
            f"Invalid vector-buffer accounting for {row['policy']}")
    return values


def read_cases():
    measured = {}
    source = EVALUATION / "cifar-design-space-results/programs.csv"
    for row in csv_rows(source):
        delay, policy = int(row["ram_latency"]), row["policy"]
        require(row["correctness"] == "PASS" and delay == int(row["applied_delay"]),
                f"Unverified input at {policy}, L={delay}")
        width = row["activation_filter_tile"]
        if policy.startswith("activation-tile"):
            policy = f"{policy}-{width}"
        require((delay, policy) not in measured, f"Duplicate case at {policy}, L={delay}")
        measured[delay, policy] = counts(row)
    require(len(measured) == 27, "Expected 15 full-width cases and 12 activation tile cases")

    replay = {}
    for row in csv_rows(RESULTS / "output-replay.csv"):
        delay, policy = int(row["delay"]), row["policy"]
        require((delay, policy) not in replay, f"Duplicate replay at {policy}, L={delay}")
        require(row["applied_delay"] == row["delay"] and int(row["commands"]) == 0
                and int(row["psum_reads"]) == 163840 and int(row["final_output_writes"]) == 32768,
                f"Unexpected replay activity at {policy}, L={delay}")
        replay[delay, policy] = counts(row)
        # The cold-reset prefix cancels pairwise for the two weight variants.
        if policy != DIRECT:
            require(int(row["difference_vs_archived_tail"]) == 0, "Replay failed to match archived phase timing")
    require(len(replay) == 15, "Expected 15 output replays")
    checks = {int(row["delay"]): row for row in csv_rows(RESULTS / "comparisons.csv")}
    direct_path = RESULTS / "end-to-end-programs.csv"
    direct = {}
    if direct_path.is_file():
        for row in csv_rows(direct_path):
            delay = int(row["ram_latency"])
            require(row["policy"] == DIRECT and row["correctness"] == "PASS"
                    and int(row["applied_delay"]) == delay and delay not in direct,
                    f"Unverified end-to-end input at L={delay}")
            direct[delay] = counts(row)
        require(set(direct) == {1, 2}, "Expected the L=1 and L=2 end-to-end checks")
    projected_cases = set()
    for delay in range(1, 6):
        full, old, new = measured[delay, WEIGHT], replay[delay, WEIGHT], replay[delay, DIRECT]
        projected = {key: full[key] + new[key] - old[key] for key in COUNTERS}
        check = checks[delay]
        require(projected["cycles"] == int(check["estimated_full_direct_cycles"])
                and full["ram_reads"] - projected["ram_reads"] == int(check["replay_ram_reads_saved"])
                and full["ram_writes"] - projected["ram_writes"] == int(check["replay_ram_writes_saved"]),
                f"Projection disagrees with replay comparison at L={delay}")
        measured[delay, DIRECT] = direct.get(delay, projected)
        if delay not in direct:
            projected_cases.add((delay, DIRECT))
    return measured, projected_cases


def energy(values, coefficients):
    return values["ram_reads"] + sum(values[key] * cost for key, cost in
                                    zip(COUNTERS[1:], coefficients, strict=True))


def main():
    cases, projected_cases = read_cases()
    grid = list(product(*(GRID[name] for name in COEFFICIENTS)))
    require(REFERENCE in grid, "Reference scenario is outside grid")
    rows = []
    pairs = [(delay, policy, ACTIVATION) for delay, policy in sorted(cases)]
    pairs += [(delay, DIRECT, WEIGHT) for delay in range(1, 6)]
    pairs += [(delay, f"activation-tile-warm-{width}", f"activation-tile-cold-{width}")
              for delay, width in product((1, 3, 5), (32, 64))]
    for delay, policy, baseline in pairs:
        values = cases[delay, policy]
        reference = cases[delay, baseline]
        delta = {key: values[key] - reference[key] for key in COUNTERS}
        require(delta["pim_macs"] == 0, "Expected equal useful MAC counts")
        differences = [energy(delta, costs) for costs in grid]
        change = energy(delta, REFERENCE)
        # Solve the pairwise inequality with all other coefficients fixed.
        no_cpu = (*REFERENCE[:4], 0, *REFERENCE[5:])
        cpu_delta = delta["cpu_non_wait_cycles"]
        threshold = -energy(delta, no_cpu) / cpu_delta if cpu_delta else None
        rows.append(dict(
            delay=delay, policy=policy, baseline=baseline,
            evidence=("projected_from_rtl_output_replay" if (delay, policy) in projected_cases
                      else "measured_full_rtl"),
            **{f"delta_{key}": value for key, value in delta.items()},
            reference_energy_delta=round(change, 6),
            reference_energy_change_percent=round(100 * change / energy(reference, REFERENCE), 6),
            cpu_active_break_even_at_reference=round(threshold, 9) if threshold is not None else "",
            grid_min_energy_delta=round(min(differences), 6),
            grid_max_energy_delta=round(max(differences), 6),
            grid_lower=sum(value < -1e-6 for value in differences),
            grid_equal=sum(abs(value) <= 1e-6 for value in differences),
            grid_higher=sum(value > 1e-6 for value in differences), grid_size=len(grid),
        ))
    write_csv(RESULTS / "energy-comparisons.csv", rows)


if __name__ == "__main__":
    main()
