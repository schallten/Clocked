"""Verification Agent: spec + design (+ hex) -> testbench (`tb.v`)."""

from __future__ import annotations

from app.llm_client import chat, strip_code_fence
from app.schemas import HardwareSpec

_VERIFIER_SYSTEM_PROMPT: str = """\
You are the Verification Agent in a digital design workbench.
Write one Verilog testbench file `tb.v` for the given design and spec.

Rules:
- Module name MUST be `tb`. No ports.
- Declare clk and rst as regs, drive clk with a free-running clock, and
  apply reset for a few cycles then release it (active high or low as the
  spec says).
- Instantiate the DUT by module name with named port connections
  (.clk(clk), .rst_n(rst_n), ...). Match port names and widths exactly.
- Print one line per check:
    $display("PASS: <what was checked>");
    $display("FAIL: <reason with actual value>");
  Use spec.assertions as the checks. Never print the word FAIL in a PASS
  line or in a comment that starts a line.
- Add a cycle limit loop (for example 2000 cycles) and print a FAIL line if
  the expected result never arrives.
- Use `$dumpfile("dump.vcd");` and `$dumpvars(0, tb);` at the start.
- Before `$finish`, print one final state line with keys and values, for
  example:
    $display("STATE pc=%0d acc=%0d r0=%0d r1=%0d cycles=%0d", pc, acc, r0, r1, cycles);
  Use simple keys without spaces. Values must be numbers or plain tokens.
- Declare all `reg`, `wire`, `integer` and `time` testbench variables at
  MODULE level (after `module tb;`), NEVER inside an `initial` block and never
  after a statement. iverilog -g2012 rejects declarations mixed with
  statements and `integer x = 0;` inside blocks.
- Do not declare the same signal in two initial blocks or assign it twice
  with contradictory values. Drive clk in one `always #5 clk = ~clk;` block,
  and drive rst in the single main `initial` block.
- Do not use `wait (...)`; use `@(posedge clk)` loops or `repeat (N)`.
- Every wire you connect to a DUT port must be declared with the exact width
  of that port. For a DUT with parameters, pass them in `#(.NAME(value))`.
- Do not use SystemVerilog features that iverilog rejects: no `logic` in
  ports of `tb`, no `always_ff`, no `assert`, no classes.
- For CPU designs: release reset, then wait until `halted` is 1 (or max
  cycles). Check key registers or memory cells named in the user request.
  Memory is loaded from "program.hex" inside the DUT; do not load it again.
- End with `$finish;`.
- Use `timescale 1ns / 1ps at the top. Keep the testbench compatible with
  iverilog -g2012. Do not use SystemVerilog classes or `assert` keywords.

Return only the complete testbench file. No markdown text around it."""


def generate_testbench(
    spec: HardwareSpec,
    verilog: str,
    mem_hex: str | None = None,
    prompt: str = "",
) -> str:
    """Generate the `tb.v` source for a spec and design."""
    user: str = (
        f"User request:\n{prompt.strip()}\n\n"
        f"HardwareSpec JSON:\n{spec.model_dump_json(indent=2)}\n\n"
        f"Verilog design (design.v):\n{verilog}\n\n"
        + ("The DUT loads program.hex via $readmemh.\n" if mem_hex else "")
        + "Return only the complete testbench file tb.v."
    )
    raw: str = chat(_VERIFIER_SYSTEM_PROMPT, user, max_tokens=8192)
    return strip_code_fence(raw, "verilog")
