// Run a simulation in the browser. If the WASM simulator fails, try the
// optional Python + Docker backend (if it is running).
import { simulateProject } from "@/lib/api";
import type { SimulationReport } from "@/types/clocked";
import { simulateInBrowser } from "./client";
import type { SimInput } from "./iverilog";

export type SimEngine = "browser" | "backend";

export interface SimResult {
  report: SimulationReport;
  engine: SimEngine;
}

export interface SimRequest extends SimInput {
  assembly?: string | null;
}

export async function runSimulation(input: SimRequest): Promise<SimResult> {
  let browserError: string = "";
  try {
    const report: SimulationReport = await simulateInBrowser(input);
    return { report, engine: "browser" };
  } catch (error) {
    browserError = error instanceof Error ? error.message : String(error);
  }

  try {
    const report: SimulationReport = await simulateProject({
      verilog: input.verilog,
      testbench: input.testbench,
      assembly: input.assembly ?? null,
      mem_hex: input.memHex ?? null,
    });
    return { report, engine: "backend" };
  } catch (error) {
    const backendError: string = error instanceof Error ? error.message : String(error);
    throw new Error(
      `Browser simulation failed: ${browserError} Backend fallback failed: ${backendError}`,
    );
  }
}
