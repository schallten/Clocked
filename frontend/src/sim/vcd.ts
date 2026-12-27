// Parse Verilog VCD text into signal traces.
// This is a TypeScript port of backend/app/runner/vcd_parser.py so the browser
// produces the same `SignalTrace` data as the Docker backend.

import type { SignalTrace } from "@/types/clocked";

// Picoseconds per time unit, used with the `$timescale` header.
const TIME_UNIT_PS: Record<string, number> = {
  s: 1_000_000_000_000,
  ms: 1_000_000_000,
  us: 1_000_000,
  ns: 1_000,
  ps: 1,
  fs: 0, // Sub-picosecond times fall back to 1 tick = 1 ps.
};

const TIMESCALE_RE = /^(1|10|100)\s*(s|ms|us|ns|ps|fs)$/;

interface SignalInfo {
  name: string;
  width: number;
  changes: [number, string][];
}

/** Convert a timescale string such as `1ns` to picoseconds per tick. */
function timescaleToPs(spec: string): number {
  const compact: string = spec.replace(/\s+/g, "");
  const match: RegExpMatchArray | null = compact.match(TIMESCALE_RE);
  if (match === null) return 1;
  const multiplier: number = Number(match[1]);
  const basePs: number = TIME_UNIT_PS[match[2]];
  return basePs > 0 ? basePs * multiplier : 1;
}

/** Normalize a VCD vector token (`b1010`, `hff`, `d9`) to a binary string. */
function formatVector(token: string): string {
  const value: string = token.trim().toLowerCase();
  if (!value) return "x";
  const base: string = value[0];
  const digits: string = value.slice(1).replace(/_/g, "");
  if (base === "b") return digits || "x";
  if (base === "h" || base === "o" || base === "d") {
    const radix: number = base === "h" ? 16 : base === "o" ? 8 : 10;
    const parsed: number = parseInt(digits, radix);
    if (!digits) return "x";
    return Number.isNaN(parsed) ? digits || "x" : parsed.toString(2);
  }
  return value;
}

/** Remove `$comment ... $end` blocks so their text is never parsed. */
function stripComments(lines: string[]): string[] {
  const result: string[] = [];
  let inComment: boolean = false;
  for (const raw of lines) {
    const line: string = raw.trim();
    if (inComment) {
      if (line.includes("$end")) inComment = false;
      continue;
    }
    if (line.startsWith("$comment")) {
      if (!line.includes("$end")) inComment = true;
      continue;
    }
    result.push(raw);
  }
  return result;
}

/**
 * Parse VCD text into traces in declaration order.
 * Stops storing changes at `maxEvents` total events, like the Python parser.
 */
export function parseVcd(text: string, maxEvents: number = 200_000): SignalTrace[] {
  const byCode: Map<string, SignalInfo[]> = new Map();
  const order: SignalInfo[] = [];
  const scope: string[] = [];
  let tickPs: number = 1;
  let currentTimePs: number = 0;
  let events: number = 0;
  let inHeader: boolean = true;

  const lines: string[] = stripComments(text.split("\n"));
  let index: number = 0;

  while (index < lines.length) {
    const line: string = lines[index].trim();
    index += 1;
    if (!line) continue;

    if (line === "$enddefinitions $end") {
      inHeader = false;
      continue;
    }

    if (line.startsWith("$timescale")) {
      let spec: string = line.slice("$timescale".length).trim();
      if (spec.includes("$end")) {
        spec = spec.split("$end", 1)[0];
      } else {
        const parts: string[] = [];
        while (index < lines.length) {
          const part: string = lines[index].trim();
          index += 1;
          if (part.includes("$end")) {
            parts.push(part.split("$end", 1)[0]);
            break;
          }
          parts.push(part);
        }
        spec = parts.join(" ");
      }
      tickPs = timescaleToPs(spec);
      continue;
    }

    if (line.startsWith("$scope")) {
      const parts: string[] = line.split(/\s+/);
      if (parts.length >= 3) scope.push(parts[2]);
      continue;
    }

    if (line.startsWith("$upscope")) {
      if (scope.length > 0) scope.pop();
      continue;
    }

    if (line.startsWith("$var")) {
      const parts: string[] = line.split(/\s+/);
      // $var <type> <width> <code> <name> [...] $end
      if (parts.length >= 5) {
        const width: number = parseInt(parts[2], 10) || 1;
        const code: string = parts[3];
        const name: string = [...scope, parts[4]].join(".");
        const info: SignalInfo = { name, width, changes: [] };
        const list: SignalInfo[] = byCode.get(code) ?? [];
        list.push(info);
        byCode.set(code, list);
        order.push(info);
      }
      continue;
    }

    if (
      line.startsWith("$") &&
      !["$dumpvars", "$dumpall", "$dumpon", "$dumpoff"].includes(line)
    ) {
      // Skip $date, $version and other single-line directives.
      continue;
    }

    if (!inHeader && line.startsWith("#")) {
      currentTimePs = (parseInt(line.slice(1), 10) || 0) * tickPs;
      continue;
    }

    if (["$dumpvars", "$dumpall", "$dumpon", "$dumpoff", "$end"].includes(line)) {
      continue;
    }

    const first: string = line[0];
    if ("01xzXZ".includes(first)) {
      // Scalar change: 0<code>, 1<code>, x<code> or z<code>.
      const code: string = line.slice(1).trim();
      const value: string = first.toLowerCase();
      for (const info of byCode.get(code) ?? []) {
        if (events < maxEvents) {
          info.changes.push([currentTimePs, value]);
          events += 1;
        }
      }
      continue;
    }

    const parts: string[] = line.split(/\s+/);
    if ("bB".includes(first) && parts.length >= 2) {
      const vectorValue: string = formatVector(parts[0]);
      for (const info of byCode.get(parts[1]) ?? []) {
        if (events < maxEvents) {
          info.changes.push([currentTimePs, vectorValue]);
          events += 1;
        }
      }
      continue;
    }

    if ("rR".includes(first) && parts.length >= 2) {
      const realValue: string = parts[0].slice(1);
      for (const info of byCode.get(parts[1]) ?? []) {
        if (events < maxEvents) {
          info.changes.push([currentTimePs, realValue]);
          events += 1;
        }
      }
    }
  }

  return order.map((info) => ({
    name: info.name,
    width: info.width,
    changes: info.changes,
  }));
}
