"use client";

import { useEffect, useRef } from "react";

import type { ProjectBundle } from "@/types/clocked";

export type FileKey = "spec.json" | "design.v" | "program.asm" | "tb.v";

interface CodePanelProps {
  bundle: ProjectBundle | null;
  activeFile: FileKey;
  onActiveFileChange: (file: FileKey) => void;
  onFileChange: (file: FileKey, content: string) => void;
  onSimulate: () => void;
  simulating: boolean;
  highlightText: string | null;
  highlightTick: number;
}

const TABS: FileKey[] = ["spec.json", "design.v", "program.asm", "tb.v"];

function fileContent(
  bundle: ProjectBundle | null,
  file: FileKey,
): string {
  if (!bundle) return "";
  if (file === "spec.json") return JSON.stringify(bundle.spec, null, 2);
  if (file === "design.v") return bundle.verilog;
  if (file === "program.asm") return bundle.assembly ?? "";
  return bundle.testbench;
}

export default function CodePanel({
  bundle,
  activeFile,
  onActiveFileChange,
  onFileChange,
  onSimulate,
  simulating,
  highlightText,
  highlightTick,
}: CodePanelProps) {
  const areaRef = useRef<HTMLTextAreaElement | null>(null);
  const content = fileContent(bundle, activeFile);
  const editable = activeFile !== "spec.json" && bundle !== null;

  useEffect(() => {
    if (highlightText && areaRef.current) {
      const area = areaRef.current;
      const index = area.value.indexOf(highlightText);
      if (index >= 0) {
        area.focus();
        area.setSelectionRange(index, index + highlightText.length);
      }
    }
  }, [highlightText, highlightTick, activeFile]);

  return (
    <section className="panel code-panel">
      <div className="panel-header">
        <span className="label">SOURCE</span>
        <span className="dim">
          {bundle ? bundle.spec.module_name : "02"}
        </span>
      </div>

      <div className="tabs">
        {TABS.map((tab) => (
          <button
            key={tab}
            type="button"
            className={`tab ${activeFile === tab ? "tab-active" : ""}`}
            onClick={() => onActiveFileChange(tab)}
          >
            {tab}
          </button>
        ))}
        <div className="spacer" />
        <button
          type="button"
          className="btn btn-primary btn-small"
          onClick={onSimulate}
          disabled={!bundle || simulating}
        >
          {simulating ? "Simulating..." : "Re-Simulate"}
        </button>
      </div>

      {bundle === null ? (
        <div className="empty-state">
          <p>No design yet.</p>
          <p className="dim">
            Write a prompt, press Generate Design, or load a template.
          </p>
        </div>
      ) : (
        <textarea
          key={activeFile}
          ref={areaRef}
          className="code-area"
          value={content}
          readOnly={!editable}
          spellCheck={false}
          onChange={(event) =>
            onFileChange(activeFile, event.target.value)
          }
        />
      )}
    </section>
  );
}
