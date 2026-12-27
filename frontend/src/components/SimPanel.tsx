"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import ChipDiagram from "@/components/ChipDiagram";
import type { SimEngine } from "@/sim";
import {
  allChangeTimes,
  clockPeriod,
  formatValue,
  shortName,
  totalDuration,
  valueAt,
} from "@/lib/trace";
import type {
  BlockSpec,
  ProjectBundle,
  SignalTrace,
  SimulationReport,
} from "@/types/clocked";

type SimTab = "chip" | "waves" | "state" | "logs";

interface SimPanelProps {
  bundle: ProjectBundle | null;
  report: SimulationReport | null;
  engine: SimEngine | null;
  simulating: boolean;
  onSimulate: () => void;
  debugging: boolean;
  timePs: number;
  onTimeChange: (timePs: number) => void;
  selectedSignal: string | null;
  onSelectSignal: (name: string | null) => void;
  selectedBlockId: string | null;
  onSelectBlock: (block: BlockSpec, signal: string | null) => void;
  debugHistory: string[];
  debugExplanation: string;
}

const TABS: { key: SimTab; label: string }[] = [
  { key: "chip", label: "Chip" },
  { key: "waves", label: "Waves" },
  { key: "state", label: "State" },
  { key: "logs", label: "Logs" },
];

function failLines(stdout: string): string[] {
  return stdout
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line.toLowerCase().startsWith("fail"));
}

function formatTime(ps: number): string {
  if (ps >= 1_000_000) return `${(ps / 1_000_000).toFixed(2)} us`;
  if (ps >= 1_000) return `${(ps / 1_000).toFixed(1)} ns`;
  return `${ps} ps`;
}

function levelFor(value: string): number {
  if (value === "1") return 1;
  if (value === "0") return 0;
  if (/[xz]/i.test(value)) return 0.5;
  return value.replace(/^0+/, "") !== "" ? 1 : 0;
}

function buildWavePath(
  trace: SignalTrace,
  duration: number,
  plotX: number,
  plotW: number,
  yHigh: number,
  yLow: number,
  yMid: number,
): string {
  if (trace.changes.length === 0) return "";
  const xOf = (time: number): number =>
    plotX + (duration > 0 ? (time / duration) * plotW : 0);
  const yOf = (value: string): number => {
    const level = levelFor(value);
    if (level === 1) return yHigh;
    if (level === 0) return yLow;
    return yMid;
  };
  let d = `M ${plotX} ${yOf(trace.changes[0][1])}`;
  for (const [time, value] of trace.changes) {
    d += ` H ${xOf(time).toFixed(2)} V ${yOf(value)}`;
  }
  d += ` H ${(plotX + plotW).toFixed(2)}`;
  return d;
}

interface WavesViewProps {
  signals: SignalTrace[];
  timePs: number;
  duration: number;
  selectedSignal: string | null;
  onSelectSignal: (name: string | null) => void;
  onTimeChange: (timePs: number) => void;
}

function WavesView({
  signals,
  timePs,
  duration,
  selectedSignal,
  onSelectSignal,
  onTimeChange,
}: WavesViewProps) {
  const traces = useMemo<SignalTrace[]>(
    () =>
      [...signals]
        .sort((a, b) => shortName(a.name).localeCompare(shortName(b.name)))
        .slice(0, 24),
    [signals],
  );

  const labelW = 104;
  const viewW = 440;
  const plotX = labelW;
  const plotW = viewW - plotX - 10;
  const padTop = 12;
  const rowH = 40;
  const viewH = padTop + traces.length * rowH + 10;
  const cursorX = duration > 0 ? plotX + (timePs / duration) * plotW : plotX;

  const handlePlotClick = (
    event: React.MouseEvent<SVGSVGElement>,
  ): void => {
    const rect = event.currentTarget.getBoundingClientRect();
    const viewX = ((event.clientX - rect.left) / rect.width) * viewW;
    const ratio = Math.min(1, Math.max(0, (viewX - plotX) / plotW));
    onTimeChange(Math.round(ratio * duration));
  };

  if (traces.length === 0) {
    return <div className="empty-state">No signals in the simulation report.</div>;
  }

  return (
    <div className="waves-scroll">
      <svg
        viewBox={`0 0 ${viewW} ${viewH}`}
        className="waves-svg"
        onClick={handlePlotClick}
      >
        {traces.map((trace, index) => {
          const rowTop = padTop + index * rowH;
          const yHigh = rowTop + 10;
          const yLow = rowTop + 28;
          const yMid = rowTop + 19;
          const selected =
            selectedSignal !== null &&
            (trace.name === selectedSignal ||
              trace.name.endsWith(`.${selectedSignal}`) ||
              shortName(trace.name) === selectedSignal);
          const path = buildWavePath(
            trace,
            duration,
            plotX,
            plotW,
            yHigh,
            yLow,
            yMid,
          );

          const vectorLabels: { x: number; text: string }[] = [];
          if (trace.width > 1) {
            let lastX = -100;
            for (const [time, value] of trace.changes) {
              const x =
                plotX + (duration > 0 ? (time / duration) * plotW : 0);
              if (x - lastX >= 54) {
                vectorLabels.push({
                  x: Math.min(x + 3, plotX + plotW - 26),
                  text: formatValue(value, trace.width),
                });
                lastX = x;
              }
            }
          }

          return (
            <g key={trace.name}>
              {selected && (
                <rect
                  x={0}
                  y={rowTop}
                  width={viewW}
                  height={rowH}
                  className="wave-row-selected"
                />
              )}
              <text
                x={6}
                y={rowTop + 24}
                className={`wave-label ${selected ? "wave-label-selected" : ""}`}
                onClick={(event) => {
                  event.stopPropagation();
                  onSelectSignal(selected ? null : trace.name);
                }}
              >
                {shortName(trace.name)}
              </text>
              <line
                x1={plotX}
                y1={rowTop + rowH}
                x2={viewW - 10}
                y2={rowTop + rowH}
                className="wave-grid"
              />
              <path
                d={path}
                className={`wave-line ${selected ? "wave-line-selected" : ""}`}
              />
              {vectorLabels.map((label, labelIndex) => (
                <text
                  key={labelIndex}
                  x={label.x}
                  y={rowTop + 9}
                  className="wave-value"
                >
                  {label.text}
                </text>
              ))}
            </g>
          );
        })}

        <line
          x1={cursorX}
          y1={0}
          x2={cursorX}
          y2={viewH}
          className="wave-cursor"
        />
      </svg>
    </div>
  );
}

