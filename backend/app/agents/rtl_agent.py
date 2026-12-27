"""RTL Design Agent: `HardwareSpec` -> synthesizable Verilog (`design.v`)."""

from __future__ import annotations

from app.llm_client import chat, strip_code_fence
from app.schemas import HardwareSpec

_RTL_SYSTEM_PROMPT: str = """\
You are the RTL Design Agent in a digital design workbench.
Write one synthesizable Verilog/SystemVerilog source file for the given spec.

Rules:
- The top module name MUST equal spec.module_name.
- Port names, directions and widths MUST match spec.ports exactly, plus the
  clock and reset ports from spec.clock and spec.reset (add them as inputs).
  Example: output wire [3:0] led, input wire clk, input wire rst_n.
- Declare all spec.parameters with their defaults as module parameters.
- Use a synchronous design with posedge clock (or the spec edge) and
  asynchronous active-low reset unless the spec says otherwise.
- An output port assigned inside an `always` block MUST be declared
  `output reg` (not `output wire`). Use `output wire` only with `assign`.
- Put module parameters inside the `#(...)` parameter list or as `parameter`
  declarations before any `always` block, never after a port declaration list
  is used procedurally.
- Keep it small and deterministic for iverilog -g2012. No SystemVerilog
  interfaces, classes, or assertions. No delays, no `$finish`, no testbench,
  no `$dumpfile`, no initial blocks that drive hardware state (parameter
  defaults are fine).
- If the spec describes a CPU, implement the exact ISA below with the exact
  instruction encoding. Load memory with:
      initial $readmemh("program.hex", mem);
  and expose useful ports (or readable internal names) matching the spec.
- Use clear internal signal names that match spec.blocks[].signals.

Fixed 8-bit ISA (2 bytes per instruction, program starts at address 0,
256-byte memory, R0-R3, ACC, PC, Z flag, C flag):
  0x00 NOP
  0x10|rd LDI Rd, imm      byte1 = imm8      (rd = 0..3 for R0..R3)
  0x20|rd ADD Rd           byte1 = 0x00      ACC <- ACC + Rd
  0x30|rd SUB Rd           byte1 = 0x00      ACC <- ACC - Rd
  0x40 LOAD [addr]         byte1 = addr8     ACC <- mem[addr]
  0x50 STORE [addr]        byte1 = addr8     mem[addr] <- ACC
  0x60 JMP addr            byte1 = addr8
  0x70 JZ addr             byte1 = addr8     jump if Z flag set
  0x80 HLT                 byte1 = 0x00      stop executing
  0x90 MOV Rd, Rs          byte1 = (dest<<4)|src   (R0-R3=0..3, ACC=4)
Unknown opcodes do nothing. Reset clears PC, ACC, R0-R3 and flags.

Return only the complete Verilog file. No markdown text around it."""


def generate_rtl(spec: HardwareSpec) -> str:
    """Generate the `design.v` source for a spec."""
    user: str = (
        "HardwareSpec JSON:\n"
        f"{spec.model_dump_json(indent=2)}\n\n"
        "Return only the complete Verilog file for design.v."
    )
    raw: str = chat(_RTL_SYSTEM_PROMPT, user, max_tokens=8192)
    return strip_code_fence(raw, "verilog")
