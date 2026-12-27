"use client";

import { useMemo } from "react";

import {
  changedNear,
  findTrace,
  formatValue,
  shortName,
  valueAt,
} from "@/lib/trace";
import type {
  BlockSpec,
  HardwareSpec,
  SimulationReport,
} from "@/types/clocked";

interface ChipDiagramProps {
  spec: HardwareSpec;
  verilog: string;
  report: SimulationReport;
  timePs: number;
  pulsePs: number;
  selectedBlockId: string | null;
  onSelectBlock: (block: BlockSpec, signal: string | null) => void;
}

const VIEW_WIDTH = 440;
const PAD = 12;
const BLOCK_H = 116;
const GAP_X = 26;
const GAP_Y = 56;

const KIND_CODE: Record<BlockSpec["kind"], string> = {
  cpu: "CPU",
  alu: "ALU",
  register: "REG",
  memory: "MEM",
  counter: "CNT",
  gpio: "I/O",
  timer: "TMR",
  other: "MOD",
};

interface Position {
  x: number;
  y: number;
}

function fallbackBlocks(spec: HardwareSpec, verilog: string): BlockSpec[] {
  const names = Array.from(
    new Set(
      Array.from(
        verilog.matchAll(/^\s*module\s+([A-Za-z_]\w*)/gm),
        (match) => match[1],
      ),
    ),
  );
  if (names.length === 0) names.push(spec.module_name);
  return names.map((name, index) => ({
    id: `module-${index}`,
    label: name.toUpperCase(),
    kind: "other" as const,
    signals: index === 0 ? spec.ports.map((port) => port.name) : [],
  }));
}

/** Point on a block's edge in the direction of another point. */
function edgePoint(
  from: Position,
  width: number,
  height: number,
  toward: Position,
): Position {
  const dx = toward.x - from.x;
  const dy = toward.y - from.y;
  if (dx === 0 && dy === 0) return { x: from.x, y: from.y };
  const halfW = width / 2 + 2;
  const halfH = height / 2 + 2;
  const scaleX = dx !== 0 ? halfW / Math.abs(dx) : Number.POSITIVE_INFINITY;
  const scaleY = dy !== 0 ? halfH / Math.abs(dy) : Number.POSITIVE_INFINITY;
  const scale = Math.min(scaleX, scaleY);
  return { x: from.x + dx * scale, y: from.y + dy * scale };
}

