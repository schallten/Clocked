// Web Worker: runs the WASM simulator off the page thread so the UI stays responsive.

import type { SimulationReport } from "@/types/clocked";
import { runWasmSimulation } from "./iverilog";
import type { SimInput } from "./iverilog";

export interface SimWorkerReply {
  ok: boolean;
  report?: SimulationReport;
  error?: string;
}

interface WorkerScope {
  onmessage: ((event: MessageEvent<SimInput>) => void) | null;
  postMessage(message: SimWorkerReply): void;
}

const scope = self as unknown as WorkerScope;

scope.onmessage = async (event: MessageEvent<SimInput>): Promise<void> => {
  try {
    const report: SimulationReport = await runWasmSimulation(event.data);
    scope.postMessage({ ok: true, report });
  } catch (error) {
    scope.postMessage({
      ok: false,
      error: error instanceof Error ? error.message : String(error),
    });
  }
};
