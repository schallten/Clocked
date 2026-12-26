"""Compile and simulate Verilog in an isolated local Docker container.

The host writes the source files into a temporary directory and mounts it at
`/work` inside a network-less container with memory and CPU limits. `iverilog`
compiles the design, `vvp` runs the simulation, and the resulting `dump.vcd` is
parsed into `SimulationReport`. The temporary directory is always removed.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from app.config import (
    SIM_CPU_LIMIT,
    SIM_IMAGE_NAME,
    SIM_MAX_OUTPUT_CHARS,
    SIM_MEMORY_LIMIT,
    SIM_TIMEOUT_SECONDS,
)
from app.runner.vcd_parser import parse_vcd_file
from app.schemas import SignalTrace, SimulationReport

_DESIGN_FILE: str = "design.v"
_TESTBENCH_FILE: str = "tb.v"
_VCD_FILE: str = "dump.vcd"
_SIM_BINARY: str = "sim.out"
_WORKDIR_IN_CONTAINER: str = "/work"

_FAIL_LINE_RE = re.compile(r"^\s*FAIL\b", re.IGNORECASE)
_STATE_LINE_RE = re.compile(r"^\s*STATE\b(.*)$")
_STATE_PAIR_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_\[\]]*)=(\S+)")


def _truncate(text: str, limit: int = SIM_MAX_OUTPUT_CHARS) -> str:
    """Cut long tool output so API responses stay small."""
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n...[truncated {len(text) - limit} chars]"


def _run_container(
    image: str,
    workdir: Path,
    command: list[str],
    timeout_seconds: int,
) -> tuple[int, str, str, bool]:
    """Run one command in the sandbox container.

    Returns `(returncode, stdout, stderr, timed_out)`. When Docker is missing or
    cannot start the container, returns code 127 and an explanatory stderr.
    """
    container_name: str = f"clocked-sim-{uuid.uuid4().hex[:12]}"
    args: list[str] = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        f"--memory={SIM_MEMORY_LIMIT}",
        f"--cpus={SIM_CPU_LIMIT}",
        "--name",
        container_name,
        "-v",
        f"{workdir}:{_WORKDIR_IN_CONTAINER}:rw",
        "-w",
        _WORKDIR_IN_CONTAINER,
        image,
        *command,
    ]
    try:
        proc = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
    except FileNotFoundError:
        return (
            127,
            "",
            "Docker is not installed or not on PATH. Cannot run the simulation sandbox.",
            False,
        )
    try:
        stdout, stderr = proc.communicate(timeout=timeout_seconds)
        return proc.returncode, stdout, stderr, False
    except subprocess.TimeoutExpired:
        # Stop the container itself, not only the docker client process.
        subprocess.run(
            ["docker", "kill", container_name],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
        )
        try:
            stdout, stderr = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, stderr = proc.communicate()
        message: str = f"Timed out after {timeout_seconds}s and the container was stopped."
        return -1, stdout, (stderr + "\n" + message).strip(), True


def _has_failure_line(stdout: str) -> bool:
    """True when the testbench printed a line that starts with `FAIL`."""
    return any(_FAIL_LINE_RE.match(line) for line in stdout.splitlines())


def parse_final_state(stdout: str) -> dict[str, str]:
    """Extract final state from `STATE key=value ...` lines printed by the testbench.

    Later lines override earlier lines when keys repeat.
    """
    state: dict[str, str] = {}
    for line in stdout.splitlines():
        match = _STATE_LINE_RE.match(line)
        if match is None:
            continue
        for key, value in _STATE_PAIR_RE.findall(match.group(1)):
            state[key] = value
    return state


def _safe_extra_name(name: str) -> str:
    """Reject path tricks in extra file names such as `program.hex`."""
    candidate = Path(name)
    if candidate.name != name or name in ("", ".", ".."):
        raise ValueError(f"Invalid extra file name: {name!r}")
    return name


def simulate(
    design_v: str,
    tb_v: str,
    *,
    extra_files: dict[str, str] | None = None,
    timeout_seconds: int | None = None,
    image: str | None = None,
) -> SimulationReport:
    """Compile and simulate a design plus testbench in Docker.

    `extra_files` maps plain file names (for example `program.hex`) to content.
    Each step (compile, simulate) gets `timeout_seconds`, defaulting to
    `SIM_TIMEOUT_SECONDS`. Returns a `SimulationReport`; compile or tool errors
    are reported through the booleans and `stderr` instead of exceptions.
    """
    timeout: int = timeout_seconds if timeout_seconds is not None else SIM_TIMEOUT_SECONDS
    sim_image: str = image if image is not None else SIM_IMAGE_NAME

    workdir: Path = Path(tempfile.mkdtemp(prefix="clocked-sim-"))
    try:
        (workdir / _DESIGN_FILE).write_text(design_v, encoding="utf-8")
        (workdir / _TESTBENCH_FILE).write_text(tb_v, encoding="utf-8")
        for file_name, content in (extra_files or {}).items():
            safe_name: str = _safe_extra_name(file_name)
            (workdir / safe_name).write_text(content, encoding="utf-8")

        compile_code, compile_out, compile_err, _compile_timeout = _run_container(
            sim_image,
            workdir,
            ["iverilog", "-g2012", "-o", _SIM_BINARY, _DESIGN_FILE, _TESTBENCH_FILE],
            timeout,
        )
        if compile_code != 0:
            return SimulationReport(
                compile_ok=False,
                sim_ok=False,
                assertions_passed=False,
                stdout=_truncate(compile_out),
                stderr=_truncate(compile_err or f"iverilog exited with code {compile_code}"),
                signals=[],
                final_state={},
            )

        sim_code, sim_out, sim_err, sim_timeout = _run_container(
            sim_image,
            workdir,
            ["vvp", _SIM_BINARY],
            timeout,
        )
        sim_ok: bool = sim_code == 0 and not sim_timeout

        signals: list[SignalTrace] = []
        vcd_path: Path = workdir / _VCD_FILE
        if vcd_path.exists():
            signals = parse_vcd_file(vcd_path)

        stdout: str = _truncate(sim_out)
        stderr: str = _truncate(sim_err)
        if not sim_ok and not stderr:
            stderr = f"vvp exited with code {sim_code}"

        return SimulationReport(
            compile_ok=True,
            sim_ok=sim_ok,
            assertions_passed=sim_ok and not _has_failure_line(stdout),
            stdout=stdout,
            stderr=stderr,
            signals=signals,
            final_state=parse_final_state(stdout),
        )
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
