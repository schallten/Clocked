"""Assembler for the minimal 8-bit Clocked ISA.

Machine model
-------------
- 8-bit data width, 8-bit address space (256 bytes).
- Registers: `R0`-`R3`, accumulator `ACC`, program counter `PC`, flags `Z` and `C`.
- Every instruction is 2 bytes: opcode byte, then operand byte. The program
  starts at address 0.
- Output is a `.hex` file with one byte per line (256 lines), ready for
  `$readmemh("program.hex", mem)`.

Instruction set
---------------
```text
NOP                 do nothing
LDI Rd, imm         Rd <- imm ; Z <- (imm == 0)
ADD Rd              ACC <- ACC + Rd ; C <- carry ; Z <- (ACC == 0)   (Rd: R0-R3)
SUB Rd              ACC <- ACC - Rd ; C <- no borrow ; Z <- (ACC == 0)
LOAD [addr]         ACC <- mem[addr] ; Z <- (value == 0)
STORE [addr]        mem[addr] <- ACC
JMP addr            PC <- addr
JZ addr             if Z: PC <- addr
HLT                 stop the CPU
MOV Rd, Rs          Rd <- Rs ; Z <- (value == 0)   (Rd, Rs: R0-R3 or ACC)
```

`MOV` is an addition to the plan's instruction list. Without it the CPU
cannot move a value between `ACC` and a register, and a Fibonacci program
cannot run.

Encoding
--------
```text
0x00 NOP
0x10|rd  LDI        byte 2 = imm8
0x20|rd  ADD        byte 2 = 0x00
0x30|rd  SUB        byte 2 = 0x00
0x40     LOAD       byte 2 = addr8
0x50     STORE      byte 2 = addr8
0x60     JMP        byte 2 = addr8
0x70     JZ         byte 2 = addr8
0x80     HLT        byte 2 = 0x00
0x90     MOV        byte 2 = (dest_id << 4) | src_id   (R0-R3=0-3, ACC=4)
```

Assembly syntax
---------------
- One instruction per line, optional `label:` prefix line.
- Comments start with `;` and run to the end of the line.
- Numbers: decimal (`55`), hex (`0x37`), binary (`0b110111`).
- Labels may be used for `JMP`/`JZ` targets and for `LOAD`/`STORE` addresses.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

MEMORY_SIZE: int = 256
INSTRUCTION_SIZE: int = 2

OP_NOP: int = 0x00
OP_LDI: int = 0x10
OP_ADD: int = 0x20
OP_SUB: int = 0x30
OP_LOAD: int = 0x40
OP_STORE: int = 0x50
OP_JMP: int = 0x60
OP_JZ: int = 0x70
OP_HLT: int = 0x80
OP_MOV: int = 0x90

REGISTER_IDS: dict[str, int] = {
    "R0": 0,
    "R1": 1,
    "R2": 2,
    "R3": 3,
    "ACC": 4,
}
DATA_REGISTERS: tuple[str, ...] = ("R0", "R1", "R2", "R3")

_LABEL_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)$")
_INT_RE = re.compile(r"^(0[xX][0-9a-fA-F]+|0[bB][01]+|[0-9]+)$")


class AssemblerError(ValueError):
    """Raised when assembly text has a syntax or range error.

    `line` is the 1-based source line number, or None for whole-program errors.
    """

    def __init__(self, message: str, line: int | None = None) -> None:
        self.line = line
        self.message = message
        prefix: str = f"Line {line}: " if line is not None else ""
        super().__init__(f"{prefix}{message}")


def _parse_int(token: str, line: int) -> int:
    """Parse a decimal, hex (`0x`) or binary (`0b`) number."""
    cleaned: str = token.strip()
    if not _INT_RE.match(cleaned):
        raise AssemblerError(f"Invalid number {token!r}", line)
    return int(cleaned, 0)


def _parse_byte(token: str, line: int, what: str) -> int:
    """Parse a number in the range 0-255."""
    value: int = _parse_int(token, line)
    if not 0 <= value <= 255:
        raise AssemblerError(f"{what} {value} is out of range 0-255", line)
    return value


def _parse_register(token: str, line: int, allow_acc: bool) -> int:
    """Parse a register name into its id."""
    name: str = token.strip().upper()
    allowed: tuple[str, ...] = DATA_REGISTERS + (("ACC",) if allow_acc else ())
    if name not in allowed:
        joined: str = ", ".join(allowed)
        raise AssemblerError(f"Invalid register {token!r}; expected one of {joined}", line)
    return REGISTER_IDS[name]


def _split_operands(text: str, line: int) -> list[str]:
    """Split an operand string on commas; empty text gives an empty list."""
    stripped: str = text.strip()
    if not stripped:
        return []
    parts: list[str] = [part.strip() for part in stripped.split(",")]
    if any(part == "" for part in parts):
        raise AssemblerError("Empty operand", line)
    return parts


def _parse_address(token: str, line: int, labels: dict[str, int]) -> int:
    """Parse a label name or number for a jump target or memory address."""
    cleaned: str = token.strip()
    if _LABEL_RE.match(cleaned + ":") and not _INT_RE.match(cleaned):
        if cleaned not in labels:
            raise AssemblerError(f"Unknown label {cleaned!r}", line)
        return labels[cleaned]
    return _parse_byte(cleaned, line, "Address")


def _parse_bracketed(token: str, line: int) -> str:
    """Accept `[addr]` or bare `addr` and return the inner text."""
    cleaned: str = token.strip()
    if cleaned.startswith("[") or cleaned.endswith("]"):
        if not (cleaned.startswith("[") and cleaned.endswith("]")):
            raise AssemblerError(f"Malformed memory operand {token!r}", line)
        inner: str = cleaned[1:-1].strip()
        if not inner:
            raise AssemblerError("Empty memory address", line)
        return inner
    return cleaned


def _strip_comment(line_text: str) -> str:
    """Remove a `;` comment from one source line."""
    return line_text.split(";", 1)[0].strip()


def _tokenize(source: str) -> list[tuple[int, str]]:
    """Return `(line_number, mnemonic, operand_text)` triples with labels kept."""
    entries: list[tuple[int, str]] = []
    for number, raw in enumerate(source.splitlines(), start=1):
        text: str = _strip_comment(raw)
        if not text:
            continue
        entries.append((number, text))
    return entries


def assemble(source: str) -> list[int]:
    """Assemble source text into a 256-byte memory image.

    Returns a list of 256 integers (0-255). Unused memory is filled with 0.
    Raises `AssemblerError` on syntax, range or label errors.
    """
    entries: list[tuple[int, str]] = _tokenize(source)
    labels: dict[str, int] = {}
    statements: list[tuple[int, str, str]] = []
    address: int = 0

    for line_number, text in entries:
        rest: str = text
        label_match = _LABEL_RE.match(rest)
        while label_match is not None:
            label: str = label_match.group(1)
            rest = label_match.group(2).strip()
            if label in labels:
                raise AssemblerError(f"Duplicate label {label!r}", line_number)
            labels[label] = address
            label_match = _LABEL_RE.match(rest)
        if rest:
            parts: list[str] = rest.split(None, 1)
            mnemonic: str = parts[0].upper()
            operands: str = parts[1] if len(parts) > 1 else ""
            statements.append((line_number, mnemonic, operands))
            address += INSTRUCTION_SIZE

    if address > MEMORY_SIZE:
        raise AssemblerError(f"Program is {address} bytes; maximum is {MEMORY_SIZE}")

    image: list[int] = [0] * MEMORY_SIZE
    cursor: int = 0

    for line_number, mnemonic, operands in statements:
        byte0: int
        byte1: int = 0

        if mnemonic == "NOP":
            _expect_no_operands(operands, line_number, mnemonic)
            byte0 = OP_NOP
        elif mnemonic == "HLT":
            _expect_no_operands(operands, line_number, mnemonic)
            byte0 = OP_HLT
        elif mnemonic == "LDI":
            ops: list[str] = _split_operands(operands, line_number)
            if len(ops) != 2:
                raise AssemblerError("LDI needs two operands: LDI Rd, imm", line_number)
            rd: int = _parse_register(ops[0], line_number, allow_acc=False)
            imm: int = _parse_byte(ops[1], line_number, "Immediate")
            byte0 = OP_LDI | rd
            byte1 = imm
        elif mnemonic in ("ADD", "SUB"):
            ops = _split_operands(operands, line_number)
            if len(ops) != 1:
                raise AssemblerError(f"{mnemonic} needs one operand: {mnemonic} Rd", line_number)
            rd = _parse_register(ops[0], line_number, allow_acc=False)
            byte0 = (OP_ADD if mnemonic == "ADD" else OP_SUB) | rd
            byte1 = 0
        elif mnemonic in ("LOAD", "STORE"):
            ops = _split_operands(operands, line_number)
            if len(ops) != 1:
                raise AssemblerError(
                    f"{mnemonic} needs one address operand: {mnemonic} [addr]", line_number
                )
            addr_token: str = _parse_bracketed(ops[0], line_number)
            addr: int = _parse_address(addr_token, line_number, labels)
            byte0 = OP_LOAD if mnemonic == "LOAD" else OP_STORE
            byte1 = addr
        elif mnemonic in ("JMP", "JZ"):
            ops = _split_operands(operands, line_number)
            if len(ops) != 1:
                raise AssemblerError(f"{mnemonic} needs one target operand", line_number)
            target: int = _parse_address(ops[0], line_number, labels)
            byte0 = OP_JMP if mnemonic == "JMP" else OP_JZ
            byte1 = target
        elif mnemonic == "MOV":
            ops = _split_operands(operands, line_number)
            if len(ops) != 2:
                raise AssemblerError("MOV needs two operands: MOV Rd, Rs", line_number)
            dest_id: int = _parse_register(ops[0], line_number, allow_acc=True)
            src_id: int = _parse_register(ops[1], line_number, allow_acc=True)
            byte0 = OP_MOV
            byte1 = (dest_id << 4) | src_id
        else:
            raise AssemblerError(f"Unknown instruction {mnemonic!r}", line_number)

        image[cursor] = byte0
        image[cursor + 1] = byte1
        cursor += INSTRUCTION_SIZE

    return image


def _expect_no_operands(operands: str, line: int, mnemonic: str) -> None:
    """Raise when an instruction that takes no operands has extra text."""
    if operands.strip():
        raise AssemblerError(f"{mnemonic} takes no operands", line)


def image_to_hex(image: list[int]) -> str:
    """Format a memory image as one two-digit hex byte per line."""
    return "\n".join(f"{byte:02x}" for byte in image) + "\n"


def assemble_to_hex(source: str) -> str:
    """Assemble source text directly into `.hex` file content."""
    return image_to_hex(assemble(source))


def assemble_file(source_path: Path, output_path: Path | None = None) -> Path:
    """Assemble a `.asm` file into a `.hex` file and return the output path.

    When `output_path` is None, the `.hex` file is written next to the source.
    """
    destination: Path = output_path if output_path is not None else source_path.with_suffix(".hex")
    hex_text: str = assemble_to_hex(source_path.read_text(encoding="utf-8"))
    destination.write_text(hex_text, encoding="utf-8")
    return destination


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point: assemble `program.asm` into `program.hex`."""
    parser = argparse.ArgumentParser(description="Assemble an 8-bit Clocked ISA program.")
    parser.add_argument("source", type=Path, help="Path to the .asm source file")
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output .hex path")
    args = parser.parse_args(argv)
    try:
        output: Path = assemble_file(args.source, args.output)
    except AssemblerError as error:
        print(f"Assembler error: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"File error: {error}", file=sys.stderr)
        return 1
    print(f"Wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
