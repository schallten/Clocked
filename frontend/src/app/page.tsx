"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import CodePanel, { type FileKey } from "@/components/CodePanel";
import PromptPanel, {
  type PipelineStep,
  type StepState,
} from "@/components/PromptPanel";
import SimPanel from "@/components/SimPanel";
import {
  debugProject,
  fetchTemplates,
  generateProject,
} from "@/lib/api";
import { runSimulation, type SimEngine } from "@/sim";
import type {
  BlockSpec,
  ProjectBundle,
  SimulationReport,
  TemplateInfo,
} from "@/types/clocked";

const TEMPLATE_PROMPTS: Record<string, string> = {
  led_blinker:
    "Make an LED blink every clock divider period. Use a parameter CLK_DIV = 4.",
  counter_alu:
    "Build a 4-bit cycle counter plus a 4-bit adder/subtractor ALU with an add/sub select input and a zero flag.",
  cpu_8bit_fib:
    "Design a simple 8-bit processor with registers, memory and conditional jumps. Write assembly firmware that computes Fibonacci numbers and stores F(10) = 55 at memory address 0x80.",
};

function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  return String(error);
}

function isPassed(report: SimulationReport | null): boolean {
  return Boolean(
    report && report.compile_ok && report.sim_ok && report.assertions_passed,
  );
}

