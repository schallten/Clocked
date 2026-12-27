# Clocked — Local v1

Describe hardware in plain English. Clocked generates a hardware spec, Verilog,
assembly firmware and a testbench through OpenRouter, simulates them with real
`iverilog` + `vvp` in local Docker, shows waves and state in the browser, and
can debug a failing run with an AI patch loop.

The LLM never simulates hardware. `iverilog` and `vvp` are the ground truth.

## Requirements

- Python 3.10+ and `uv` (or any venv tool)
- Local Docker with the `clocked-sim:local` image built (see below)
- Node.js 20+ and npm for the frontend
- An OpenRouter API key

## Setup

```bash
# 1. Environment file
cp .env.example .env
# Set LLM_API_KEY=sk-or-... in .env. Pick any model your account can use.

# 2. Python backend
uv venv .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt

# 3. Simulation sandbox image
docker build -t clocked-sim:local backend/sandbox

# 4. Frontend
cd frontend && npm install && cd ..
# If npm stalls on the registry, use: cd frontend && bun install
```

## Run

Terminal 1 — backend API on `http://localhost:8000`:

```bash
cd backend
../.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```

Terminal 2 — frontend on `http://localhost:3000`:

```bash
cd frontend
npm run dev
```

Open `http://localhost:3000`, load a template or type a prompt, press
**Generate Design**, then **Run Simulation**. If a run fails, press
**Debug & Fix** to let the AI debugger patch the code and re-run.

## Layout

- `backend/app/main.py` — FastAPI routes: `/api/generate`, `/api/simulate`,
  `/api/debug`, `/api/templates`
- `backend/app/llm_client.py` — OpenRouter client (reasoning disabled) with
  JSON retry
- `backend/app/agents/` — architect, RTL, firmware, verifier and debugger agents
- `backend/app/runner/` — Docker simulator and VCD parser
- `backend/app/assembler/isa_8bit.py` — assembler for the fixed 8-bit ISA
- `backend/sandbox/Dockerfile` — `clocked-sim:local` image (`iverilog`, `vvp`)
- `frontend/` — Next.js three-panel workbench
- `templates/` — `led_blinker`, `counter_alu`, `cpu_8bit_fib`
- `plan.md` — full build plan and data contracts

## Tests and tools

```bash
# Assemble a program by hand
PYTHONPATH=backend .venv/bin/python backend/app/assembler/isa_8bit.py templates/cpu_8bit_fib/program.asm

# Type-check the frontend
cd frontend && npx tsc --noEmit
```
