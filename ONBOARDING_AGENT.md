# Plugging a New Agent into AI Ops Hub

Any agent (Python, Java, Spring Boot, or LangGraph) can report usage, tokens, cost, latency, and status to **AI Ops Hub** over standard **OpenTelemetry (OTLP/HTTP JSON)** — with zero SDK coupling to `ai-ops-hub`.

---

## 1. Environment Variables (Where & Why)

Set these **3 environment variables** in the new agent's runtime environment (PowerShell, `.env`, Docker, or Render):

| Variable | Example Value | Why You Need It |
| --- | --- | --- |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `http://127.0.0.1:8000` | Tells the agent's OTel exporter where **AI Ops Hub** is listening (it posts spans to `POST /v1/traces`). |
| `OTEL_EXPORTER_OTLP_HEADERS` | `x-api-key=key-goofy` | Authenticates the agent and maps every span to its **team** and **agent ownership** on the dashboard. |
| `OTEL_SERVICE_NAME` | `goofy-agent` | Identifies the service name shown in telemetry and logs. |

**PowerShell example:**
```powershell
$env:OTEL_EXPORTER_OTLP_ENDPOINT="[http://127.0.0.1:8000](http://127.0.0.1:8000)"
$env:OTEL_EXPORTER_OTLP_HEADERS="x-api-key=<your-agent-api-key>"
$env:OTEL_SERVICE_NAME="<your-agent-name>"
```

---

## 2. Span Attributes (What to Send & Why)

Attach these **OpenTelemetry semantic attributes** on the agent's LLM/chat span. **AI Ops Hub** reads them inside `POST /v1/traces` to populate the dashboard:

| Attribute | Example Value | Why You Need It |
| --- | --- | --- |
| `gen_ai.system` | `"google"`, `"anthropic"`, `"openai"` | Sets **Provider** on the dashboard. *(Missing → defaults to `"custom"`.)* |
| `gen_ai.request.model` | `"gemini-3.5-flash-lite"` | Sets **Model** and pricing lookup. *(Missing → defaults to `"unknown"`.)* |
| `gen_ai.usage.input_tokens` | `120` | Used for **Total Tokens** and input cost calculation. *(Missing → defaults to `0`.)* |
| `gen_ai.usage.output_tokens` | `327` | Used for **Total Tokens** and output cost calculation. *(Missing → defaults to `0`.)* |
| `http.status_code` | `200` | Used to record **Status** (`success` vs `error`). |

**Minimal Python snippet:**
```python
span.set_attribute("gen_ai.system", "google")
span.set_attribute("gen_ai.request.model", "gemini-3.5-flash-lite")
span.set_attribute("gen_ai.usage.input_tokens", input_tokens)
span.set_attribute("gen_ai.usage.output_tokens", output_tokens)
span.set_attribute("http.status_code", 200)
```

---

## 3. Exporter Filter (Keep 1 Prompt = 1 Row)

In your OTel exporter's `export()` method, filter out internal framework/HTTP sub-spans (ASGI routing, send/receive events, etc.) so only the real LLM/chat span is sent:

```python
for span in spans:
    if span.name != "your-agent.chat":
        continue
```

**Why:** Without this filter, a single user prompt can generate 3–12 extra `custom / unknown` rows, inflating **Total Calls** and skewing **Average Latency**.

---

## 4. FastAPI / Thread-Context Gotcha (Where to Set Tokens)

If your chat endpoint is a synchronous `def` function behind an `async` middleware (like FastAPI), `trace.get_current_span()` inside the `def` handler runs in a worker thread and returns an empty/non-recording span — causing **0 tokens** and **$0.000000** cost.

**Fix:** Pass the active span via `request.state`:

```python
# In async middleware:
with tracer.start_as_current_span("your-agent.chat") as span:
    request.state.otel_span = span
    response = await call_next(request)

# In sync def endpoint:
_span = getattr(request.state, "otel_span", None)
if _span and _span.is_recording():
    _span.set_attribute("gen_ai.usage.input_tokens", input_tokens)
    _span.set_attribute("gen_ai.usage.output_tokens", output_tokens)
```

---

## 5. Quick Verification Checklist

1. Start **AI Ops Hub** (`uvicorn app:app --reload --port 8000`).
2. Start your agent with the 3 `OTEL_*` environment variables set.
3. Send **1 prompt** to your agent and wait **~5 seconds** for the span batch to flush.
4. Refresh `http://127.0.0.1:8000/dashboard` and confirm:
   - **1 new row** (no `custom / unknown` spam)
   - Correct **Team**, **Agent**, **Provider / Model**
   - Non-zero **Tokens** and **Cost (USD)**
   - Valid local **Timestamp**