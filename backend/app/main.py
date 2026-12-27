"""FastAPI routes for Clocked: generate, simulate and debug.

Run locally with:
    uvicorn app.main:app --reload --port 8000
from the `backend/` directory (or with `PYTHONPATH=backend`).
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.agents.architect import generate_spec
from app.agents.debugger_agent import diagnose_failure
from app.agents.firmware_agent import generate_firmware
from app.agents.rtl_agent import generate_rtl
from app.agents.verifier_agent import generate_testbench
from app.assembler.isa_8bit import AssemblerError, assemble_to_hex
from app.config import TEMPLATES_DIR
from app.debug_context import build_debug_context
from app.llm_client import LLMError
from app.runner.docker_sim import simulate
from app.schemas import (
    DebugPatch,
    DebugRequest,
    DebugResponse,
    GenerateRequest,
    HardwareSpec,
    ProjectBundle,
    SimulateRequest,
    SimulationReport,
)

app = FastAPI(title="Clocked API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^http://[^/]+:3000$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TemplateInfo(BaseModel):
    """One prebuilt template exposed to the frontend quick-load buttons."""

    name: str
    spec: HardwareSpec
    verilog: str
    assembly: str | None = None
    mem_hex: str | None = None
    testbench: str


def _read_optional(path: Path) -> str | None:
    """Read a UTF-8 text file when it exists, else return None."""
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return None


def load_templates() -> list[TemplateInfo]:
    """Load every template folder that has design.v, tb.v and spec.json."""
    templates: list[TemplateInfo] = []
    if not TEMPLATES_DIR.is_dir():
        return templates
    for folder in sorted(TEMPLATES_DIR.iterdir()):
        if not folder.is_dir():
            continue
        design_path: Path = folder / "design.v"
        tb_path: Path = folder / "tb.v"
        spec_path: Path = folder / "spec.json"
        if not (design_path.is_file() and tb_path.is_file() and spec_path.is_file()):
            continue
        spec = HardwareSpec.model_validate_json(spec_path.read_text(encoding="utf-8"))
        assembly: str | None = _read_optional(folder / "program.asm")
        mem_hex: str | None = _read_optional(folder / "program.hex")
        if mem_hex is None and assembly is not None:
            mem_hex = assemble_to_hex(assembly)
        templates.append(
            TemplateInfo(
                name=folder.name,
                spec=spec,
                verilog=design_path.read_text(encoding="utf-8"),
                assembly=assembly,
                mem_hex=mem_hex,
                testbench=tb_path.read_text(encoding="utf-8"),
            )
        )
    return templates


def run_simulation(
    verilog: str,
    testbench: str,
    mem_hex: str | None = None,
) -> SimulationReport:
    """Simulate one project in Docker, passing `program.hex` when present."""
    extra_files: dict[str, str] | None = (
        {"program.hex": mem_hex} if mem_hex is not None else None
    )
    return simulate(verilog, testbench, extra_files=extra_files)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Simple liveness check for the frontend."""
    return {"status": "ok"}


@app.get("/api/templates", response_model=list[TemplateInfo])
def templates() -> list[TemplateInfo]:
    """List the built-in templates for the quick-load buttons."""
    return load_templates()


@app.post("/api/generate", response_model=ProjectBundle)
def generate(request: GenerateRequest) -> ProjectBundle:
    """Run Architect -> RTL -> Firmware -> Verification and return the bundle."""
    try:
        spec: HardwareSpec = generate_spec(request.prompt)
        verilog: str = generate_rtl(spec)
        assembly, mem_hex = generate_firmware(spec, verilog, prompt=request.prompt)
        testbench: str = generate_testbench(
            spec, verilog, mem_hex=mem_hex, prompt=request.prompt
        )
    except LLMError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except AssemblerError as error:
        raise HTTPException(
            status_code=422, detail=f"Firmware assembly error: {error}"
        ) from error
    return ProjectBundle(
        spec=spec,
        verilog=verilog,
        assembly=assembly,
        mem_hex=mem_hex,
        testbench=testbench,
    )


