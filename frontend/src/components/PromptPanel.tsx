"use client";

import type { TemplateInfo } from "@/types/clocked";

export type StepState = "idle" | "active" | "done" | "error";

export interface PipelineStep {
  label: string;
  state: StepState;
}

interface PromptPanelProps {
  prompt: string;
  onPromptChange: (value: string) => void;
  onGenerate: () => void;
  generating: boolean;
  templates: TemplateInfo[];
  onLoadTemplate: (template: TemplateInfo) => void;
  steps: PipelineStep[];
  canDebug: boolean;
  onDebug: () => void;
  debugging: boolean;
  error: string | null;
}

export default function PromptPanel({
  prompt,
  onPromptChange,
  onGenerate,
  generating,
  templates,
  onLoadTemplate,
  steps,
  canDebug,
  onDebug,
  debugging,
  error,
}: PromptPanelProps) {
  return (
    <aside className="panel prompt-panel">
      <div className="panel-header">
        <span className="label">PROMPT</span>
        <span className="dim">01</span>
      </div>

      <div className="panel-body">
        <textarea
          className="prompt-input"
          value={prompt}
          onChange={(event) => onPromptChange(event.target.value)}
          placeholder="Describe the chip or processor you want..."
          rows={7}
          spellCheck={false}
        />

        <button
          className="btn btn-primary"
          type="button"
          onClick={onGenerate}
          disabled={generating || debugging || prompt.trim().length < 3}
        >
          {generating ? "Generating..." : "Generate Design"}
        </button>

        {error && <div className="error-box">{error}</div>}

        <div className="section">
          <div className="label">TEMPLATES</div>
          <div className="template-list">
            {templates.map((template) => (
              <button
                key={template.name}
                type="button"
                className="btn btn-ghost"
                onClick={() => onLoadTemplate(template)}
                disabled={generating || debugging}
              >
                {template.name}
              </button>
            ))}
            {templates.length === 0 && (
              <span className="dim">No templates loaded.</span>
            )}
          </div>
        </div>

        <div className="section">
          <div className="label">PIPELINE</div>
          <ol className="steps">
            {steps.map((step) => (
              <li key={step.label} className={`step step-${step.state}`}>
                <span className="step-dot" />
                <span className="step-name">{step.label}</span>
                <span className="step-state">{step.state}</span>
              </li>
            ))}
          </ol>
        </div>

        <div className="section">
          <div className="label">DEBUG</div>
          <button
            type="button"
            className="btn btn-debug"
            onClick={onDebug}
            disabled={!canDebug || debugging || generating}
          >
            {debugging ? "Debugging..." : "Debug & Fix"}
          </button>
          <p className="hint">
            Runs the AI debugger on a failed simulation and retries up to 3
            fixes.
          </p>
        </div>
      </div>
    </aside>
  );
}