export default function ChipDiagram({
  spec,
  verilog,
  report,
  timePs,
  pulsePs,
  selectedBlockId,
  onSelectBlock,
}: ChipDiagramProps) {
  const blocks = useMemo<BlockSpec[]>(
    () => (spec.blocks.length > 0 ? spec.blocks : fallbackBlocks(spec, verilog)),
    [spec, verilog],
  );

  const blockWidth = useMemo(() => {
    const cols = blocks.length <= 2 ? Math.max(1, blocks.length) : 3;
    return (VIEW_WIDTH - PAD * 2 - GAP_X * (cols - 1)) / cols;
  }, [blocks.length]);

  const cols = blocks.length <= 2 ? Math.max(1, blocks.length) : 3;
  const rows = Math.max(1, Math.ceil(blocks.length / cols));
  const viewHeight = PAD * 2 + rows * BLOCK_H + (rows - 1) * GAP_Y;

  const positions = useMemo(() => {
    const map: Record<string, Position> = {};
    blocks.forEach((block, index) => {
      const col = index % cols;
      const row = Math.floor(index / cols);
      map[block.id] = {
        x: PAD + col * (blockWidth + GAP_X),
        y: PAD + row * (BLOCK_H + GAP_Y),
      };
    });
    return map;
  }, [blocks, cols, blockWidth]);

  const signals = report.signals;

  return (
    <div className="chip-diagram">
      <svg
        viewBox={`0 0 ${VIEW_WIDTH} ${viewHeight}`}
        role="img"
        aria-label="Chip block diagram"
      >
        <defs>
          <marker
            id="arrow"
            markerWidth="7"
            markerHeight="7"
            refX="6"
            refY="3.5"
            orient="auto"
          >
            <path d="M0,0 L7,3.5 L0,7 Z" className="wire-arrow" />
          </marker>
        </defs>

        {spec.connections.map((connection, index) => {
          const fromBlock = positions[connection.from];
          const toBlock = positions[connection.to];
          if (!fromBlock || !toBlock) return null;
          const fromCenter: Position = {
            x: fromBlock.x + blockWidth / 2,
            y: fromBlock.y + BLOCK_H / 2,
          };
          const toCenter: Position = {
            x: toBlock.x + blockWidth / 2,
            y: toBlock.y + BLOCK_H / 2,
          };
          const start = edgePoint(fromCenter, blockWidth, BLOCK_H, toCenter);
          const end = edgePoint(toCenter, blockWidth, BLOCK_H, fromCenter);
          // Bend the wire slightly so parallel wires stay readable.
          const bend = ((index % 3) - 1) * 18;
          const midX = (start.x + end.x) / 2;
          const midY = (start.y + end.y) / 2 + bend;
          const wireTrace = connection.label
            ? findTrace(signals, connection.label)
            : null;
          const wireValue = wireTrace ? valueAt(wireTrace, timePs) : null;
          const labelText = connection.label
            ? wireValue !== null
              ? `${connection.label}=${formatValue(wireValue, wireTrace?.width ?? 1)}`
              : connection.label
            : "";
          return (
            <g key={`${connection.from}-${connection.to}-${index}`}>
              <path
                d={`M ${start.x} ${start.y} Q ${midX} ${midY} ${end.x} ${end.y}`}
                className={`wire ${wireValue === "1" ? "wire-high" : ""}`}
                markerEnd="url(#arrow)"
              />
              {labelText && (
                <text x={midX} y={midY - 5} className="wire-label">
                  {labelText}
                </text>
              )}
            </g>
          );
        })}

        {blocks.map((block) => {
          const pos = positions[block.id];
          if (!pos) return null;
          const blockSignals = block.signals.map((name) => ({
            name,
            trace: findTrace(signals, name),
          }));
          const active = blockSignals.some(
            (entry) =>
              entry.trace !== null &&
              changedNear(entry.trace, timePs, pulsePs),
          );
          const selected = selectedBlockId === block.id;
          const shownSignals = blockSignals.slice(0, 4);
          return (
            <g
              key={block.id}
              className={`chip-block ${active ? "chip-block-active" : ""} ${
                selected ? "chip-block-selected" : ""
              }`}
              onClick={() =>
                onSelectBlock(
                  block,
                  blockSignals[0]?.name ?? null,
                )
              }
            >
              <rect
                x={pos.x}
                y={pos.y}
                width={blockWidth}
                height={BLOCK_H}
                rx={3}
                className="chip-block-rect"
              />
              <rect
                x={pos.x}
                y={pos.y}
                width={blockWidth}
                height={3}
                className="chip-block-top"
              />
              <text x={pos.x + 10} y={pos.y + 22} className="chip-kind">
                {KIND_CODE[block.kind]}
              </text>
              <text x={pos.x + 10} y={pos.y + 42} className="chip-label">
                {block.label}
              </text>
              {shownSignals.map((entry, rowIndex) => {
                const value = entry.trace
                  ? valueAt(entry.trace, timePs)
                  : null;
                const text = entry.trace
                  ? formatValue(value, entry.trace.width)
                  : "-";
                return (
                  <text
                    key={entry.name}
                    x={pos.x + 10}
                    y={pos.y + 62 + rowIndex * 16}
                    className="chip-signal"
                  >
                    {shortName(entry.name)}={text}
                  </text>
                );
              })}
              {blockSignals.length === 0 && (
                <text
                  x={pos.x + 10}
                  y={pos.y + 62}
                  className="chip-signal dim"
                >
                  no signals
                </text>
              )}
            </g>
          );
        })}
      </svg>
      <p className="hint center">
        Click a block to open its signal in Waves and its module in design.v.
      </p>
    </div>
  );
}
