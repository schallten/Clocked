"""Context extractor for the AI Hardware Debugger.

Collects the facts a debugger needs from one failing simulation run:
- compiler/tool errors from `stderr`,
- `FAIL` lines from `stdout`,
- signal waveform slices around the failure time,
- final register and memory values,
- the full source files.
"""

from __future__ import annotations

from app.schemas import SignalTrace, SimulationReport

DEFAULT_MAX_CHARS: int = 24_000
_MAX_CHANGES_PER_SIGNAL: int = 16


def extract_fail_lines(stdout: str) -> list[str]:
    """Return all lines that start with `FAIL` (case-insensitive)."""
    return [
        line.strip()
        for line in stdout.splitlines()
        if line.strip().lower().startswith("fail")
    ]


def extract_pass_lines(stdout: str) -> list[str]:
    """Return all lines that start with `PASS` (case-insensitive)."""
    return [
        line.strip()
        for line in stdout.splitlines()
        if line.strip().lower().startswith("pass")
    ]


def last_event_time(signals: list[SignalTrace]) -> int:
    """Return the latest timestamp in ps across all signals, or 0."""
    latest: int = 0
    for trace in signals:
        if trace.changes:
            time_ps: int = trace.changes[-1][0]
            if time_ps > latest:
                latest = time_ps
    return latest


def slice_signals(
    signals: list[SignalTrace],
    center_ps: int,
    window_ps: int,
    max_changes: int = _MAX_CHANGES_PER_SIGNAL,
) -> list[tuple[str, int, list[tuple[int, str]]]]:
    """Return `(name, width, changes)` slices inside a time window.

    Changes within `[center_ps - window_ps, center_ps]` are kept. When a
    slice has more than `max_changes` entries, the first and last ones are
    kept so the trend is still visible. Signals with no changes in the window
    are skipped.
    """
    start: int = max(0, center_ps - window_ps)
    result: list[tuple[str, int, list[tuple[int, str]]]] = []
    for trace in signals:
        inside: list[tuple[int, str]] = [
            (time_ps, value)
            for time_ps, value in trace.changes
            if start <= time_ps <= center_ps
        ]
        if not inside:
            continue
        if len(inside) > max_changes:
            head: int = max_changes // 2
            tail: int = max_changes - head
            inside = inside[:head] + inside[-tail:]
        result.append((trace.name, trace.width, inside))
    return result


def format_signal_slice(
    slices: list[tuple[str, int, list[tuple[int, str]]]],
) -> str:
    """Format signal slices as compact text lines for the LLM prompt."""
    lines: list[str] = []
    for name, width, changes in slices:
        text: str = ", ".join(f"{time_ps}ps={value}" for time_ps, value in changes)
        lines.append(f"{name}[{width}]: {text}")
    return "\n".join(lines)


def build_debug_context(
    report: SimulationReport,
    verilog: str,
    testbench: str,
    *,
    assembly: str | None = None,
    mem_hex: str | None = None,
    prompt: str = "",
    max_chars: int = DEFAULT_MAX_CHARS,
) -> str:
    """Build the text context passed to the debugger agent.

    The latest signal change time is used as the failure time, because `vvp`
    output has no timestamps. The slice covers the last 10% of the run.
    """
    fail_lines: list[str] = extract_fail_lines(report.stdout)
    pass_lines: list[str] = extract_pass_lines(report.stdout)
    end_ps: int = last_event_time(report.signals)
    window_ps: int = max(1, end_ps // 10)
    slices_text: str = format_signal_slice(
        slice_signals(report.signals, end_ps, window_ps)
    )
    final_state_text: str = "\n".join(
        f"{key}={value}" for key, value in report.final_state.items()
    )

    parts: list[str] = [
        "## Simulation status",
        f"compile_ok={report.compile_ok} sim_ok={report.sim_ok} "
        f"assertions_passed={report.assertions_passed}",
        "",
        "## FAIL lines",
        "\n".join(fail_lines) if fail_lines else "(none)",
        "",
        "## PASS lines",
        "\n".join(pass_lines) if pass_lines else "(none)",
        "",
        "## stderr (iverilog / vvp errors)",
        (report.stderr.strip() or "(empty)")[:6000],
        "",
        "## stdout (cut)",
        (report.stdout.strip() or "(empty)")[:4000],
        "",
        "## Final state",
        final_state_text or "(none)",
        "",
        f"## Signal changes in the last {window_ps} ps (up to {end_ps} ps)",
        slices_text[:8000] or "(no signal changes)",
        "",
    ]
    if prompt:
        parts.extend(["## Original user request", prompt.strip(), ""])
    parts.extend(
        [
            "## Current design.v",
            verilog,
            "",
            "## Current tb.v",
            testbench,
            "",
        ]
    )
    if assembly is not None:
        parts.extend(["## Current program.asm", assembly, ""])
    if mem_hex is not None:
        parts.append("The design loads program.hex, re-assembled from program.asm.")

    context: str = "\n".join(parts)
    if len(context) > max_chars:
        # Keep the head (status/errors) and the tail (files), cut the middle.
        head_len: int = max_chars // 2
        tail_len: int = max_chars - head_len - 40
        context = (
            context[:head_len]
            + "\n...[context cut]...\n"
            + context[-tail_len:]
        )
    return context
