"""Pydantic data contracts shared by all Clocked pipeline stages."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ClockSpec(BaseModel):
    """Clock description for a hardware module."""

    name: str = "clk"
    active_edge: Literal["posedge", "negedge"] = "posedge"
    freq_hz: int = 50_000_000


class ResetSpec(BaseModel):
    """Reset description for a hardware module."""

    name: str = "rst_n"
    active_low: bool = True


class PortSpec(BaseModel):
    """One top-level port of the design."""

    name: str
    direction: Literal["input", "output", "inout"]
    width: int = Field(default=1, ge=1)


class ParameterSpec(BaseModel):
    """A Verilog parameter. `CLK_DIV` and similar keep simulation fast."""

    name: str
    default: int | str = 1


class MemoryOrIsaSpec(BaseModel):
    """Optional register/memory/ISA description for CPU-like designs."""

    registers: list[str] = Field(default_factory=list)
    memory_depth: int | None = Field(default=None, ge=1)
    opcodes: list[str] = Field(default_factory=list)


class BlockSpec(BaseModel):
    """One block in the live chip diagram."""

    id: str
    label: str
    kind: Literal[
        "cpu", "alu", "register", "memory", "counter", "gpio", "timer", "other"
    ] = "other"
    signals: list[str] = Field(default_factory=list)


class ConnectionSpec(BaseModel):
    """One wire between two blocks in the live chip diagram."""

    from_: str = Field(alias="from")
    to: str
    label: str = ""

    model_config = {"populate_by_name": True}


class HardwareSpec(BaseModel):
    """Hardware specification produced by the Hardware Architect Agent."""

    module_name: str
    clock: ClockSpec = Field(default_factory=ClockSpec)
    reset: ResetSpec = Field(default_factory=ResetSpec)
    ports: list[PortSpec] = Field(default_factory=list)
    parameters: list[ParameterSpec] = Field(default_factory=list)
    memory_or_isa: MemoryOrIsaSpec | None = None
    blocks: list[BlockSpec] = Field(default_factory=list)
    connections: list[ConnectionSpec] = Field(default_factory=list)
    assertions: list[str] = Field(default_factory=list)


class ProjectBundle(BaseModel):
    """All generated artifacts for one project."""

    spec: HardwareSpec
    verilog: str
    assembly: str | None = None
    mem_hex: str | None = None
    testbench: str


class SignalTrace(BaseModel):
    """Signal changes from the VCD. `changes` holds `[time_ps, value]` pairs.

    Scalar values are `"0"`, `"1"`, `"x"` or `"z"`. Vector values are binary
    strings such as `"1010"`, without the VCD `b` prefix.
    """

    name: str
    width: int = 1
    changes: list[tuple[int, str]] = Field(default_factory=list)


class SimulationReport(BaseModel):
    """Result of one compile and simulation run."""

    compile_ok: bool
    sim_ok: bool
    assertions_passed: bool
    stdout: str = ""
    stderr: str = ""
    signals: list[SignalTrace] = Field(default_factory=list)
    final_state: dict[str, str] = Field(default_factory=dict)


class DebugPatch(BaseModel):
    """Fix proposed by the AI Hardware Debugger."""

    root_cause: str
    target_file: Literal["design.v", "program.asm", "tb.v"]
    updated_content: str
    explanation: str


class GenerateRequest(BaseModel):
    """Body of `POST /api/generate`."""

    prompt: str = Field(min_length=3)


class SimulateRequest(BaseModel):
    """Body of `POST /api/simulate`."""

    verilog: str = Field(min_length=1)
    testbench: str = Field(min_length=1)
    assembly: str | None = None
    mem_hex: str | None = None


class DebugRequest(BaseModel):
    """Body of `POST /api/debug`."""

    verilog: str = Field(min_length=1)
    testbench: str = Field(min_length=1)
    assembly: str | None = None
    mem_hex: str | None = None
    report: SimulationReport
    prompt: str = ""
    spec: HardwareSpec | None = None
    auto_fix: bool = False
    max_fixes: int = Field(default=3, ge=1, le=5)


class DebugResponse(BaseModel):
    """Result of one debug run: last patch, new files and new report."""

    patched: bool
    fixed: bool
    attempts: int
    patch: DebugPatch | None = None
    explanation: str = ""
    report: SimulationReport
    verilog: str
    testbench: str
    assembly: str | None = None
    mem_hex: str | None = None
    history: list[str] = Field(default_factory=list)
