// Compile and simulate Verilog in the browser with Icarus Verilog WebAssembly.
// It runs the same three steps as the Docker sandbox:
//   ivlpp (preprocess) -> ivl (compile to .vvp) -> vvp (simulate, write VCD).

import type { SignalTrace, SimulationReport } from "@/types/clocked";
import { parseVcd } from "./vcd";
import initIvl from "./vendor/ivl.js";
import initIvlpp from "./vendor/ivlpp.js";
import initVvp from "./vendor/vvp.js";
import type { EmscriptenModule } from "./vendor/emscripten";

export interface SimInput {
  verilog: string;
  testbench: string;
  memHex?: string | null;
}

// Settings for `ivl` so it emits a single `.vvp` file (same as `-g2012`).
const IVL_CONF: string = [
  "basedir:/",
  "module:system.vpi",
  "generation:2012",
  "generation:no-specify",
  "out:/out.vvp",
  "iwidth:32",
  "widthcap:65536",
  "functor:cprop",
  "functor:nodangle",
  "flag:DLL=vvp.tgt",
  "",
].join("\n");

// Icarus prints these harmless lines because the wasm build has no dynamic loader.
const NOISE_RE: RegExp = /system\.vpi|dynamic linking not enabled/;

const FAIL_LINE_RE: RegExp = /^\s*FAIL\b/i;
const STATE_LINE_RE: RegExp = /^\s*STATE\b(.*)$/;
const STATE_PAIR_RE: RegExp = /([A-Za-z_][A-Za-z0-9_[\]]*)=(\S+)/g;

/** Read `STATE key=value ...` values printed by the testbench. */
export function parseFinalState(stdout: string): Record<string, string> {
  const state: Record<string, string> = {};
  for (const line of stdout.split("\n")) {
    const match: RegExpMatchArray | null = line.match(STATE_LINE_RE);
    if (match === null) continue;
    for (const pair of match[1].matchAll(STATE_PAIR_RE)) {
      state[pair[1]] = pair[2];
    }
  }
  return state;
}

function hasFailureLine(stdout: string): boolean {
  return stdout.split("\n").some((line) => FAIL_LINE_RE.test(line));
}

function ensureTrailingNewline(text: string): string {
  return text.endsWith("\n") ? text : `${text}\n`;
}

function cleanErrors(lines: string[]): string {
  return lines
    .join("\n")
    .split("\n")
    .filter((line) => !NOISE_RE.test(line))
    .join("\n")
    .trim();
}

/**
 * Compile and run one design + testbench.
 * By default the bundler finds the .wasm files next to the .js glue code.
 * Pass `wasmBase` (a folder path ending in `/`) to load them from that folder instead.
 * Throws only on engine errors; compile/sim failures go into the report.
 */
export async function runWasmSimulation(
  input: SimInput,
  wasmBase?: string,
): Promise<SimulationReport> {
  const locate = (name: string): string => `${wasmBase ?? ""}${name}`;
  const loader = wasmBase ? { locateFile: locate } : {};

  // 1. Preprocess both files together so `define and `include work.
  const ppOut: string[] = [];
  const pp: EmscriptenModule = await initIvlpp({
    print: (text: string) => ppOut.push(text),
    printErr: () => {},
    ...loader,
  });
  pp.FS.writeFile("/design.v", ensureTrailingNewline(input.verilog));
  pp.FS.writeFile("/tb.v", ensureTrailingNewline(input.testbench));
  pp.callMain(["-L", "/design.v", "/tb.v"]);
  // stdin is not used; `-L` keeps `line directives so errors show the right file.
  const preprocessed: string = `${ppOut.join("\n")}\n`;

  // 2. Compile the preprocessed source to a .vvp program.
  const compileErr: string[] = [];
  const ivl: EmscriptenModule = await initIvl({
    print: () => {},
    printErr: (text: string) => compileErr.push(text),
    ...loader,
  });
  ivl.FS.writeFile("/ivl.conf", IVL_CONF);
  ivl.FS.writeFile("/src.v", preprocessed);
  ivl.callMain(["-C/ivl.conf", "--", "/src.v"]);

  let vvp: Uint8Array | null = null;
  try {
    vvp = ivl.FS.readFile("/out.vvp");
  } catch {
    // No output file means the compile failed.
  }

  if (vvp === null) {
    const errors: string = cleanErrors(compileErr);
    return {
      compile_ok: false,
      sim_ok: false,
      assertions_passed: false,
      stdout: "",
      stderr: errors || "Compile failed.",
      signals: [],
      final_state: {},
    };
  }

  // 3. Run the simulation. `program.hex` is visible to $readmemh in the testbench.
  const simOut: string[] = [];
  const vvpModule: EmscriptenModule = await initVvp({
    print: (text: string) => simOut.push(text),
    printErr: (text: string) => simOut.push(text),
    ...loader,
  });
  vvpModule.FS.writeFile("/sim.vvp", vvp);
  if (input.memHex) {
    vvpModule.FS.writeFile("/program.hex", ensureTrailingNewline(input.memHex));
  }

  let simOk: boolean = true;
  let simErrors: string = "";
  try {
    // The `$finish` in the testbench stops the program normally.
    vvpModule.callMain(["/sim.vvp"]);
  } catch (error) {
    // Emscripten throws to stop the runtime; a non-zero exit is a real failure.
    const message: string = error instanceof Error ? error.message : String(error);
    if (!/Program terminated/i.test(message)) {
      simOk = false;
      simErrors = message;
    }
  }

  let vcd: string | null = null;
  try {
    vcd = vvpModule.FS.readFile("/dump.vcd", { encoding: "utf8" });
  } catch {
    // The testbench may not dump a VCD.
  }

  const stdout: string = simOut.join("\n");
  const stderr: string = simErrors || cleanErrors(compileErr);
  const signals: SignalTrace[] = vcd ? parseVcd(vcd) : [];

  return {
    compile_ok: true,
    sim_ok: simOk,
    assertions_passed: simOk && !hasFailureLine(stdout),
    stdout,
    stderr,
    signals,
    final_state: parseFinalState(stdout),
  };
}
