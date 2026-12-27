"""Hardware Architect Agent: plain-English prompt -> `HardwareSpec` JSON."""

from __future__ import annotations

from app.llm_client import chat_json
from app.schemas import HardwareSpec

_ISA_NOTE: str = """\
The project ships one fixed 8-bit ISA and assembler. If the user asks for a
CPU/processor with firmware, describe THIS ISA in memory_or_isa:
- registers: ["R0", "R1", "R2", "R3", "ACC"] plus "PC", "Z", "C" as flags
- memory_depth: 256
- opcodes: ["NOP", "LDI Rd, imm", "ADD Rd", "SUB Rd", "LOAD [addr]",
  "STORE [addr]", "JMP addr", "JZ addr", "HLT", "MOV Rd, Rs"]
  (Rd = R0-R3; Rs = R0-R3 or ACC; every instruction is 2 bytes, program starts at 0;
  LOAD/STORE address is one byte; results are stored with STORE [addr]).
Do not invent different instruction names for a CPU design."""

_SYSTEM_PROMPT: str = f"""\
You are the Hardware Architect Agent in a digital design workbench.
Turn the user request into one strict HardwareSpec JSON object.

Return JSON only with these keys:
- "module_name": lowercase Verilog identifier, for example "led_controller".
- "clock": {{"name": "clk", "active_edge": "posedge", "freq_hz": <int>}}
  Use a small freq_hz (1000-50000000) so simulation stays fast.
- "reset": {{"name": "rst_n", "active_low": true}} (or active_low false for rst).
- "ports": list of {{"name", "direction": "input|output|inout", "width": <int>}}.
  List only ports besides clk and reset; clk and reset are always added.
- "parameters": list of {{"name", "default"}}. Use a small counter/divider
  parameter (for example CLK_DIV = 4) so simulation ends in a few microseconds.
- "memory_or_isa": null, or {{"registers": [...], "memory_depth": <int>, "opcodes": [...]}}
  when the design has a CPU, instruction set, or program.
- "blocks": list of logical blocks for a live chip diagram, each
  {{"id", "label", "kind", "signals": [...]}} where "kind" is one of
  cpu, alu, register, memory, counter, gpio, timer, other, and "signals" are
  the Verilog signal names (in the top module) that make the block active.
  Always give 2 to 6 meaningful blocks.
- "connections": list of {{"from": "id", "to": "id", "label": "wire name"}}
  between block ids. Use ids from "blocks".
- "assertions": list of 2 to 5 plain-English checks the testbench must enforce.
  Make each check concrete and measurable from the top-level ports or
  top-level registers/memory, for example:
  "led is not 0 within 200 clock cycles after reset is released".

Keep the design small enough to simulate in under 15 seconds.
{_ISA_NOTE}"""


def generate_spec(prompt: str) -> HardwareSpec:
    """Turn a user prompt into a validated `HardwareSpec`."""
    user: str = (
        "User request:\n"
        f"{prompt.strip()}\n\n"
        "Return only the HardwareSpec JSON object."
    )
    return chat_json(_SYSTEM_PROMPT, user, HardwareSpec, max_tokens=4096)
