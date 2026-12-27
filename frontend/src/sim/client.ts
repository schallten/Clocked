// Start a fresh simulation worker, wait for the report, and stop the worker.
import type { SimulationReport } from "@/types/clocked";
import type { SimInput } from "./iverilog";
import type { SimWorkerReply } from "./sim.worker";

const SIM_TIMEOUT_MS: number = 15_000;

export function simulateInBrowser(
  input: SimInput,
  timeoutMs: number = SIM_TIMEOUT_MS,
): Promise<SimulationReport> {
  return new Promise((resolve, reject) => {
    const worker: Worker = new Worker(new URL("./sim.worker.ts", import.meta.url), {
      type: "module",
    });

    const timer: number = window.setTimeout(() => {
      worker.terminate();
      reject(new Error("Simulation timed out in the browser."));
    }, timeoutMs);

    worker.onmessage = (event: MessageEvent<SimWorkerReply>): void => {
      window.clearTimeout(timer);
      worker.terminate();
      if (event.data.ok && event.data.report) {
        resolve(event.data.report);
      } else {
        reject(new Error(event.data.error ?? "Browser simulation failed."));
      }
    };

    worker.onerror = (event: ErrorEvent): void => {
      window.clearTimeout(timer);
      worker.terminate();
      reject(new Error(event.message || "The simulation worker crashed."));
    };

    worker.postMessage(input);
  });
}