@app.post("/api/simulate", response_model=SimulationReport)
def run_simulate(request: SimulateRequest) -> SimulationReport:
    """Compile and simulate the given files in the local Docker sandbox.

    When `assembly` is given it is re-assembled so edits to `program.asm` take
    effect even if `mem_hex` is still the old image.
    """
    mem_hex: str | None = request.mem_hex
    try:
        if request.assembly is not None:
            mem_hex = assemble_to_hex(request.assembly)
        return run_simulation(request.verilog, request.testbench, mem_hex)
    except AssemblerError as error:
        raise HTTPException(status_code=422, detail=f"Assembly error: {error}") from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


def _apply_patch(
    patch: DebugPatch,
    verilog: str,
    testbench: str,
    assembly: str | None,
    mem_hex: str | None,
) -> tuple[str, str, str | None, str | None]:
    """Return the files after applying one patch.

    When `program.asm` is patched, it is reassembled and `mem_hex` is
    replaced. Raises `AssemblerError` when the new assembly is invalid.
    """
    if patch.target_file == "design.v":
        return patch.updated_content, testbench, assembly, mem_hex
    if patch.target_file == "tb.v":
        return verilog, patch.updated_content, assembly, mem_hex
    new_assembly: str = patch.updated_content
    return verilog, testbench, new_assembly, assemble_to_hex(new_assembly)


@app.post("/api/debug", response_model=DebugResponse)
def debug(request: DebugRequest) -> DebugResponse:
    """Diagnose a failed run and patch it.

    With `auto_fix=false` one patch is tried. With `auto_fix=true` the loop
    repeats up to `max_fixes` times (default 3) until the simulation passes.
    """
    verilog: str = request.verilog
    testbench: str = request.testbench
    assembly: str | None = request.assembly
    mem_hex: str | None = request.mem_hex
    report: SimulationReport = request.report
    max_attempts: int = request.max_fixes if request.auto_fix else 1

    fixed: bool = report.assertions_passed and report.compile_ok and report.sim_ok
    patched: bool = False
    attempts: int = 0
    last_patch: DebugPatch | None = None
    last_explanation: str = ""
    history: list[str] = []

    while attempts < max_attempts and not fixed:
        attempts += 1
        context: str = build_debug_context(
            report,
            verilog,
            testbench,
            assembly=assembly,
            mem_hex=mem_hex,
            prompt=request.prompt,
        )
        try:
            patch: DebugPatch = diagnose_failure(context)
        except LLMError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error

        last_patch = patch
        last_explanation = patch.explanation
        try:
            verilog, testbench, assembly, mem_hex = _apply_patch(
                patch, verilog, testbench, assembly, mem_hex
            )
        except AssemblerError as error:
            history.append(
                f"Attempt {attempts}: patched {patch.target_file} but assembly failed: {error}"
            )
            continue

        patched = True
        history.append(
            f"Attempt {attempts}: patched {patch.target_file} ({patch.root_cause})"
        )
        report = run_simulation(verilog, testbench, mem_hex)
        fixed = report.compile_ok and report.sim_ok and report.assertions_passed
        if fixed:
            history.append(f"Attempt {attempts}: simulation passed")
        else:
            stdout_fail: str = "; ".join(
                line.strip()
                for line in report.stdout.splitlines()
                if line.strip().lower().startswith("fail")
            )
            reason: str = stdout_fail or (report.stderr.strip().splitlines() or ["still failing"])[-1]
            history.append(f"Attempt {attempts}: still failing: {reason[:300]}")

    return DebugResponse(
        patched=patched,
        fixed=fixed,
        attempts=attempts,
        patch=last_patch,
        explanation=last_explanation,
        report=report,
        verilog=verilog,
        testbench=testbench,
        assembly=assembly,
        mem_hex=mem_hex,
        history=history,
    )
