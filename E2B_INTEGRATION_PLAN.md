# E2B Sandbox Integration Plan for ChatUpAI

## Goal
Enable ChatUpAI to execute Python code, calculations, data analysis, and algorithmic verification inside an isolated **E2B Code Interpreter** sandbox (`e2b-code-interpreter`), rather than relying on the LLM to predict execution results.

---

## Architecture Overview
- **Tool-based execution**: Add a LangChain tool (e.g., `run_code_in_sandbox`) to the agent built in `src/chatup/agents/build.py`.
- **Per-thread persistent lifecycle**:
  - Store `sandbox_id` per `thread_id` in an in-memory store (e.g., a thread-safe `dict[str, str]` in `src/chatup/agents/e2b_tool.py`—no DB migration needed).
  - On the first execution in a thread, call `Sandbox.create(timeout=...)` and persist the `sandbox.sandbox_id`.
  - On subsequent executions in the same thread, reconnect with `Sandbox.connect(sandbox_id)` so variables, imports, and files persist across turns.
  - If the sandbox has expired or was killed, catch the error, create a fresh sandbox, and update the stored `sandbox_id`.
  - Optionally kill the sandbox when a thread is deleted, or let E2B's idle timeout auto-terminate it.
- **Prompt guidance**: Update `_CHAT_SYSTEM_PROMPT` in `src/chatup/agents/build.py` to instruct the model to use the E2B tool whenever a user asks for:
  - Mathematical calculations, statistics, or financial formulas
  - Code execution, debugging, or verifying output of a snippet
  - Data processing / parsing / algorithmic problems

### Execution Flow

```mermaid
flowchart TD
    A["User sends coding or calculation message"] --> B["FastAPI /chat endpoint"]
    B --> C["ChatUp LangGraph Agent"]
    C --> D{"OpenAI Decision Gate: should_execute?"}
    D -- "No (not needed / unsafe)" --> E["LLM generates direct response"]
    D -- "Yes" --> F["Agent calls execute_python_code tool"]
    F --> G["Check e2b_enabled and E2B_API_KEY"]
    G -- "Missing or disabled" --> H["Return config error message to LLM"]
    G -- "Valid" --> I{"Thread has sandbox_id?"}
    I -- "Yes" --> I2["Reconnect via Sandbox.connect"]
    I2 -- "Expired or not found" --> I3["Create new Sandbox and save sandbox_id"]
    I2 -- "Connected" --> J["Run code via sandbox.run_code"]
    I -- "No" --> I3
    I3 --> J
    J --> L{"Execution succeeded?"}
    L -- "Yes" --> M["Return stdout and results to LLM"]
    L -- "No" --> N["Return stderr and traceback to LLM"]
    N --> O{"Retryable error?"}
    O -- "Yes" --> F
    O -- "No" --> P["LLM explains error to user"]
    M --> Q["LLM formats verified answer"]
    E --> R["Stream response to user + trace in LangSmith"]
    H --> R
    P --> R
    Q --> R
```

---

## Step-by-Step Implementation Plan

### 1. Dependencies (`pyproject.toml`)
- Add `e2b-code-interpreter` to `dependencies` in `pyproject.toml` and sync with `uv sync`.

### 2. Configuration (`src/chatup/config/settings.py`, `.env.example`, `.env`)
- Add E2B settings to `Settings`:
  - `e2b_api_key: str = ""`
  - `e2b_enabled: bool = True` (feature flag so it can be toggled off without code changes)
  - `e2b_timeout_seconds: int = 30` (max execution / sandbox timeout)
- Document `E2B_API_KEY`, `E2B_ENABLED`, and `E2B_TIMEOUT_SECONDS` in `.env.example`.
- Add your `E2B_API_KEY` to `.env`.

### 3. OpenAI Decision Gate (`src/chatup/agents/e2b_decision.py`)
- Add a lightweight decision step using OpenAI Structured Outputs (`ChatOpenAI(...).with_structured_output(ExecutionDecision)`) before invoking E2B:
  - Schema: `ExecutionDecision(should_execute: bool, reason: str)`
  - Evaluates whether the user's request actually requires sandboxed code execution/calculation (and is safe to run), rather than a simple conceptual/conversational reply.
  - Uses `settings.openai_api_key` and a fast model (e.g., `settings.chat_model` or `gpt-4o-mini`).
  - If `should_execute` is `False`, skip E2B and let the agent answer directly.

