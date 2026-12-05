"""Measure the original full Conv2_1 output kernels from identical cold CPU/cache state."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import subprocess

import audit_cifar_design_space as audit
import run_cifar_chunked as conv
from generate_conv1 import KERNEL, PHASE


def redirect_reset(source, target):
    lines = source.read_text().splitlines()
    start = lines.index(f"@{KERNEL // 4:08x}") + 1
    end = next(i for i in range(start, len(lines)) if lines[i].startswith("@"))
    marker = [f"{conv.rv.addi(1, 0, 3):08x}", f"{conv.rv.sw(1, 0, PHASE):08x}"]
    hits = [i for i in range(start, end) if lines[i:i+2] == marker]
    audit.require(len(hits) == 1 and lines[:2] == ["@00000000", f"{conv.rv.jal(0, KERNEL):08x}"],
                  f"Unexpected reset vector or phase-3 marker in {source}")
    entry = KERNEL + 4 * (hits[0] - start)
    lines[1] = f"{conv.rv.jal(0, entry):08x}"
    target.write_text("\n".join(lines) + "\n")
    return entry


def compare(rows, output):
    full = {(r["policy"], int(r["ram_latency"])): r for r in audit.csv_rows(audit.BASELINE)}
    replay = {(r["policy"], int(r["delay"])): r for r in rows}
    comparisons = []
    for delay in range(1, 6):
        weight = replay["weight-retaining", delay]
        direct = replay["weight-retaining-direct", delay]
        activation = replay["activation-retaining", delay]
        saved = int(weight["measured_tail_cycles"]) - int(direct["measured_tail_cycles"])
        estimate = int(full["weight-retaining", delay]["cycles"]) - saved
        delta = estimate - int(full["activation-retaining", delay]["cycles"])
        comparisons.append(dict(delay=delay, measured_tail_cycles_saved=saved,
                                replay_ram_reads_saved=int(weight["ram_reads"])-int(direct["ram_reads"]),
                                replay_ram_writes_saved=int(weight["ram_writes"])-int(direct["ram_writes"]),
                                activation_control_offset_cycles=activation["difference_vs_archived_tail"],
                                weight_control_offset_cycles=weight["difference_vs_archived_tail"],
                                estimated_full_direct_cycles=estimate,
                                estimated_full_direct_minus_activation_cycles=delta))
    with (output / "comparisons.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=comparisons[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(comparisons)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference", required=True, type=Path, help="reference full-layer image directory")
    p.add_argument("--direct", required=True, type=Path, help="direct-output full-layer image directory")
    p.add_argument("--build", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args()
    build = args.build.resolve()
    build.mkdir(parents=True, exist_ok=False)
    work = conv.LAYERS["conv2_1_full"]
    gold = json.loads((conv.ROOT / "docs/evaluation/cifar-design-space-results/provenance.json").read_text())
    policies = ("activation-retaining", "weight-retaining", "weight-retaining-direct")
    manifest = {"entry_points": {}, "images": {}, "oracles": gold["oracle_sha256"],
                "operands": gold["operand_sha256"], "boundary": "cold reset to verified canonical output, seeded partials",
                "sources": conv.hashes([conv.TEMPLATE, Path(__file__).resolve(), *sorted((conv.ROOT/"rtl").glob("*/*.sv"))])}
    for policy in policies:
        source = args.direct if policy in conv.DIRECT_POLICIES else args.reference
        regions = json.loads((source / "manifest.json").read_text())["regions"]
        image = source / f"{policy}.hex"
        audit.require(audit.input_digests(image, regions) == gold["operand_sha256"], "operand mismatch")
        for name, digest in gold["oracle_sha256"].items():
            audit.require(audit.digest(source / name) == digest, f"oracle mismatch: {name}")
        target = build / image.name
        manifest["entry_points"][policy] = hex(redirect_reset(image, target))
        manifest["images"][policy] = {"original": audit.digest(image), "replay": audit.digest(target)}
    for name in gold["oracle_sha256"]:
        (build / name).symlink_to((args.reference / name).resolve())
    template = conv.TEMPLATE.read_text()
    for key, value in work.constants(4194304).items():
        template = template.replace(f"@{key}@", str(value))
    tb = build / f"{conv.TOP}.sv"
    tb.write_text(template)
    conv.scaling.BUILD = build
    manifest["build_commands"] = []
    conv.scaling.compile_tb(conv.TOP, tb, 1, "rtl", manifest["build_commands"])
    whole = {(r["policy"], int(r["ram_latency"])): r for r in audit.csv_rows(audit.BASELINE)}

    def measure(case):
        policy, delay = case
        cmd = [*conv.simulator_command(build, policy, delay), "+REDUCE_ONLY"]
        log = build / f"{policy}-L{delay}.log"
        with log.open("w") as stream:
            subprocess.run(cmd, stdout=stream, stderr=subprocess.STDOUT, check=True, timeout=120)
        output = log.read_text().splitlines()
        audit.require(output.count(f"PASS: {conv.TOP}") == 1, f"Incomplete replay: {log}")
        counts = {key: int(value) for line in output if line.startswith("METRIC,")
                  for _, key, value in [line.split(",")]}
        gather = work.outputs if policy == "weight-retaining" else 0
        expected = dict(psum_reads=work.outputs * len(work.lengths), final_output_writes=work.outputs,
                        outputs_checked=work.outputs, gather_reads=gather, gather_writes=gather,
                        pim_macs=0, commands=0, psum_writes=0, applied_delay=delay)
        audit.require(all(counts[k] == v for k, v in expected.items()), f"Replay count mismatch: {log}")
        tail = counts["combine_cycles"] + counts["output_phase_cycles"]
        ref = whole[policy.removesuffix("-direct"), delay]
        archived_tail = int(ref["combine_cycles"]) + int(ref["output_phase_cycles"])
        return dict(policy=policy, delay=delay, measured_tail_cycles=tail,
                    archived_separate_tail_cycles=archived_tail, difference_vs_archived_tail=tail-archived_tail,
                    **counts, log_sha256=audit.digest(log))

    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(measure, [(p, d) for d in (1, 3, 5, 2, 4) for p in policies]))
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "output-replay.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    conv.write_json(args.output / "output-replay-provenance.json", manifest)
    compare(rows, args.output)
    for row in rows:
        print(row["policy"], row["delay"], row["measured_tail_cycles"], row["difference_vs_archived_tail"])


if __name__ == "__main__":
    main()