interface StateViewProps {
  report: SimulationReport;
  timePs: number;
  assertions: string[];
}

function StateView({ report, timePs, assertions }: StateViewProps) {
  const traces = useMemo<SignalTrace[]>(
    () =>
      [...report.signals]
        .sort((a, b) => shortName(a.name).localeCompare(shortName(b.name)))
        .slice(0, 60),
    [report.signals],
  );
  const finalEntries = Object.entries(report.final_state);

  return (
    <div className="state-view">
      <div className="label">AT {formatTime(timePs)}</div>
      <table className="data-table">
        <thead>
          <tr>
            <th>SIGNAL</th>
            <th>VALUE</th>
            <th>BITS</th>
          </tr>
        </thead>
        <tbody>
          {traces.map((trace) => (
            <tr key={trace.name}>
              <td>{shortName(trace.name)}</td>
              <td className="accent">
                {formatValue(valueAt(trace, timePs), trace.width)}
              </td>
              <td className="dim">{trace.width}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="label spaced">FINAL STATE</div>
      {finalEntries.length === 0 ? (
        <div className="dim">No STATE line in the testbench output.</div>
      ) : (
        <table className="data-table">
          <tbody>
            {finalEntries.map(([key, value]) => (
              <tr key={key}>
                <td>{key}</td>
                <td className="accent">{value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {assertions.length > 0 && (
        <>
          <div className="label spaced">CHECKS</div>
          <ul className="assertion-list">
            {assertions.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

export default function SimPanel({
  bundle,
  report,
  engine,
  simulating,
  onSimulate,
  debugging,
  timePs,
  onTimeChange,
  selectedSignal,
  onSelectSignal,
  selectedBlockId,
  onSelectBlock,
  debugHistory,
  debugExplanation,
}: SimPanelProps) {
  const [tab, setTab] = useState<SimTab>("chip");
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);

  const signals = report?.signals ?? [];
  const duration = useMemo<number>(() => totalDuration(signals), [signals]);
  const changeTimes = useMemo<number[]>(
    () => allChangeTimes(signals),
    [signals],
  );
  const pulsePs = useMemo<number>(
    () =>
      clockPeriod(signals, bundle?.spec.clock.name ?? "clk") *
      (bundle?.spec.clock.active_edge === "negedge" ? 2 : 1),
    [signals, bundle?.spec.clock.name, bundle?.spec.clock.active_edge],
  );

  const timeRef = useRef<number>(timePs);
  timeRef.current = timePs;
  const onTimeChangeRef = useRef(onTimeChange);
  onTimeChangeRef.current = onTimeChange;

  useEffect(() => {
    if (!playing || duration <= 0) return;
    const step = Math.max(1, (duration * speed) / 80);
    const id = window.setInterval(() => {
      onTimeChangeRef.current(Math.min(duration, timeRef.current + step));
    }, 50);
    return () => window.clearInterval(id);
  }, [playing, speed, duration]);

  useEffect(() => {
    if (playing && duration > 0 && timePs >= duration) setPlaying(false);
  }, [playing, timePs, duration]);

  const passed = Boolean(
    report && report.compile_ok && report.sim_ok && report.assertions_passed,
  );

  function stepChange(direction: 1 | -1): void {
    if (direction === 1) {
      const next = changeTimes.find((time) => time > timePs);
      if (next !== undefined) onTimeChange(next);
    } else {
      for (let i = changeTimes.length - 1; i >= 0; i -= 1) {
        if (changeTimes[i] < timePs) {
          onTimeChange(changeTimes[i]);
          return;
        }
      }
      onTimeChange(0);
    }
  }

  function togglePlay(): void {
    if (duration <= 0) return;
    if (!playing && timePs >= duration) onTimeChange(0);
    setPlaying((value) => !value);
  }

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent): void {
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      if (!report || tab === "logs") return;
      if (event.key === "ArrowRight") {
        event.preventDefault();
        stepChange(1);
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        stepChange(-1);
      } else if (event.key === " ") {
        event.preventDefault();
        togglePlay();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  const fails = report ? failLines(report.stdout) : [];

  return (
    <section className="panel sim-panel">
      <div className="panel-header">
        <span className="label">
          SIMULATION{engine ? ` · ${engine === "browser" ? "WASM" : "DOCKER"}` : ""}
        </span>
        <button
          type="button"
          className="btn btn-primary btn-small"
          onClick={onSimulate}
          disabled={!bundle || simulating || debugging}
        >
          {simulating ? "Running..." : "Run Simulation"}
        </button>
      </div>

      {!report ? (
        <div className="empty-state">
          <p>No simulation yet.</p>
          <p className="dim">
            Load or generate a design, then press Run Simulation.
          </p>
        </div>
      ) : (
        <>
          <div className={`banner ${passed ? "banner-pass" : "banner-fail"}`}>
            <span className="banner-status">
              {passed ? "PASS" : "FAIL"}
            </span>
            <span className="banner-detail">
              {passed
                ? "All checks passed"
                : !report.compile_ok
                  ? "Compile failed"
                  : !report.sim_ok
                    ? "Simulation error"
                    : fails.length > 0
                      ? fails[0]
                      : "Assertion failed"}
            </span>
          </div>

          <div className="tabs">
            {TABS.map((item) => (
              <button
                key={item.key}
                type="button"
                className={`tab ${tab === item.key ? "tab-active" : ""}`}
                onClick={() => setTab(item.key)}
              >
                {item.label}
              </button>
            ))}
          </div>

          {tab !== "logs" && duration > 0 && (
            <div className="scrubber">
              <button
                type="button"
                className="btn btn-icon"
                onClick={() => stepChange(-1)}
                title="Previous change (Left arrow)"
              >
                {"<"}
              </button>
              <button
                type="button"
                className="btn btn-icon"
                onClick={togglePlay}
                title="Play / pause (Space)"
              >
                {playing ? "II" : ">"}
              </button>
              <button
                type="button"
                className="btn btn-icon"
                onClick={() => stepChange(1)}
                title="Next change (Right arrow)"
              >
                {">"}
              </button>
              <input
                type="range"
                className="scrubber-range"
                min={0}
                max={duration}
                step={1}
                value={Math.min(timePs, duration)}
                onChange={(event) =>
                  onTimeChange(Number(event.target.value))
                }
                aria-label="Time scrubber"
              />
              <span className="time-readout">
                {formatTime(Math.min(timePs, duration))}
              </span>
              <select
                className="speed-select"
                value={speed}
                onChange={(event) => setSpeed(Number(event.target.value))}
                aria-label="Playback speed"
              >
                <option value={0.25}>0.25x</option>
                <option value={1}>1x</option>
                <option value={4}>4x</option>
                <option value={16}>16x</option>
              </select>
            </div>
          )}

          <div className="sim-body">
            {tab === "chip" && bundle && (
              <ChipDiagram
                spec={bundle.spec}
                verilog={bundle.verilog}
                report={report}
                timePs={Math.min(timePs, duration)}
                pulsePs={pulsePs}
                selectedBlockId={selectedBlockId}
                onSelectBlock={onSelectBlock}
              />
            )}
            {tab === "waves" && (
              <WavesView
                signals={signals}
                timePs={Math.min(timePs, duration)}
                duration={duration}
                selectedSignal={selectedSignal}
                onSelectSignal={onSelectSignal}
                onTimeChange={onTimeChange}
              />
            )}
            {tab === "state" && (
              <StateView
                report={report}
                timePs={Math.min(timePs, duration)}
                assertions={bundle?.spec.assertions ?? []}
              />
            )}
            {tab === "logs" && (
              <div className="logs-view">
                {(debugHistory.length > 0 || debugExplanation) && (
                  <div className="log-block">
                    <div className="label">DEBUG</div>
                    {debugHistory.map((line, index) => (
                      <div key={index} className="log-line">
                        {line}
                      </div>
                    ))}
                    {debugExplanation && (
                      <div className="log-line dim">{debugExplanation}</div>
                    )}
                  </div>
                )}
                <div className="log-block">
                  <div className="label">STDOUT</div>
                  <pre className="log-pre">{report.stdout || "(empty)"}</pre>
                </div>
                <div className="log-block">
                  <div className="label">STDERR</div>
                  <pre className="log-pre">{report.stderr || "(empty)"}</pre>
                </div>
              </div>
            )}
          </div>
        </>
      )}
    </section>
  );
}
