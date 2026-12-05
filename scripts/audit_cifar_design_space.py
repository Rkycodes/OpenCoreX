#!/usr/bin/env python3
"""Validate the matched full Conv2_1 tile sweep and archive its evidence."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "docs/evaluation/cifar-inference-results/full-conv2_1-sweep.csv"
POLICIES = ("activation-tile-cold", "activation-tile-warm")
PHASES = ("setup_cycles", "packing_cycles", "compute_cycles", "combine_cycles",
          "output_phase_cycles")
DELAYS = (1, 3, 5)
WIDTHS = (32, 64)
ORACLES = ("raw.hex", "patches.hex", "partials.hex")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def csv_rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def input_digests(path, regions):
    wanted = {int(regions[name]["base"], 16) // 4: (name, regions[name]["words"])
              for name in ("input", "weights")}
    result = {}
    with path.open() as stream:
        for line in stream:
            if line.startswith("@") and int(line[1:], 16) in wanted:
                name, words = wanted[int(line[1:], 16)]
                checksum = hashlib.sha256()
                for _ in range(words):
                    word = next(stream).strip()
                    require(len(word) == 8, f"Invalid {name} word at {path}")
                    checksum.update(int(word, 16).to_bytes(4, "little"))
                result[name] = checksum.hexdigest()
    require(len(result) == len(wanted), f"Missing input or weights at {path}")
    return result


def benchmark_manifest(directory, width):
    path = directory / "manifest.json"
    manifest = json.loads(path.read_text())
    config = manifest["configuration"]
    require(config["logical_output_hwc"] == [16, 16, 128]
            and config["measured_filters"] == list(range(128))
            and config["ram_words"] == 4194304
            and config["activation_filter_tile"] == width, f"Unexpected configuration at {path}")
    return path, manifest


def check_case(directory, manifest_path, row):
    name = f"{row['policy']}-L{row['ram_latency']}"
    receipt_path = directory / f"{name}.json"
    receipt = json.loads(receipt_path.read_text())
    require(list(receipt["manifest_sha256"].values()) == [digest(manifest_path)],
            f"Manifest hash differs at {receipt_path}")
    log = directory / f"{name}.log"
    require(list(receipt["log_sha256"].values()) == ([digest(log)] if log.is_file() else []),
            f"Log hash differs at {receipt_path}")
    require(all(str(receipt["result"].get(key, "")) == value for key, value in row.items()
                if key != "activation_filter_tile"), f"CSV disagrees with {receipt_path}")
    return receipt


def check_metrics(row, width):
    policy = row["policy"]
    commands = 1280 * (128 // width)
    cold = 1280 if policy == "activation-tile-warm" else commands
    expected = {"commands": commands, "cold_commands": cold, "warm_commands": commands - cold,
                "activation_reads": cold * 576 // 5, "weight_reads": 18_874_368,
                "pim_macs": 18_874_368, "outputs_checked": 32768, "psum_reads": 163840,
                "psum_writes": 163840, "gather_reads": 0, "gather_writes": 0,
                "applied_delay": int(row["ram_latency"])}
    # Each complete five-command sequence loads 576 words (128*4 + 64).
    for key, value in expected.items():
        require(int(row[key]) == value, f"{policy} width {width}: unexpected {key}")
    require(int(row["cycles"]) == sum(int(row[key]) for key in PHASES),
            f"{policy} width {width}: phase cycle mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-replay", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("runs", nargs="+", type=Path)
    args = parser.parse_args()

    reference = csv_rows(BASELINE)
    require(len({(r["ram_latency"], r["policy"]) for r in reference}) == len(reference) == 15
            and all(r["correctness"] == "PASS" for r in reference), "Invalid reference sweep")
    replay = csv_rows(args.reference_replay / "programs.csv")
    expected_replay = {row["policy"]: row for row in reference if row["ram_latency"] == "3"}
    require(len(replay) == 3 and {row["policy"]: row for row in replay} == expected_replay,
            "L=3 replay differs from the published reference")

    directory = args.reference_replay / "conv2_1_full"
    manifest_path, manifest = benchmark_manifest(directory, 128)
    oracles = {name: digest(directory / name) for name in ORACLES}
    inputs = input_digests(directory / "activation-retaining.hex", manifest["regions"])
    provenance = dict(reference_csv_sha256=digest(BASELINE), operand_sha256=inputs,
                      oracle_sha256=oracles, runs={args.reference_replay.name: {
                          "manifest": manifest,
                          "cases": [check_case(directory, manifest_path, row) for row in replay]}})
    measured = {}
    for run in args.runs:
        directory = run / "conv2_1_full"
        csv_path = run / "programs.csv"
        if not csv_path.is_file():
            csv_path = run / "programs.partial.csv"
        rows = csv_rows(csv_path)
        raw_manifest = json.loads((directory / "manifest.json").read_text())
        width = raw_manifest["configuration"]["activation_filter_tile"]
        require(width in WIDTHS, f"Unexpected activation tile in {run}")
        manifest_path, manifest = benchmark_manifest(directory, width)
        for detail in ("input_hwc", "terms", "chunk_lengths", "seed", "ram_ports",
                       "max_outstanding_reads", "buffer_words", "max_outputs", "mac_lanes",
                       "instruction_cache", "weight_position_tile", "precision"):
            require(manifest["configuration"][detail] == provenance["runs"][args.reference_replay.name]
                    ["manifest"]["configuration"][detail], f"{detail} changed in {run}")
        cases = []
        for row in rows:
            policy, delay = row["policy"], int(row["ram_latency"])
            case = (width, delay, policy)
            require(policy in POLICIES and delay in DELAYS and case not in measured
                    and int(row["activation_filter_tile"]) == width, f"Invalid or duplicate {case}")
            cases.append(check_case(directory, manifest_path, row))
            if row["correctness"] == "PASS":
                require(oracles == {name: digest(directory / name) for name in ORACLES},
                        f"Oracle differs in {run}")
                require(inputs == input_digests(directory / f"{policy}.hex", manifest["regions"]),
                        f"Input or weights differ in {run}")
                check_metrics(row, width)
            measured[case] = row
        provenance["runs"][run.name] = {"manifest": manifest, "cases": cases}

    pending = [{"activation_filter_tile": width, "ram_latency": delay, "policy": policy}
               for width in WIDTHS for delay in DELAYS for policy in POLICIES
               if (width, delay, policy) not in measured]
    provenance["pending"] = pending
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "programs.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[*reference[0], "activation_filter_tile"],
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows({**row, "activation_filter_tile": 128 if row["policy"] == "activation-retaining" else ""}
                         for row in reference)
        writer.writerows(measured[key] for key in sorted(measured))
    (args.output / "provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    passed = sum(row["correctness"] == "PASS" for row in measured.values())
    print(f"{passed}/12 tile cases passed; {len(replay)} references replayed; {len(pending)} cases pending")
    return int(passed != 12)


if __name__ == "__main__":
    raise SystemExit(main())
