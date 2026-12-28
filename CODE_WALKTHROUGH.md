# Code Walkthrough: LLM Switcher Demo

A step-by-step guide explaining how **`llm-switcher-demo`** works end to end.

## Project Structure
- `app.py` — FastAPI backend (serves UI + routes prompts to Anthropic/Gemini)
- `requirements.txt` — Python dependencies
- `.env.example` — Template for API keys and model names (copy to `.env`)
- `static/index.html` — Single-page frontend (HTML + CSS + JavaScript)

## End-to-End Request Flow
1. `GET /` → `app.py: serve_home()` returns `static/index.html`.
2. `POST /ask` → `app.py: ask_llm(payload)` routes `{ "provider", "prompt" }` to `call_anthropic()` or `call_gemini()`.

## Step 1: Startup & Clients (`app.py`)
- `load_dotenv()` loads `.env` before `os.getenv()` runs.
- `BASE_DIR = Path(__file__).parent` resolves the project folder reliably.
- `anthropic_client` and `gemini_client` are initialized lazily (only if their API key exists), so the app starts cleanly even with just one key.

## Step 2: Schemas & Endpoints (`app.py`)
- `PromptRequest` — validates `{ "prompt": str, "provider": str = "anthropic" }`.
- `PromptResponse` — returns `{ "provider": str, "model": str, "reply": str }`.
- `serve_home()` (`GET /`) — streams `static/index.html` with `FileResponse`.
- `ask_llm()` (`POST /ask`) — validates non-empty prompt, normalizes `provider`, and calls `call_anthropic()` or `call_gemini()`.

## Step 3: Frontend (`static/index.html`)
- Dropdown `#provider` lets you pick `anthropic` or `gemini`.
- Clicking `#send-btn` sends `POST /ask`, disables the button while waiting, renders `data.reply` via `textContent`, or shows `data.detail` on error.