### 4. E2B Tool & Per-Thread Sandbox Manager (`src/chatup/agents/tools/e2b_sandbox.py` or `src/chatup/agents/e2b_tool.py`)
- Create a `@tool` function `execute_python_code(code: str) -> str` (using `thread_id` from LangGraph `RunnableConfig`):
  - Validates that `e2b_enabled` is `True` and `e2b_api_key` is configured (returns a clear message if not).
  - Looks up `sandbox_id` for the current `thread_id`:
    - If present, calls `Sandbox.connect(sandbox_id, api_key=settings.e2b_api_key)`.
    - If missing or expired, calls `Sandbox.create(api_key=settings.e2b_api_key, timeout=settings.e2b_timeout_seconds)` and saves the new `sandbox_id` for the thread.
  - Runs `sandbox.run_code(code)` (without killing the sandbox afterward so state persists across turns).
  - Formats and returns:
    - `stdout` (if any)
    - `stderr` (if any)
    - `results` (e.g., expression return values / text representations)
    - `error` (exception name, value, and traceback if execution failed)
  - Truncates excessively long output (e.g., > 8,000 chars) to protect the LLM context window.

### 5. Agent & Prompt Integration (`src/chatup/agents/build.py`)
- Register `execute_python_code` in the agent's `tools` list (when `settings.e2b_enabled` is `True`).
- Update `_CHAT_SYSTEM_PROMPT` to instruct the agent:
  - Do **not** mentally compute non-trivial math, dates, or code outputs—call `execute_python_code` to verify.
  - If `execute_python_code` returns an error, inspect the traceback, fix the code, and re-run (up to a reasonable retry limit).
  - Present the verified result clearly to the user.

### 6. Streaming & Observability
- **Streaming (`src/chatup/agents/streaming.py`)**: Confirm tool call events for `execute_python_code` stream cleanly to the frontend without breaking existing SSE/stream handling.
- **LangSmith**: Because `execute_python_code` is a LangChain `@tool`, its inputs, outputs, latency, and errors will automatically appear as child spans in LangSmith traces.

### 7. Verification & Testing
- Unit test the tool wrapper (mocking `Sandbox`) for:
  - Successful execution (`stdout` + `results`)
  - Runtime error handling (`error` + traceback)
  - Output truncation
  - Disabled / missing API key behavior
- End-to-end test via the `/chat` API with:
  - A calculation question (e.g., compound interest or matrix/prime calculation)
  - A coding/debugging question
  - Confirming the E2B tool span appears in LangSmith.

---

## Phased Execution Roadmap

- [x] **Phase 1: Dependencies & Configuration**
  - Add `e2b-code-interpreter` to `pyproject.toml` and run `uv sync`.
  - Add `e2b_api_key`, `e2b_enabled`, and `e2b_timeout_seconds` to `src/chatup/config/settings.py` and `.env.example`.
- [x] **Phase 2: Per-Thread In-Memory `sandbox_id` Store**
  - Add an in-memory `thread_id -> sandbox_id` registry (e.g., a thread-safe dictionary) so each thread reuses its active E2B sandbox without DB persistence.
- [ ] **Phase 3: OpenAI Decision Gate**
  - Create `src/chatup/agents/e2b_decision.py` with `ExecutionDecision(should_execute: bool, reason: str)` using OpenAI Structured Outputs.
- [ ] **Phase 4: E2B Sandbox Tool**
  - Create `src/chatup/agents/e2b_tool.py` with `execute_python_code(code: str)` to connect/recreate per-thread sandboxes and return formatted output.
- [ ] **Phase 5: Agent, Prompt & Streaming Integration**
  - Register the tool and decision gate in `src/chatup/agents/build.py`, update `_CHAT_SYSTEM_PROMPT`, and verify streaming in `src/chatup/agents/streaming.py`.
- [ ] **Phase 6: Verification & Testing**
  - Add unit tests (mocking `Sandbox`) and run end-to-end `/chat` tests, confirming traces in LangSmith.

---

## What I Will Need From You Before Implementation
1. **E2B API Key**: Your `E2B_API_KEY` from [e2b.dev](https://e2b.dev) added to `.env`.
2. **Confirmation on Scope**:
   - **Python only** (`e2b-code-interpreter`) vs. multi-language shell execution.
   - **Sandbox idle timeout** (e.g., 5–15 minutes) and whether deleting a thread should immediately kill its sandbox.
