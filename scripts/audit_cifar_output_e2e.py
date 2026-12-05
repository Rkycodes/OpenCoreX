"""Archive verified full-layer direct-placement runs and compare with archived controls."""
import argparse
import json
from pathlib import Path

from audit_cifar_design_space import (BASELINE, ORACLES, benchmark_manifest, check_case,
                                     csv_rows, digest, input_digests, require)
from analyze_cifar_output_energy import ACTIVATION, DIRECT, RESULTS, WEIGHT
from audit_cifar_ram_latency import write_csv


def commands(log):
    return [line for line in log.read_text().splitlines() if line.startswith("COMMAND,")]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--weight-reference-l1", type=Path, required=True)
    parser.add_argument("--weight-reference-l2", type=Path, required=True)
    args = parser.parse_args()
    directory = args.run / "conv2_1_full"
    manifest_path, manifest = benchmark_manifest(directory, 128)
    reference = {(int(row["ram_latency"]), row["policy"]): row for row in csv_rows(BASELINE)}
    projections = {int(row["delay"]): row for row in csv_rows(RESULTS / "comparisons.csv")}
    gold_path = RESULTS.parent / "cifar-design-space-results/provenance.json"
    gold = json.loads(gold_path.read_text())
    gold_manifest = gold["runs"]["dse-reference-l3"]["manifest"]
    require(manifest["configuration"] == gold_manifest["configuration"], "Benchmark configuration mismatch")
    require(manifest["regions"] == gold_manifest["regions"], "Benchmark memory map mismatch")
    require(all(manifest["source_sha256"][path] == expected
                for path, expected in gold_manifest["source_sha256"].items() if path.startswith("rtl/")),
            "RTL differs from the reference replay")
    oracles = {name: digest(directory / name) for name in ORACLES}
    operands = input_digests(directory / f"{DIRECT}.hex", manifest["regions"])
    require(oracles == gold["oracle_sha256"] and operands == gold["operand_sha256"],
            "Inputs, weights or expected tensors differ from the reference")

    rows = csv_rows(args.run / "programs.csv")
    require(len(rows) == 2 and {int(row["ram_latency"]) for row in rows} == {1, 2},
            "Expected exactly two end-to-end checks at L=1 and L=2")
    comparisons, receipts = [], []
    weight_logs = {1: args.weight_reference_l1, 2: args.weight_reference_l2}
    for row in rows:
        delay = int(row["ram_latency"])
        require(row["policy"] == DIRECT and row["correctness"] == "PASS" and not row["failure"]
                and int(row["applied_delay"]) == delay, f"Unverified direct case at L={delay}")
        receipts.append(check_case(directory, manifest_path, row))
        activation = reference[delay, ACTIVATION]
        weight = reference[delay, WEIGHT]
        require(all(r["correctness"] == "PASS" for r in (activation, weight)),
                f"Unverified control at L={delay}")
        require(all(row[key] == weight[key] == activation[key] for key in
                    ("workload", "precision", "pim_macs", "outputs_checked", "commands",
                     "psum_reads", "psum_writes", "final_output_writes")),
                f"Work differs between schedules at L={delay}")
        require(all(row[key] == weight[key] for key in
                    ("setup_cycles", "packing_cycles", "compute_cycles", "pim_cycles",
                     "activation_reads", "weight_reads", "buffer_loads", "buffer_reuses",
                     "cold_commands", "warm_commands")),
                f"Direct placement changed the weight schedule prefix at L={delay}")
        log = directory / f"{DIRECT}-L{delay}.log"
        weight_log = weight_logs[delay]
        intervals = commands(log)
        require(len(intervals) == int(row["commands"]) and intervals == commands(weight_log)
                and "PASS: opencorex_chunked_conv_tb" in weight_log.read_text().splitlines(),
                f"Weight command intervals differ at L={delay}")
        require(int(row["gather_reads"]) == int(row["gather_writes"]) == 0,
                f"Unexpected gather traffic at L={delay}")

        total, act_total, weight_total = (int(r["cycles"]) for r in (row, activation, weight))
        predicted = int(projections[delay]["estimated_full_direct_cycles"])
        comparisons.append(dict(
            delay=delay, direct_cycles=total, activation_cycles=act_total, separate_gather_cycles=weight_total,
            direct_minus_activation_cycles=total - act_total, cycles_saved_vs_separate_gather=weight_total - total,
            projected_direct_cycles=predicted, measured_minus_projected_cycles=total - predicted,
            direct_minus_activation_ram_reads=int(row["ram_reads"]) - int(activation["ram_reads"]),
            direct_minus_activation_ram_writes=int(row["ram_writes"]) - int(activation["ram_writes"]),
            outputs_checked=int(row["outputs_checked"]), matching_weight_intervals=len(intervals),
            weight_reference_log_sha256=digest(weight_log),
        ))
    write_csv(RESULTS / "end-to-end-programs.csv", rows)
    write_csv(RESULTS / "end-to-end-comparisons.csv", comparisons)
    provenance = dict(manifest=manifest, cases=receipts, operands_sha256=operands, oracles_sha256=oracles,
                      baseline_csv_sha256=digest(BASELINE), projection_csv_sha256=digest(RESULTS / "comparisons.csv"))
    (RESULTS / "end-to-end-provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    for row in comparisons:
        print(f"L={row['delay']}: {row['direct_cycles']:,} cycles, "
              f"{row['direct_minus_activation_cycles']:+,} versus activation retention")


if __name__ == "__main__":
    main()
