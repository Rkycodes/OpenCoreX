"""Build and run the pinned PULP AXI smoke test."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "obj_dir" / "axi-ip-smoke"
DEPS = BUILD / "deps"

# PULP AXI v0.39.11 and its corresponding Bender.lock revisions.
REVISIONS = {
    "axi": "42ca270ebd8bbbc1c64ddc0ca712e722eb9e3f06",
    "common_cells": "9ca8a7655f741e7dd5736669a20a301325194c28",
    "tech_cells_generic": "7968dd6e6180df2c644636bc6d2908a49f2190cf",
}


def checkout(name, revision):
    """Cache a detached, read-only-to-this-script dependency checkout."""
    path = DEPS / name
    if not path.exists():
        with tempfile.TemporaryDirectory(dir=DEPS, prefix=f".{name}-") as scratch:
            staging = Path(scratch) / name
            subprocess.run(["git", "init", "--quiet", staging], check=True)
            url = f"https://github.com/pulp-platform/{name}.git"
            subprocess.run(
                ["git", "-C", staging, "fetch", "--quiet", "--depth", "1", url, revision],
                check=True,
            )
            subprocess.run(
                ["git", "-C", staging, "checkout", "--quiet", "--detach", "FETCH_HEAD"],
                check=True,
            )
            staging.rename(path)

    head = subprocess.check_output(["git", "-C", path, "rev-parse", "HEAD"], text=True).strip()
    changes = subprocess.check_output(
        ["git", "-C", path, "--no-optional-locks", "status", "--porcelain"],
        text=True,
    )
    if head != revision or changes:
        raise SystemExit(f"{path} must be clean at {revision}")
    print(f"{name}: {revision}", flush=True)
    return path


def main():
    verilator = os.environ.get("VERILATOR", "verilator")
    if not shutil.which(verilator):
        raise SystemExit("Install Verilator or set VERILATOR to its executable path.")
    subprocess.run([verilator, "--version"], check=True)

    DEPS.mkdir(parents=True, exist_ok=True)
    deps = {name: checkout(name, rev) for name, rev in REVISIONS.items()}
    axi = deps["axi"]
    cells = deps["common_cells"]
    tech = deps["tech_cells_generic"]
    top = "tb_pulp_axi_smoke"
    executable = BUILD / f"V{top}"
    command = [
        verilator, "--binary", "--timing", "--timescale-override", "1ns/1ps",
        "--assert", "-Wno-fatal", "--top-module", top, "--Mdir", BUILD,
        "-j", os.environ.get("AXI_SMOKE_JOBS", "4"),
        f"+incdir+{axi / 'include'}", f"+incdir+{cells / 'include'}",
        "-y", axi / "src", "-y", cells / "src", "-y", tech / "src/rtl",
        cells / "src/cf_math_pkg.sv", axi / "src/axi_pkg.sv",
        ROOT / "tb/interconnect" / f"{top}.sv",
    ]
    build_log = BUILD / "build.log"
    with build_log.open("w") as log:
        build = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
    if build.returncode:
        print(build_log.read_text(errors="replace"), end="")
        raise SystemExit(build.returncode)
    print(f"Build log: {build_log}", flush=True)
    subprocess.run([executable], cwd=BUILD, check=True, timeout=30)


if __name__ == "__main__":
    main()
