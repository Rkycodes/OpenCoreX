"""Run checked, matched chunked convolution schedules across backing-memory delays."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
import random
import re
import resource
import subprocess
import sys
import tempfile

import generate_cifar_conv1 as friday
import generate_matvec_1x16_16x32 as rv
import run_cifar_conv1 as baseline
import run_scaling_study as scaling
from conv1_reference import convolve
from generate_conv1 import Assembler, CONSTANTS, DONE, KERNEL, MASK, SIGNATURE, hex_text

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "obj_dir/verification/cifar_chunked"
HISTORY = ROOT / "docs/evaluation/cifar-chunked-results"
TOP = "opencorex_chunked_conv_tb"
EXTRA_FIELDS = ("applied_delay", "warm_commands", "mac_starts_per_pim_busy_cycle",
                "historical_match", "failure")
TEMPLATE = ROOT / f"tb/benchmarks/{TOP}.sv.in"
POLICIES = friday.POLICIES[2:]
TILED_POLICIES = ("activation-tile-cold", "activation-tile-warm")
DIRECT_POLICIES = ("weight-retaining-direct", "weight-reload-direct")
MODES = {policy: mode for mode, policy in enumerate(POLICIES + TILED_POLICIES + DIRECT_POLICIES, start=2)}
SEED = 0xc1fa
RAM_MIB = (1, 16)
VECTOR_WORDS = 128


@dataclass(frozen=True)
class Workload:
    name: str
    side: int
    channels: int
    logical_filters: int
    rows: int
    tile: int
    filters: int = 32
    max_cycles: int = 200_000_000
    activation_tile_override: int | None = None

    @property
    def activation_tile(self):
        return self.activation_tile_override or self.filters

    @property
    def positions(self):
        return self.rows * self.side

    @property
    def terms(self):
        return 9 * self.channels

    @property
    def outputs(self):
        return self.positions * self.filters

    @property
    def lengths(self):
        return [min(VECTOR_WORDS, self.terms - k)
                for k in range(0, self.terms, VECTOR_WORDS)]

    def constants(self, ram_words):
        return dict(SIDE=self.side, CHANNELS=self.channels, FILTERS=self.filters,
                    RAM_WORDS=ram_words, MAX_CYCLES=self.max_cycles,
                    CONST_WORDS=64, BIAS=0, POST=0, POOL=0, POST_WORDS=0, POOL_WORDS=0,
                    TERMS=self.terms, POSITIONS=self.positions, TILE=self.tile,
                    ACTIVATION_TILE=self.activation_tile,
                    CHUNKS=len(self.lengths), **{k.upper(): v[0] for k, v in self.regions().items()})

    def regions(self):
        cursor = 0x6000
        regions = {}
        for name, words in [
            ("input", self.side**2 * self.channels),
            ("patch", self.positions * self.terms),
            ("weights", self.filters * self.terms),
            ("partial", self.outputs * len(self.lengths)),
            ("filter_output", self.outputs),
            ("output", self.outputs),
        ]:
            regions[name] = (cursor, words)
            cursor += words * 4
        assert self.positions % self.tile == 0
        assert 0 < self.tile <= VECTOR_WORDS and 0 < self.filters <= self.logical_filters
        return regions


LAYERS = {
    "conv2_1": Workload("Conv2_1", 16, 64, 128, 16, 128),
    "conv1_2": Workload("Conv1_2", 32, 64, 64, 4, 64),
    "conv2_2": Workload("Conv2_2", 16, 128, 128, 7, 56),
    "conv2_1_full": Workload("Conv2_1-full", 16, 64, 128, 16, 128,
                             filters=128, max_cycles=400_000_000),
}


def make_data(work):
    rng = random.Random(SEED)
    image = [[[rv.to_s32(rng.getrandbits(32)) for _ in range(work.side)]
              for _ in range(work.side)] for _ in range(work.channels)]
    weights = [[[[rv.to_s32(rng.getrandbits(32)) for _ in range(3)]
                 for _ in range(3)] for _ in range(work.channels)] for _ in range(work.filters)]
    # At the top-left position these products wrap twice across different chunks.
    image[0][0][0] = image[-1][0][0] = -2**31
    weights[0] = [[[0] * 3 for _ in range(3)] for _ in range(work.channels)]
    weights[0][0][1][1] = weights[0][-1][1][1] = -1
    raw, _, _ = convolve(image, weights, [0] * work.filters)
    raw = raw[:work.outputs]
    raw_words = [word for channel in image for row in channel for word in row]
    weight_words = [word for f in weights for channel in f for row in channel for word in row]
    patches = [
        image[c][y + dy][x + dx] & MASK
        if 0 <= y + dy < work.side and 0 <= x + dx < work.side else 0
        for y in range(work.rows) for x in range(work.side) for c in range(work.channels)
        for dy in (-1, 0, 1) for dx in (-1, 0, 1)
    ]
    partial = []
    for chunk, length in enumerate(work.lengths):
        start = chunk * VECTOR_WORDS
        plane = []
        for p in range(work.positions):
            activations = patches[p * work.terms + start:p * work.terms + start + length]
            for f in range(work.filters):
                base = f * work.terms + start
                plane.append(sum(a * w for a, w in zip(
                    activations, weight_words[base:base + length])) & MASK)
        partial.append(plane)
    assert raw[0] == 0 and partial[0][0] == partial[-1][0] == 0x80000000
    assert [sum(words) & MASK for words in zip(*partial)] == raw
    input_reads = sum(
        0 <= y + dy < work.side and 0 <= x + dx < work.side
        for y in range(work.rows) for x in range(work.side)
        for dy in (-1, 0, 1) for dx in (-1, 0, 1)
    ) * work.channels
    return raw_words, weight_words, patches, raw, friday.flatten(partial), input_reads


def pack(a, work, memory):
    a.load(1, memory["input"][0])
    a.load(2, memory["patch"][0])
    a.emit(rv.addi(13, 0, -1), rv.addi(14, 0, work.side), rv.addi(16, 0, 3),
           rv.addi(17, 0, work.channels), rv.addi(18, 0, work.side**2),
           rv.addi(19, 0, 4), rv.addi(20, 0, work.rows), rv.addi(3, 0, 0))
    loops = ((3, 20, "y"), (4, 14, "x"), (5, 17, "channel"),
             (6, 16, "row"), (7, 16, "col"))
    for (_, _, label), (next_register, _, _) in zip(loops, loops[1:]):
        a.label(f"pack_{label}")
        a.emit(rv.addi(next_register, 0, 0))
    a.label("pack_col")
    a.emit(rv.add(8, 3, 6), rv.addi(8, 8, -1), rv.add(9, 4, 7), rv.addi(9, 9, -1))
    for coordinate in (8, 9):
        for bound in (13, 14):
            a.branch(coordinate, bound, "pad", equal=True)
    a.emit(rv.mul(10, 5, 18), rv.mul(11, 8, 14), rv.add(10, 10, 11),
           rv.add(10, 10, 9), rv.mul(10, 10, 19), rv.add(10, 10, 1), rv.lw(12, 10))
    a.jump("store_patch")
    a.label("pad")
    a.emit(rv.addi(12, 0, 0))
    a.label("store_patch")
    a.emit(rv.sw(12, 2), rv.addi(2, 2, 4))
    for register, bound, label in reversed(loops):
        a.emit(rv.addi(register, register, 1))
        a.branch(register, bound, f"pack_{label}")


def compute(a, work, memory, weights_first, retain):
    stride = 4 * work.terms
    width = work.tile if weights_first else work.activation_tile
    tiles = work.positions // width if weights_first else work.filters // width
    tiled_activation = not weights_first and tiles > 1
    a.load(1, 0x40000000)
    a.load(23, stride)
    a.emit(rv.sw(23, 1, 12), rv.addi(24, 0, 10),
           rv.addi(2, 0, width), rv.sw(2, 1, 20))
    if weights_first or tiled_activation:
        a.load(22, stride * width)
    else:
        a.emit(rv.addi(25, 0, 1))
    for c, length in enumerate(work.lengths):
        start = 4 * c * VECTOR_WORDS
        a.emit(rv.addi(2, 0, length), rv.sw(2, 1, 4))
        a.load(7, memory["partial"][0] + 4 * c * work.outputs)
        vector, matrix = ("weights", "patch") if weights_first else ("patch", "weights")
        a.load(5, memory[vector][0] + start)
        a.load(19, memory[matrix][0] + start)
        a.emit(rv.addi(20, 0, work.filters if weights_first else work.positions))
        a.label(f"outer_{c}")
        a.emit(rv.addi(6, 19, 0))
        if weights_first or tiled_activation:
            a.emit(rv.addi(21, 0, tiles), rv.addi(25, 0, 1))
            a.label(f"tile_{c}")
        friday.launch(a)
        if weights_first or tiled_activation:
            a.emit(rv.addi(25, 0, 3 if retain else 1), rv.add(6, 6, 22),
                   rv.addi(7, 7, 4 * width), rv.addi(21, 21, -1))
            a.branch(21, 0, f"tile_{c}")
        else:
            a.emit(rv.addi(7, 7, 4 * work.filters))
        a.emit(rv.add(5, 5, 23), rv.addi(20, 20, -1))
        a.branch(20, 0, f"outer_{c}")


def combine(a, work, memory, weights_first, direct=False):
    a.load(5, memory["partial"][0])
    if direct:
        # Read partials in producer order (filter, position). Step the destination
        # by one HWC pixel, then restart at the next channel of the first pixel.
        a.load(19, memory["output"][0])
        a.emit(rv.addi(18, 0, work.filters))
        a.label("combine_filter")
        a.emit(rv.addi(7, 19, 0), rv.addi(20, 0, work.positions))
    else:
        a.load(7, memory["filter_output" if weights_first else "output"][0])
        a.load(20, work.outputs)
    a.load(22, 4 * work.outputs)
    a.label("combine_output")
    a.emit(rv.addi(6, 5, 0), rv.addi(21, 0, len(work.lengths)), rv.addi(11, 0, 0))
    a.label("combine_chunk")
    a.emit(rv.lw(12, 6), rv.add(11, 11, 12), rv.add(6, 6, 22), rv.addi(21, 21, -1))
    a.branch(21, 0, "combine_chunk")
    a.emit(rv.sw(11, 7), rv.addi(5, 5, 4), rv.addi(7, 7, 4 * work.filters if direct else 4),
           rv.addi(20, 20, -1))
    a.branch(20, 0, "combine_output")
    if direct:
        a.emit(rv.addi(19, 19, 4), rv.addi(18, 18, -1))
        a.branch(18, 0, "combine_filter")


def generate_images(directory, work, ram_words, policies=POLICIES):
    memory = work.regions()
    image, weights, patches, raw, partial, input_reads = make_data(work)
    for name, words in (("patches", patches), ("raw", raw), ("partials", partial)):
        (directory / f"{name}.hex").write_text("".join(f"{word:08x}\n" for word in words))
    friday.POSITIONS, friday.FILTERS = work.positions, work.filters
    friday.FILTER_OUTPUT, friday.OUTPUT = memory["filter_output"][0], memory["output"][0]
    for policy in policies:
        weights_first = policy.startswith("weight-")
        a = Assembler()
        a.phase(1)
        pack(a, work, memory)
        a.phase(2)
        direct = policy in DIRECT_POLICIES
        compute(a, work, memory, weights_first, policy.startswith("weight-retaining") or policy == "activation-tile-warm")
        a.phase(3)
        combine(a, work, memory, weights_first, direct)
        a.phase(4)
        if weights_first and not direct:
            friday.gather(a)
        a.emit(rv.lw(31, 0, SIGNATURE), rv.sw(31, 0, DONE))
        a.label("failure")
        a.jump("failure")
        code = a.finish()
        regions = [(0, [rv.jal(0, KERNEL), 0, 0, 0]),
                   (SIGNATURE, [rv.COMPLETION_SIGNATURE, 0, 0]),
                   (CONSTANTS, a.constants), (KERNEL, code + [0] * (-len(code) % 4))]
        for name, (base, words) in memory.items():
            data = {"input": image, "weights": weights}.get(name)
            if data is None:
                data = [0xa5a5a5a5 if name == "patch" else 0xdeadbeef] * words
            assert len(data) == words
            regions.append((base, data))
        (directory / f"{policy}.hex").write_text(hex_text(regions, ram_bytes=4 * ram_words))
    return input_reads


def summarize(output, work, policy, latency, input_reads):
    metrics = {}
    last_end = -1
    intervals = 0
    command_cycles = 0
    for line in output.splitlines():
        kind, *fields = line.split(",")
        if kind == "METRIC":
            key, value = fields
            assert key not in metrics
            metrics[key] = int(value)
        elif kind == "COMMAND":
            index, start, end, duration = map(int, fields)
            assert index == intervals and last_end < start < end and end - start == duration
            last_end = end
            intervals += 1
            command_cycles += duration
    assert output.splitlines().count(f"PASS: {TOP}") == 1, "missing or duplicate RTL PASS"
    assert metrics["applied_delay"] == latency, "RTL delay differs from requested delay"
    weight_first = policy.startswith("weight-")
    cmds_per_chunk = work.outputs // (work.tile if weight_first else work.activation_tile)
    cold_per_chunk = {"weight-retaining": work.filters, "activation-tile-warm": work.positions}.get(
        policy.removesuffix("-direct"), cmds_per_chunk)
    loads = cold_per_chunk * work.terms
    commands = cmds_per_chunk * len(work.lengths)
    macs = work.outputs * work.terms
    psums = work.outputs * len(work.lengths)
    gather = work.outputs if weight_first and policy not in DIRECT_POLICIES else 0
    expected = dict(commands=commands, cold_commands=loads * len(work.lengths) // work.terms,
                    mmio_reads=commands, mmio_writes=2 + len(work.lengths) + 4 * commands,
                    input_reads=input_reads, patch_writes=work.positions * work.terms,
                    activation_reads=macs if weight_first else loads,
                    weight_reads=loads if weight_first else macs,
                    buffer_loads=loads, buffer_reuses=macs - loads, pim_macs=macs,
                    psum_reads=psums, psum_writes=psums,
                    gather_reads=gather, gather_writes=gather,
                    output_writes=work.outputs, final_output_writes=work.outputs, outputs_checked=work.outputs)
    for key, value in expected.items():
        assert metrics[key] == value, (work.name, policy, latency, key, metrics[key], value)
    assert metrics["cycles"] == sum(metrics[key] for key in
        ("setup_cycles", "packing_cycles", "compute_cycles", "combine_cycles", "output_phase_cycles")
    ) + metrics.get("bias_relu_cycles", 0) + metrics.get("pool_cycles", 0)
    assert metrics["cycles"] == metrics["cpu_wait_cycles"] + metrics["cpu_non_wait_cycles"]
    assert metrics["cpu_blocked_cycles"] <= min(metrics["cpu_wait_cycles"], metrics["pim_cycles"])
    assert 0 < macs <= metrics["pim_cycles"] <= metrics["compute_cycles"]
    assert last_end < metrics["cycles"]
    assert metrics["ram_reads"] == sum(metrics[key] for key in
        ("input_reads", "activation_reads", "weight_reads", "fetch_reads", "control_reads",
         "gather_reads", "psum_reads")) + metrics.get("post_reads", 0)
    assert metrics["ram_writes"] == (5 + psums + work.outputs + gather + metrics["patch_writes"]
                                    + metrics.get("post_writes", 0)
                                    + (2 if "post_writes" in metrics else 0))
    assert intervals == commands and command_cycles == metrics["pim_cycles"]
    return dict(workload=work.name, policy=policy, precision="INT32", ram_latency=latency,
                **metrics, ram_bytes=4 * (metrics["ram_reads"] + metrics["ram_writes"]),
                warm_commands=commands - metrics["cold_commands"],
                mac_starts_per_pim_busy_cycle=f"{macs / metrics['pim_cycles']:.9f}",
                correctness="PASS")


def configuration(work, ram_words):
    return dict(input_hwc=[work.side, work.side, work.channels],
                logical_output_hwc=[work.side, work.side, work.logical_filters],
                measured_rows=list(range(work.rows)), measured_columns=list(range(work.side)),
                measured_filters=list(range(work.filters)), terms=work.terms, chunk_lengths=work.lengths,
                weight_position_tile=work.tile, activation_filter_tile=work.activation_tile,
                seed=hex(SEED), kernel=[3, 3], stride=1, zero_padding=1, bias=0, relu=False,
                precision="INT32 modulo 2^32", ram_words=ram_words, ram_ports=1,
                max_cycles=work.max_cycles,
                max_outstanding_reads=1, buffer_words=VECTOR_WORDS, max_outputs=128,
                mac_lanes=1, instruction_cache=True)


def simulator_command(directory, policy, delay):
    return [str(directory / "rtl_1" / f"V{TOP}"), f"+MODE={MODES[policy]}",
            f"+DELAY={delay}", f"+IMAGE={directory / (policy + '.hex')}",
            f"+RAW={directory / 'raw.hex'}", f"+PATCHES={directory / 'patches.hex'}",
            f"+PARTIALS={directory / 'partials.hex'}"]


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def hashes(paths):
    return {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in paths}


def check_images(layer, images):
    receipt = json.loads((HISTORY / layer / "manifest-L1.json").read_text())
    expected = {Path(path).name: digest for path, digest in receipt["sha256"].items()
                if Path(path).suffix == ".hex"}
    actual = {Path(path).name: digest for path, digest in images.items()}
    differences = sorted(name for name in expected.keys() | actual.keys()
                         if expected.get(name) != actual.get(name))
    if differences:
        raise ValueError(f"historical program/oracle hash mismatch: {differences}")


def measure(work, job, directory, timeout, input_reads, reference, manifest, setup_error):
    policy, delay = job
    command = simulator_command(directory, policy, delay)
    log = directory / f"{policy}-L{delay}.log"
    row = dict(workload=work.name, policy=policy, precision="INT32", ram_latency=delay)
    historical_match = "PENDING" if reference else "N/A"
    failure = ""
    try:
        if setup_error:
            raise RuntimeError(setup_error)
        with log.open("w") as stream:
            run = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT,
                                 timeout=timeout)
        output = log.read_text()
        if run.returncode:
            raise RuntimeError(f"simulator exited {run.returncode}: {output[-750:].strip()}")
        row = summarize(output, work, policy, delay, input_reads)
        if reference:
            differences = [f"{key}: expected {value}, got {row.get(key)}"
                           for key, value in reference.items() if str(row.get(key)) != value]
            historical_match = "FAIL" if differences else "PASS"
            if differences:
                raise ValueError("historical counter mismatch: " + "; ".join(differences))
    except subprocess.TimeoutExpired:
        failure = f"simulator exceeded {timeout} seconds"
    except (AssertionError, KeyError, OSError, RuntimeError, ValueError) as exc:
        failure = f"{type(exc).__name__}: {exc}" if str(exc) else "RTL counter invariant failed"
    row.update(correctness="FAIL" if failure else "PASS", historical_match=historical_match,
               failure=failure)
    receipt = log.with_suffix(".json")
    write_json(receipt, dict(manifest_sha256=manifest, command=command, timeout_seconds=timeout,
                             result=row, log_sha256=hashes([log]) if log.exists() else {}))
    detail = f"{row['cycles']:,} cycles" if not failure else f"{failure} ({receipt})"
    print(f"{row['correctness']} {work.name} {policy} L={delay}: {detail}", flush=True)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layer", choices=LAYERS, nargs="+")
    parser.add_argument("--delay", type=int, choices=range(1, 6), nargs="+", default=[1])
    parser.add_argument("--run-id", help="new directory name under the ignored CIFAR sweep runs area")
    parser.add_argument("--plan", action="store_true", help="print simulator argv without building")
    parser.add_argument("--timeout", type=int, default=300, help="wall-clock seconds per simulation")
    parser.add_argument("--ram-mib", type=int, choices=RAM_MIB, default=1,
                        help="modeled benchmark RAM capacity in MiB")
    parser.add_argument("--activation-tile", type=int, choices=(32, 64),
                        help="compare cold and warm activation tiles on full Conv2_1 at 16 MiB")
    parser.add_argument("--direct-output", action="store_true",
                        help="reduce weight-major partials directly into the canonical output layout")
    parser.add_argument("--policy", choices=MODES, help="run only this policy from the selected experiment")
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=3)
    args = parser.parse_args()
    if not __debug__:
        parser.error("assertions must be enabled")
    if len(set(args.layer)) != len(args.layer) or len(set(args.delay)) != len(args.delay):
        parser.error("layers and delays must be unique")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    if args.run_id and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.run_id):
        parser.error("--run-id must start with a letter or digit and contain only letters, digits, _, ., -")
    if args.activation_tile and (args.layer != ["conv2_1_full"] or args.ram_mib != 16):
        parser.error("--activation-tile requires conv2_1_full and --ram-mib 16")
    if args.direct_output and (args.activation_tile or args.layer != ["conv2_1_full"] or args.ram_mib != 16):
        parser.error("--direct-output requires full Conv2_1, 16 MiB and the default activation tile")
    policies = DIRECT_POLICIES if args.direct_output else TILED_POLICIES if args.activation_tile else POLICIES
    if args.policy:
        if args.policy not in policies:
            parser.error("--policy must belong to the selected experiment")
        policies = (args.policy,)
    variants = {"activation_filter_tile": args.activation_tile} if args.activation_tile else {}

    runs = BUILD / "runs"
    root = runs / (args.run_id or "auto")
    layers, delays = sorted(args.layer), sorted(args.delay)
    ram_words = args.ram_mib * 1024 * 1024 // 4
    for layer in layers:
        regions = LAYERS[layer].regions()
        required_bytes = max(base + 4 * words for base, words in regions.values())
        if required_bytes > 4 * ram_words:
            parser.error(f"{layer} needs {required_bytes:,} bytes, exceeding {args.ram_mib} MiB RAM")
    if args.plan:
        print(json.dumps([
            dict(layer=layer, policy=policy, delay=delay, ram_words=ram_words, **variants,
                 command=simulator_command(root / layer, policy, delay))
            for layer in layers for delay in delays for policy in policies
        ], indent=2))
        return 0
    runs.mkdir(parents=True, exist_ok=True)
    if args.run_id:
        try:
            root.mkdir()
        except FileExistsError:
            parser.error(f"run directory already exists: {root}")
    else:
        root = Path(tempfile.mkdtemp(prefix="run-", dir=runs))
    print(f"Run directory: {root}", flush=True)

    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with (HISTORY / "programs.csv").open(newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames + list(EXTRA_FIELDS) + list(variants)
        references = {(row["workload"], row["policy"], int(row["ram_latency"])): row for row in reader}

    provenance = dict(
        revision=baseline.version(["git", "rev-parse", "HEAD"]),
        tracked_changes=subprocess.check_output(
            ["git", "status", "--short", "--untracked-files=no"], cwd=ROOT, text=True
        ).splitlines(),
        invocation=[sys.executable, *sys.argv],
        tools=dict(python=sys.version, verilator=baseline.version(["verilator", "--version"]),
                   compiler=baseline.version(["c++", "--version"])),
    )
    sources = [Path(__file__).resolve(), TEMPLATE, *sorted((ROOT / "rtl").glob("*/*.sv")),
               ROOT / "tb/memory/latency_memory_responder.sv",
               *(ROOT / "scripts" / name for name in (
                   "generate_cifar_conv1.py", "conv1_reference.py", "generate_conv1.py",
                   "generate_matvec_1x16_16x32.py", "run_cifar_conv1.py", "run_scaling_study.py",
                   "run_cache_study.py", "run_memory_latency_sweep.py"))]
    source_sha256 = hashes(sources)
    failed = False
    csv_path = root / "programs.csv"
    partial_csv = root / "programs.partial.csv"
    with partial_csv.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for layer in layers:
            work = LAYERS[layer]
            if args.activation_tile:
                work = replace(work, activation_tile_override=args.activation_tile)
            directory = root / layer
            directory.mkdir()
            scaling.BUILD = directory
            commands = []
            input_reads = 0
            setup_error = ""
            try:
                input_reads = generate_images(directory, work, ram_words, policies)
                if layer != "conv2_1_full":
                    check_images(layer, hashes(sorted(directory.glob("*.hex"))))
                    assert all((work.name, policy, delay) in references
                               for policy in POLICIES for delay in (1, 5)), "missing endpoint reference"
                template = TEMPLATE.read_text()
                for key, value in work.constants(ram_words).items():
                    template = template.replace(f"@{key}@", str(value))
                tb = directory / f"{TOP}.sv"
                tb.write_text(template)
                scaling.compile_tb(TOP, tb, 1, "rtl", commands)
            except (AssertionError, OSError, RuntimeError, ValueError) as exc:
                setup_error = f"setup failed: {type(exc).__name__}: {str(exc)[-1500:]}"

            manifest = directory / "manifest.json"
            write_json(manifest, dict(
                **provenance, configuration=configuration(work, ram_words), build_commands=commands,
                regions={name: dict(base=hex(base), words=words, end_exclusive=hex(base + 4 * words))
                         for name, (base, words) in work.regions().items()},
                source_sha256=source_sha256,
                artifact_sha256=hashes([*sorted(directory.glob("*.hex")),
                                        *sorted(directory.glob("*.sv")),
                                        *directory.glob("rtl_1/build.log")]),
                setup_error=setup_error,
            ))
            manifest_hash = hashes([manifest])
            with ThreadPoolExecutor(max_workers=args.workers) as pool:
                pending = [pool.submit(measure, work, (policy, delay), directory, args.timeout,
                                       input_reads, references.get((work.name, policy, delay)),
                                       manifest_hash, setup_error)
                           for delay in delays for policy in policies]
                for future in pending:
                    row = future.result()
                    writer.writerow({**row, **variants})
                    failed |= row["correctness"] != "PASS"
                    stream.flush()

    partial_csv.replace(csv_path)
    print(f"{'FAIL' if failed else 'PASS'} sweep: {csv_path}", flush=True)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
