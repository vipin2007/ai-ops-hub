# AI Ops Hub

A **FastAPI + plain HTML** web application and **AI Control Plane** that lets you switch between **Anthropic (Claude)** and **Google (Gemini)**, track LLM usage, latency, and estimated costs in SQLite, collect human feedback, and generate AI-powered executive insights.

## Project Structure

```
ai-ops-hub/
|-- app.py                  # FastAPI backend (chat routing, telemetry, stats, insights, UI serving)
|-- telemetry.py            # SQLite telemetry store, pricing table, cost & stats aggregation
|-- static/
|   |-- index.html          # Main chat UI (provider switcher + prompt/response)
|   `-- dashboard.html      # AI Control Plane dashboard (KPIs, logs, feedback, insights)
|-- requirements.txt        # Python dependencies
|-- .env.example            # Example environment variables
|-- CODE_WALKTHROUGH.md     # Detailed code walkthrough
`-- README.md               # Project documentation
```

## Setup Instructions

1. **Clone the repository**
   ```bash
   git clone https://github.com/vipin2007/ai-ops-hub.git
   cd ai-ops-hub
   ```

2. **Create a virtual environment and install dependencies**
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Configure environment variables**
   Copy `.env.example` to `.env` and add your API keys:
   ```env
   ANTHROPIC_API_KEY=your_anthropic_api_key
   GEMINI_API_KEY=your_gemini_api_key
   ```

4. **Run the application**
   ```bash
   uvicorn app:app --reload
   ```
   - Chat UI: `http://localhost:8000/`
   - Control Plane Dashboard: `http://localhost:8000/dashboard`

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/` | Serves the main chat UI (`static/index.html`). |
| `POST` | `/chat` | Sends a prompt to the selected provider (`anthropic` or `gemini`) and logs telemetry. |
| `GET` | `/dashboard` | Serves the AI Control Plane dashboard (`static/dashboard.html`). |
| `GET` | `/stats` | Returns aggregated usage, cost, latency, error rate, and feedback statistics. |
| `GET` | `/logs` | Returns recent LLM call logs (supports `?limit=25`). |
| `POST` | `/telemetry` | Ingests telemetry records from external agents or services. |
| `POST` | `/feedback` | Records user feedback (`"up"` or `"down"`) for a specific `log_id`. |
| `POST` | `/dashboard/insights` | Sends current `/stats` to Gemini to generate a 3-bullet Executive Summary and Cost-Saving Recommendations. |

## External Agent Integration

External agents and services can report LLM calls directly to the Control Plane using `POST /telemetry`:

```bash
curl -X POST http://localhost:8000/telemetry \
  -H "Content-Type: application/json" \
  -d '{
    "team": "support-ops",
    "agent_name": "ticket-triage-bot",
    "provider": "anthropic",
    "model": "claude-3-5-sonnet-latest",
    "input_tokens": 420,
    "output_tokens": 180,
    "latency_ms": 940.5,
    "status": "success",
    "error_message": null
  }'
```

## Troubleshooting

- **Missing API key errors**: Ensure `.env` exists in the project root and contains valid `ANTHROPIC_API_KEY` and `GEMINI_API_KEY` values.
- **Dashboard shows no data**: Send a prompt via `/` or post a sample event to `POST /telemetry`, then refresh `/dashboard`.
- **SQLite database issues**: Telemetry is stored locally in `telemetry.db`. If the schema becomes outdated, stop the server, remove or back up `telemetry.db`, and restart `uvicorn` so `init_db()` recreates it.
- **Insights endpoint fails**: Verify `GEMINI_API_KEY` is configured and has quota, as `/dashboard/insights` uses Gemini to summarize `/stats`.
