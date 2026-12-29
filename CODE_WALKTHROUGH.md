# Code Walkthrough: AI Ops Hub

A step-by-step guide explaining how **`ai-ops-hub`** works end to end.

## Project Structure
- `app.py` - FastAPI backend (serves UI + routes prompts to Anthropic/Gemini)
- `requirements.txt` - Python dependencies
- `.env.example` - Template for API keys and model names (copy to `.env`)
- `static/index.html` - Single-page frontend (HTML + CSS + JavaScript)

## End-to-End Request Flow
1. Browser opens `http://127.0.0.1:8000` -> `app.py` (`GET /`) serves `static/index.html`.
2. User enters prompt and clicks **Send**.
3. Frontend calls `POST /ask` with `{ "provider": "anthropic" | "gemini", "prompt": "..." }`.
4. Backend in `app.py` validates input and calls either:
   - `call_anthropic(prompt)` using `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL`
   - `call_gemini(prompt)` using `GEMINI_API_KEY` and `GEMINI_MODEL`
5. Backend returns `{ "provider", "model", "answer" }` JSON to the browser.
6. Frontend renders the response in the UI.

## Key Implementation Details
- **CORS enabled**: `CORSMiddleware` allows frontend requests cleanly.
- **Error handling**: Missing keys or upstream API errors return clear HTTP `400` or `502` responses.
- **Clean separation**: Frontend only handles UI/state; backend handles secrets and model calls.

## Next Extension Ideas
- Add request logging and token/cost telemetry per provider.
- Add conversation history and prompt templates.
- Add Docker + CI/CD for cloud deployment.

## AI Control Plane Additions

### 1. Telemetry Store & Cost Engine (`telemetry.py`)
- **SQLite Storage (`telemetry.db`)**: `init_db()` creates the `llm_logs` table storing `timestamp`, `team`, `agent_name`, `provider`, `model`, `input_tokens`, `output_tokens`, `latency_ms`, `estimated_cost_usd`, `status`, `error_message`, and `feedback`.
- **Cost Estimation**: `MODEL_PRICING_PER_1M` maps supported Anthropic and Gemini models to per-1M input/output token rates, used by `estimate_cost()`.
- **Logging & Aggregation**: `log_llm_call()` records each inference call, `record_feedback()` stores `"up"`/`"down"` ratings, `get_summary_stats()` computes totals, averages, and breakdowns by provider/team/model, and `get_recent_logs(limit)` returns recent call records.

### 2. Control Plane Routes (`app.py`)
- `POST /telemetry` (`ingest_telemetry`): Validates `TelemetryIngestRequest` and logs external agent/LLM calls into SQLite.
- `POST /feedback` (`submit_feedback`): Validates `FeedbackRequest` (`"up"` or `"down"`) and updates the corresponding `log_id`.
- `GET /stats` (`stats`): Returns aggregated telemetry metrics from `get_summary_stats()`.
- `GET /logs` (`logs`): Returns recent LLM call logs (`?limit=25` by default).
- `POST /dashboard/insights` (`dashboard_insights`): Sends `/stats` JSON to Gemini (`GEMINI_MODEL`) to generate a 3-bullet Executive Summary and Cost-Saving Recommendations.
- `GET /dashboard` (`serve_dashboard`): Serves `static/dashboard.html`.

### 3. Control Plane Frontend (`static/dashboard.html`)
- Fetches `/stats` and `/logs` to display KPI cards (total calls, estimated cost, average latency, error rate), provider/team breakdowns, and a recent logs table.
- Provides thumbs-up/down buttons wired to `POST /feedback` for individual log entries.
- Includes an AI Insights panel that calls `POST /dashboard/insights` to render Gemini-generated executive summaries and cost-saving recommendations.
