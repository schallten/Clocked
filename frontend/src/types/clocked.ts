// Shared TypeScript interfaces that mirror backend/app/schemas.py.

export interface ClockSpec {
  name: string;
  active_edge: "posedge" | "negedge";
  freq_hz: number;
}

export interface ResetSpec {
  name: string;
  active_low: boolean;
}

export interface PortSpec {
  name: string;
  direction: "input" | "output" | "inout";
  width: number;
}

export interface ParameterSpec {
  name: string;
  default: number | string;
}

export interface MemoryOrIsaSpec {
  registers: string[];
  memory_depth: number | null;
  opcodes: string[];
}

export type BlockKind =
  | "cpu"
  | "alu"
  | "register"
  | "memory"
  | "counter"
  | "gpio"
  | "timer"
  | "other";

export interface BlockSpec {
  id: string;
  label: string;
  kind: BlockKind;
  signals: string[];
}

export interface ConnectionSpec {
  from: string;
  to: string;
  label: string;
}

export interface HardwareSpec {
  module_name: string;
  clock: ClockSpec;
  reset: ResetSpec;
  ports: PortSpec[];
  parameters: ParameterSpec[];
  memory_or_isa: MemoryOrIsaSpec | null;
  blocks: BlockSpec[];
  connections: ConnectionSpec[];
  assertions: string[];
}

export interface ProjectBundle {
  spec: HardwareSpec;
  verilog: string;
  assembly: string | null;
  mem_hex: string | null;
  testbench: string;
}

export interface SignalTrace {
  name: string;
  width: number;
  changes: [number, string][];
}

export interface SimulationReport {
  compile_ok: boolean;
  sim_ok: boolean;
  assertions_passed: boolean;
  stdout: string;
  stderr: string;
  signals: SignalTrace[];
  final_state: Record<string, string>;
}

export interface DebugPatch {
  root_cause: string;
  target_file: "design.v" | "program.asm" | "tb.v";
  updated_content: string;
  explanation: string;
}

export interface DebugResponse {
  patched: boolean;
  fixed: boolean;
  attempts: number;
  patch: DebugPatch | null;
  explanation: string;
  report: SimulationReport;
  verilog: string;
  testbench: string;
  assembly: string | null;
  mem_hex: string | null;
  history: string[];
}

export interface TemplateInfo {
  name: string;
  spec: HardwareSpec;
  verilog: string;
  assembly: string | null;
  mem_hex: string | null;
  testbench: string;
}
