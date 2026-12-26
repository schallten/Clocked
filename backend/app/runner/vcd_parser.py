"""Convert a Verilog VCD dump into compact JSON signal traces.

The parser reads `$var` declarations and timestamped value changes. Times are
converted to picoseconds with the `$timescale` header. The number of stored
changes is capped so large traces do not bloat API responses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from app.config import VCD_MAX_EVENTS
from app.schemas import SignalTrace

_DEFAULT_MAX_EVENTS: int = VCD_MAX_EVENTS

_TIME_UNIT_PS: dict[str, int] = {
    "s": 1_000_000_000_000,
    "ms": 1_000_000_000,
    "us": 1_000_000,
    "ns": 1_000,
    "ps": 1,
    "fs": 0,  # sub-picosecond; the parser falls back to 1 tick = 1 ps
}

_TIMESCALE_RE = re.compile(r"^(1|10|100)\s*(s|ms|us|ns|ps|fs)$")


@dataclass
class _SignalInfo:
    """A declared VCD variable."""

    name: str
    width: int
    changes: list[tuple[int, str]] = field(default_factory=list)


def _timescale_to_ps(spec: str) -> int:
    """Return picoseconds per VCD tick for a timescale string such as `1ns`."""
    compact: str = spec.replace(" ", "")
    match = _TIMESCALE_RE.match(compact)
    if match is None:
        return 1
    multiplier: int = int(match.group(1))
    base_ps: int = _TIME_UNIT_PS[match.group(2)]
    return base_ps * multiplier if base_ps > 0 else 1


def _format_vector(token: str) -> str:
    """Normalize a VCD vector token (`b1010`, `hff`, `d9`) to a binary string."""
    value: str = token.strip().lower()
    if not value:
        return "x"
    base: str = value[0]
    digits: str = value[1:].replace("_", "")
    if base == "b":
        return digits if digits else "x"
    if base in ("h", "o", "d"):
        radix: int = {"h": 16, "o": 8, "d": 10}[base]
        try:
            return format(int(digits, radix), "b") if digits else "x"
        except ValueError:
            return digits or "x"
    return value


def _strip_comments(lines: list[str]) -> list[str]:
    """Remove `$comment ... $end` blocks so their text is never parsed."""
    result: list[str] = []
    in_comment: bool = False
    for raw in lines:
        line: str = raw.strip()
        if in_comment:
            if "$end" in line:
                in_comment = False
            continue
        if line.startswith("$comment"):
            if "$end" not in line:
                in_comment = True
            continue
        result.append(raw)
    return result


def parse_vcd_file(path: Path, max_events: int = _DEFAULT_MAX_EVENTS) -> list[SignalTrace]:
    """Parse a VCD file into a list of `SignalTrace` objects."""
    return parse_vcd(path.read_text(encoding="utf-8", errors="replace"), max_events)


def parse_vcd(text: str, max_events: int = _DEFAULT_MAX_EVENTS) -> list[SignalTrace]:
    """Parse VCD text into a list of `SignalTrace` objects.

    Signals appear in declaration order. Stops storing changes at `max_events`
    total events; later changes are ignored.
    """
    by_code: dict[str, list[_SignalInfo]] = {}
    order: list[_SignalInfo] = []
    scope: list[str] = []
    tick_ps: int = 1
    current_time_ps: int = 0
    events: int = 0
    in_header: bool = True

    lines: list[str] = _strip_comments(text.splitlines())
    index: int = 0
    line_count: int = len(lines)

    while index < line_count:
        line: str = lines[index].strip()
        index += 1
        if not line:
            continue

        if line == "$enddefinitions $end":
            in_header = False
            continue

        if line.startswith("$timescale"):
            spec: str = line[len("$timescale"):].strip()
            if "$end" in spec:
                spec = spec.split("$end", 1)[0]
            else:
                parts: list[str] = []
                while index < line_count:
                    part: str = lines[index].strip()
                    index += 1
                    if "$end" in part:
                        parts.append(part.split("$end", 1)[0])
                        break
                    parts.append(part)
                spec = " ".join(parts)
            tick_ps = _timescale_to_ps(spec)
            continue

        if line.startswith("$scope"):
            parts = line.split()
            if len(parts) >= 3:
                scope.append(parts[2])
            continue

        if line.startswith("$upscope"):
            if scope:
                scope.pop()
            continue

        if line.startswith("$var"):
            parts = line.split()
            # $var <type> <width> <code> <name> [extra...] $end
            if len(parts) >= 5:
                try:
                    width: int = int(parts[2])
                except ValueError:
                    width = 1
                code: str = parts[3]
                name: str = ".".join([*scope, parts[4]])
                info = _SignalInfo(name=name, width=width)
                by_code.setdefault(code, []).append(info)
                order.append(info)
            continue

        if line.startswith("$") and line not in ("$dumpvars", "$dumpall", "$dumpon", "$dumpoff"):
            # Skip $date, $version, $enddefinitions and other single-line directives.
            continue

        if not in_header and line.startswith("#"):
            try:
                current_time_ps = int(line[1:]) * tick_ps
            except ValueError:
                current_time_ps = 0
            continue

        if line in ("$dumpvars", "$dumpall", "$dumpon", "$dumpoff", "$end"):
            continue

        first: str = line[0]
        if first in "01xzXZ":
            code = line[1:].strip()
            value: str = first.lower()
            for info in by_code.get(code, []):
                if events < max_events:
                    info.changes.append((current_time_ps, value))
                    events += 1
            continue

        if first in "bB":
            parts = line.split()
            if len(parts) >= 2:
                vector_value: str = _format_vector(parts[0])
                code = parts[1]
                for info in by_code.get(code, []):
                    if events < max_events:
                        info.changes.append((current_time_ps, vector_value))
                        events += 1
            continue

        if first in "rR":
            parts = line.split()
            if len(parts) >= 2:
                real_value: str = parts[0][1:]
                code = parts[1]
                for info in by_code.get(code, []):
                    if events < max_events:
                        info.changes.append((current_time_ps, real_value))
                        events += 1
            continue

    return [SignalTrace(name=info.name, width=info.width, changes=info.changes) for info in order]