export default function HomePage() {
  const [prompt, setPrompt] = useState<string>(
    TEMPLATE_PROMPTS.led_blinker,
  );
  const [bundle, setBundle] = useState<ProjectBundle | null>(null);
  const [templates, setTemplates] = useState<TemplateInfo[]>([]);
  const [activeFile, setActiveFile] = useState<FileKey>("design.v");

  const [generating, setGenerating] = useState(false);
  const [generationError, setGenerationError] = useState<string | null>(null);
  const [simulating, setSimulating] = useState(false);
  const [simulationError, setSimulationError] = useState<string | null>(null);
  const [debugging, setDebugging] = useState(false);

  const [report, setReport] = useState<SimulationReport | null>(null);
  const [simEngine, setSimEngine] = useState<SimEngine | null>(null);
  const [timePs, setTimePs] = useState(0);
  const [selectedBlockId, setSelectedBlockId] = useState<string | null>(null);
  const [selectedSignal, setSelectedSignal] = useState<string | null>(null);
  const [highlightText, setHighlightText] = useState<string | null>(null);
  const [highlightTick, setHighlightTick] = useState(0);

  const [debugHistory, setDebugHistory] = useState<string[]>([]);
  const [debugExplanation, setDebugExplanation] = useState<string>("");

  useEffect(() => {
    let cancelled = false;
    fetchTemplates()
      .then((list) => {
        if (!cancelled) setTemplates(list);
      })
      .catch(() => {
        if (!cancelled) setTemplates([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const resetRunState = useCallback(() => {
    setReport(null);
    setSimEngine(null);
    setTimePs(0);
    setSelectedBlockId(null);
    setSelectedSignal(null);
    setHighlightText(null);
    setDebugHistory([]);
    setDebugExplanation("");
  }, []);

  async function handleGenerate(): Promise<void> {
    setGenerating(true);
    setGenerationError(null);
    setSimulationError(null);
    try {
      const result = await generateProject(prompt);
      setBundle(result);
      resetRunState();
      setActiveFile("design.v");
    } catch (error) {
      setGenerationError(errorMessage(error));
    } finally {
      setGenerating(false);
    }
  }

  async function handleSimulate(): Promise<void> {
    if (!bundle) return;
    setSimulating(true);
    setSimulationError(null);
    try {
      const result = await runSimulation({
        verilog: bundle.verilog,
        testbench: bundle.testbench,
        assembly: bundle.assembly,
        memHex: bundle.mem_hex,
      });
      setReport(result.report);
      setSimEngine(result.engine);
      setTimePs(0);
      setSelectedBlockId(null);
      setSelectedSignal(null);
      setDebugHistory([]);
      setDebugExplanation("");
    } catch (error) {
      setSimulationError(errorMessage(error));
    } finally {
      setSimulating(false);
    }
  }

  async function handleDebug(): Promise<void> {
    if (!bundle || !report) return;
    setDebugging(true);
    setGenerationError(null);
    setSimulationError(null);
    try {
      const result = await debugProject({
        verilog: bundle.verilog,
        testbench: bundle.testbench,
        assembly: bundle.assembly,
        mem_hex: bundle.mem_hex,
        report,
        prompt,
        spec: bundle.spec,
        auto_fix: true,
        max_fixes: 3,
      });
      setBundle({
        spec: bundle.spec,
        verilog: result.verilog,
        assembly: result.assembly,
        mem_hex: result.mem_hex,
        testbench: result.testbench,
      });
      setReport(result.report);
      setSimEngine("backend");
      setDebugHistory((history) => [...history, ...result.history]);
      setDebugExplanation(result.explanation);
      setTimePs(0);
      setSelectedBlockId(null);
      setSelectedSignal(null);
      if (result.patch) {
        setActiveFile(result.patch.target_file);
        setHighlightText(null);
      }
    } catch (error) {
      setGenerationError(errorMessage(error));
    } finally {
      setDebugging(false);
    }
  }

  function handleLoadTemplate(template: TemplateInfo): void {
    setBundle({
      spec: template.spec,
      verilog: template.verilog,
      assembly: template.assembly,
      mem_hex: template.mem_hex,
      testbench: template.testbench,
    });
    setPrompt(
      TEMPLATE_PROMPTS[template.name] ?? `Design a ${template.name}.`,
    );
    resetRunState();
    setGenerationError(null);
    setSimulationError(null);
    setActiveFile("design.v");
  }

  function handleFileChange(file: FileKey, content: string): void {
    if (!bundle) return;
    if (file === "design.v") {
      setBundle({ ...bundle, verilog: content });
    } else if (file === "program.asm") {
      setBundle({ ...bundle, assembly: content });
    } else if (file === "tb.v") {
      setBundle({ ...bundle, testbench: content });
    }
  }

  function handleSelectBlock(
    block: BlockSpec,
    signal: string | null,
  ): void {
    setSelectedBlockId(block.id);
    setSelectedSignal(signal);
    setActiveFile("design.v");
    if (bundle) {
      const modules = Array.from(
        bundle.verilog.matchAll(/^\s*module\s+([A-Za-z_]\w*)/gm),
        (match) => match[1],
      );
      const labelLower = block.label.toLowerCase();
      const match =
        modules.find(
          (name) =>
            name === block.id ||
            name.includes(block.id) ||
            labelLower.includes(name.toLowerCase()),
        ) ?? block.id;
      setHighlightText(match);
      setHighlightTick((tick) => tick + 1);
    }
  }

  const steps = useMemo<PipelineStep[]>(() => {
    const generateState: StepState = generating
      ? "active"
      : generationError
        ? "error"
        : bundle
          ? "done"
          : "idle";
    const stepsList: PipelineStep[] = [
      "Architect",
      "RTL",
      "Firmware",
      "Testbench",
    ].map((label) => ({ label, state: generateState }));
    const simulateState: StepState = simulating
      ? "active"
      : report
        ? isPassed(report)
          ? "done"
          : "error"
        : "idle";
    stepsList.push({ label: "Simulate", state: simulateState });
    return stepsList;
  }, [generating, generationError, bundle, simulating, report]);

  const panelError = generationError ?? simulationError;

  return (
    <div className="app">
      <header className="topbar">
        <span className="brand">CLOCKED</span>
        <span className="brand-sub">LOCAL HARDWARE WORKBENCH</span>
        <span className="spacer" />
        <span className="dim">
          {bundle ? `MODULE ${bundle.spec.module_name.toUpperCase()}` : "V1"}
        </span>
      </header>

      <main className="workbench">
        <PromptPanel
          prompt={prompt}
          onPromptChange={setPrompt}
          onGenerate={handleGenerate}
          generating={generating}
          templates={templates}
          onLoadTemplate={handleLoadTemplate}
          steps={steps}
          canDebug={bundle !== null && report !== null && !isPassed(report)}
          onDebug={handleDebug}
          debugging={debugging}
          error={panelError}
        />

        <CodePanel
          bundle={bundle}
          activeFile={activeFile}
          onActiveFileChange={setActiveFile}
          onFileChange={handleFileChange}
          onSimulate={handleSimulate}
          simulating={simulating}
          highlightText={highlightText}
          highlightTick={highlightTick}
        />

        <SimPanel
          bundle={bundle}
          report={report}
          engine={simEngine}
          simulating={simulating}
          onSimulate={handleSimulate}
          debugging={debugging}
          timePs={timePs}
          onTimeChange={setTimePs}
          selectedSignal={selectedSignal}
          onSelectSignal={setSelectedSignal}
          selectedBlockId={selectedBlockId}
          onSelectBlock={handleSelectBlock}
          debugHistory={debugHistory}
          debugExplanation={debugExplanation}
        />
      </main>
    </div>
  );
}
