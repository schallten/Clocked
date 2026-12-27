"""Firmware Engineer Agent: `HardwareSpec` -> assembly + hex memory image."""

from __future__ import annotations

from app.assembler.isa_8bit import AssemblerError, assemble_to_hex
from app.llm_client import chat, strip_code_fence
from app.schemas import HardwareSpec

_FIRMWARE_SYSTEM_PROMPT: str = """\
You are the Firmware Engineer Agent in a digital design workbench.
Write an assembly program for the fixed 8-bit Clocked ISA below.

Assembly syntax (one statement per line, `;` starts a comment):
  label:
          LDI R0, 0        ; decimal, 0x hex or 0b binary
          LDI R1, 1
          MOV ACC, R0      ; Rd <- Rs
          ADD R1           ; ACC <- ACC + R1
          SUB R1           ; ACC <- ACC - R1
          LOAD [0x80]      ; ACC <- mem[addr]
          STORE [0x80]     ; mem[addr] <- ACC
          JMP label
          JZ label         ; jump when Z flag is set (result was zero)
          HLT
Operands:
- Rd is one of R0, R1, R2, R3. Rs is R0-R3 or ACC.
- ADD/SUB work on ACC and a register: ACC <- ACC +/- Rd. They set Z.
- LDI sets Z when the immediate is 0. LOAD and MOV set Z.
- Addresses and jump targets are 0-255. Instruction size is 2 bytes, so
  programs can hold at most 128 instructions. Program starts at address 0 and
  memory at address 0 holds code; store data results at 0x80 or higher.
- There is NO HALT-with-value, NO shift, NO multiply, NO indexed addressing.
- Only ACC can do arithmetic. Use MOV to move values between ACC and registers.
- Always finish with HLT.
- Do not use any instruction not listed above.

Return only the assembly source. No markdown text around it."""


def needs_firmware(spec: HardwareSpec) -> bool:
    """True when the spec describes a CPU, memory program or instruction set."""
    if spec.memory_or_isa is not None:
        return True
    hints: tuple[str, ...] = ("cpu", "processor", "asm", "firmware", "program", "instruction")
    text: str = spec.module_name.lower()
    return any(hint in text for hint in hints)


def generate_firmware(
    spec: HardwareSpec,
    verilog: str,
    prompt: str = "",
) -> tuple[str | None, str | None]:
    """Return `(assembly, mem_hex)`, or `(None, None)` for non-CPU designs.

    Retries once with the assembler error message when the assembly does not
    assemble. Raises `AssemblerError` if it still fails.
    """
    if not needs_firmware(spec):
        return None, None

    base_user: str = (
        f"User request:\n{prompt.strip()}\n\n"
        f"HardwareSpec JSON:\n{spec.model_dump_json(indent=2)}\n\n"
        f"Verilog design (design.v):\n{verilog}\n\n"
        "Write the program.asm program for this design. Return only the assembly source."
    )
    assembly_raw: str = chat(_FIRMWARE_SYSTEM_PROMPT, base_user, max_tokens=4096)
    assembly: str = strip_code_fence(assembly_raw, "asm")

    try:
        return assembly, assemble_to_hex(assembly)
    except AssemblerError as first_error:
        retry_user: str = (
            f"{base_user}\n\nYour previous program failed to assemble.\n"
            f"Assembler error: {first_error}\n\n"
            f"Previous program:\n{assembly}\n\n"
            "Fix the program and return the full corrected assembly source only."
        )
        retry_raw: str = chat(_FIRMWARE_SYSTEM_PROMPT, retry_user, max_tokens=4096)
        retry_assembly: str = strip_code_fence(retry_raw, "asm")
        try:
            return retry_assembly, assemble_to_hex(retry_assembly)
        except AssemblerError as second_error:
            raise AssemblerError(
                f"Firmware assembly failed after retry: {second_error}",
                second_error.line,
            ) from second_error
