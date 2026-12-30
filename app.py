from decimal import Decimal
def _json_safe(v):
    if isinstance(v, Decimal): return float(v)
    if isinstance(v, dict): return {k: _json_safe(val) for k, val in v.items()}
    if isinstance(v, list): return [_json_safe(i) for i in v]
    return v
"""FastAPI backend and AI Control Plane for AI Ops Hub.

Handles prompt routing across Anthropic (Claude) and Google (Gemini),
secret/PII redaction, SQLite telemetry logging, feedback, and executive insights.
"""

import json
import os
import re
import time
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google import genai
from pydantic import BaseModel

from telemetry import (
    estimate_cost,
    get_recent_logs,
    get_summary_stats,
    init_db,
    log_llm_call,
    record_feedback,
)

load_dotenv()

# Standard library helper to define FastAPI startup and shutdown logic in one place
from contextlib import asynccontextmanager

# Import background Kafka consumer lifecycle helpers we created in kafka_consumer.py
from kafka_consumer import start_kafka_consumer, stop_kafka_consumer


def handle_ai_ops_event(key, value, partition, offset):
    """
    Callback invoked for every message consumed from the 'ai-ops-events' Kafka topic.
    - key: The session_id used by goofy-agent as the partition key.
    - value: The deserialized JSON event dict (source, mode, session_id, user_message, status).
    - partition: Which of the 2 Aiven Kafka partitions this message came from.
    - offset: Sequential position of this message inside that partition.
    """
    # Log every consumed event so we can verify end-to-end streaming in Render logs
    # (Later you can also write this event to SQLite / PostgreSQL or emit OTel metrics here)
    print(f"[ai-ops-hub] consumed session={key} partition={partition} offset={offset} event={value}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan handler replaces deprecated @app.on_event('startup'/'shutdown').
    - Everything BEFORE `yield` runs ONCE when the server starts.
    - Everything in `finally:` runs ONCE when the server shuts down.
    """
    # Start the Kafka consumer in a background daemon thread so it does NOT block HTTP requests
    start_kafka_consumer(handle_ai_ops_event)
    try:
        # Hand control back to FastAPI so it can serve API requests normally
        yield
    finally:
        # Signal the consumer thread's stop_event and wait up to 5s for a clean exit
        stop_kafka_consumer()


app = FastAPI(title="AI Ops Hub & AI Control Plane", lifespan=lifespan)

BASE_DIR = Path(__file__).resolve().parent
MAX_PROMPT_LENGTH = 8000

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
init_db()

PROMPT_TEMPLATES = [
    {
        "id": "summarize",
        "name": "Executive Summary",
        "description": "Summarize technical text into 3 concise bullet points.",
        "prompt": "Summarize the following text into 3 concise bullet points for an executive audience:\n\n",
    },
    {
        "id": "code-review",
        "name": "Code Review",
        "description": "Review code for bugs, security issues, and readability.",
        "prompt": "Review the following code for potential bugs, security vulnerabilities, and performance improvements:\n\n",
    },
    {
        "id": "incident-triage",
        "name": "Incident Triage",
        "description": "Analyze error logs and suggest root cause & next steps.",
        "prompt": "Analyze the following error logs, identify the likely root cause, and propose immediate mitigation steps:\n\n",
    },
]

SECRET_PATTERNS = [
    (re.compile(r"sk-ant-[A-Za-z0-9\-_]{10,}"), "[REDACTED_ANTHROPIC_KEY]"),
    (re.compile(r"sk-[A-Za-z0-9]{16,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"AIza[0-9A-Za-z\-_]{20,}"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
]


def redact_secrets(text: str) -> str:
    # Scrub API keys and PII before prompts leave the server
    """Redact common PII and API secrets before sending prompts to external LLMs."""
    sanitized = text
    for pattern, replacement in SECRET_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


class PromptRequest(BaseModel):
    provider: str
    prompt: str
    team: str = "default"
    agent_name: str = "llm-switcher"


class PromptResponse(BaseModel):
    provider: str
    model: str
    reply: str
    log_id: int | None = None
    latency_ms: int | None = None
    estimated_cost_usd: float | None = None


class TelemetryIngestRequest(BaseModel):
    team: str = "default"
    agent_name: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    status: str = "success"
    error_message: str | None = None


class FeedbackRequest(BaseModel):
    log_id: int
    feedback: str


def call_anthropic(
    prompt: str, team: str = "default", agent_name: str = "llm-switcher"
) -> PromptResponse:
    """Send prompt to Anthropic Claude and log telemetry."""
    api_key = os.getenv("ANTHROPIC_API_KEY")
    model = os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")
    if not api_key:
        raise HTTPException(status_code=500, detail="ANTHROPIC_API_KEY is not configured.")

    start = time.perf_counter()
    try:
        client = Anthropic(api_key=api_key)
        response = client.messages.create(
            model=model,
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )
        latency_ms = int((time.perf_counter() - start) * 1000)
        reply = "".join(
            block.text for block in response.content if getattr(block, "type", "") == "text"
        )
        input_tokens = getattr(response.usage, "input_tokens", 0) or 0
        output_tokens = getattr(response.usage, "output_tokens", 0) or 0
        log_id = log_llm_call(
            team=team,
            agent_name=agent_name,
            provider="anthropic",
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            status="success",
        )
        return PromptResponse(
            provider="anthropic",
            model=model,
            reply=reply,
            log_id=log_id,
            latency_ms=latency_ms,
            estimated_cost_usd=estimate_cost(model, input_tokens, output_tokens),
        )
    except HTTPException:
        raise
    except Exception as exc:
        latency_ms = int((time.perf_counter() - start) * 1000)
        log_llm_call(
            team=team,
            agent_name=agent_name,
            provider="anthropic",
            model=model,
            input_tokens=0,
            output_tokens=0,
            latency_ms=latency_ms,
            status="error",
            error_message=str(exc),
        )
        raise HTTPException(status_code=502, detail=f"Anthropic error: {exc}") from exc


def call_gemini(
    prompt: str, team: str = "default", agent_name: str = "llm-switcher"
) -> PromptResponse:
    """Send prompt to Google Gemini and log telemetry."""
    api_key = os.getenv("GEMINI_API_KEY")
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    if not api_key:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY is not configured.")

    start = time.perf_counter()
    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(model=model, contents=prompt)
        latency_ms = int((time.perf_counter() - start) * 1000)
        reply = response.text or ""
        usage = getattr(response, "usage_metadata", None)
        input_tokens = getattr(usage, "prompt_token_count", 0) or 0
        output_tokens = getattr(usage, "candidates_token_count", 0) or 0
        log_id = log_llm_call(
            team=team,
            agent_name=agent_name,
            provider="gemini",
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            status="success",
        )
        return PromptResponse(
            provider="gemini",
            model=model,
            reply=reply,
            log_id=log_id,
            latency_ms=latency_ms,
            estimated_cost_usd=estimate_cost(model, input_tokens, output_tokens),
        )
    except HTTPException:
        raise
    except Exception as exc:
        latency_ms = int((time.perf_counter() - start) * 1000)
        log_llm_call(
            team=team,
            agent_name=agent_name,
            provider="gemini",
            model=model,
            input_tokens=0,
            output_tokens=0,
            latency_ms=latency_ms,
            status="error",
            error_message=str(exc),
        )
        raise HTTPException(status_code=502, detail=f"Gemini error: {exc}") from exc


@app.get("/")
def serve_home():
    """Serve the main LLM Switcher web UI."""
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/dashboard")
def serve_dashboard():
    """Serve the Org AI Observability & FinOps Dashboard."""
    return FileResponse(BASE_DIR / "static" / "dashboard.html")


@app.get("/templates")
def list_templates():
    """Return reusable prompt templates."""
    return {"templates": PROMPT_TEMPLATES}


@app.post("/ask", response_model=PromptResponse)
def ask_llm(payload: PromptRequest):
    """Route prompt through guardrails, provider selection / auto-fallback, and telemetry."""
    user_prompt = payload.prompt.strip()
    if not user_prompt:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")
    if len(user_prompt) > MAX_PROMPT_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"Prompt exceeds maximum length of {MAX_PROMPT_LENGTH} characters.",
        )

    safe_prompt = redact_secrets(user_prompt)
    provider = payload.provider.strip().lower()

    if provider == "anthropic":
        return call_anthropic(safe_prompt, team=payload.team, agent_name=payload.agent_name)
    if provider == "gemini":
        return call_gemini(safe_prompt, team=payload.team, agent_name=payload.agent_name)
    if provider == "auto":
        # Prefer Gemini first, then fall back to Anthropic on HTTP errors
        try:
            return call_gemini(safe_prompt, team=payload.team, agent_name=payload.agent_name)
        except HTTPException:
            return call_anthropic(safe_prompt, team=payload.team, agent_name=payload.agent_name)

    raise HTTPException(
        status_code=400,
        detail="Unsupported provider. Use 'gemini', 'anthropic', or 'auto'.",
    )


@app.post("/telemetry")
def ingest_telemetry(payload: TelemetryIngestRequest):
    """Ingest telemetry from external AI agents."""
    log_id = log_llm_call(
        team=payload.team,
        agent_name=payload.agent_name,
        provider=payload.provider,
        model=payload.model,
        input_tokens=payload.input_tokens,
        output_tokens=payload.output_tokens,
        latency_ms=payload.latency_ms,
        status=payload.status,
        error_message=payload.error_message,
    )
    return {"status": "logged", "id": log_id}


@app.post("/feedback")
def submit_feedback(payload: FeedbackRequest):
    """Record thumbs up/down feedback for a logged LLM call."""
    if payload.feedback not in ("up", "down"):
        raise HTTPException(status_code=400, detail="Feedback must be 'up' or 'down'.")
    updated = record_feedback(payload.log_id, payload.feedback)
    if not updated:
        raise HTTPException(status_code=404, detail="Log ID not found.")
    return {"status": "ok", "log_id": payload.log_id, "feedback": payload.feedback}


@app.get("/stats")
def get_stats():
    """Return aggregated usage, cost, latency, error, and feedback statistics."""
    return get_summary_stats()


@app.get("/logs")
def get_logs(limit: int = 25):
    """Return recent LLM telemetry logs."""
    return {"logs": get_recent_logs(limit=limit)}

'''
@app.post("/dashboard/insights")
def dashboard_insights():
    """Send aggregated /stats JSON to Gemini and return an executive summary."""
    if not gemini_client:
        raise HTTPException(
            status_code=400,
            detail="GEMINI_API_KEY is missing. Add it to your .env file to generate insights.",
        )

    stats = get_summary_stats()  # Aggregate tokens, cost, latency, and errors
    totals = stats.get("totals", {})
    if not totals or totals.get("total_calls", 0) == 0:
        return {
            "provider": "gemini",
            "model": GEMINI_MODEL,
            "insights": "No LLM calls have been logged yet. Send a few prompts first, then generate insights.",
        }

    prompt = (
        "You are an AI FinOps & Observability Analyst. "
        """Analyze the following aggregated LLM telemetry JSON and return ONLY:
1. A concise **3-bullet Executive Summary** (usage, latency/reliability, spend).
2. **Cost-Saving Recommendations** (2-3 actionable bullets, e.g., model downshifting, retry/error fixes).

"""
        f"""Telemetry JSON:
{json.dumps(_json_safe(stats), indent=2)}"""
    )

    try:
        response = gemini_client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
        )
        return {
            "provider": "gemini",
            "model": GEMINI_MODEL,
            "insights": response.text or "No insights returned.",
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to generate insights: {exc}")
'''


@app.post("/dashboard/insights")
def dashboard_insights():
    """Send aggregated /stats JSON to Gemini and return an executive summary."""
    try:
        api_key = os.getenv("GEMINI_API_KEY")
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        if not api_key:
            raise HTTPException(
                status_code=400,
                detail="GEMINI_API_KEY is missing. Add it to your .env file to generate insights.",
            )

        stats = get_summary_stats()
        totals = stats.get("totals", {})
        if not totals or totals.get("total_calls", 0) == 0:
            return {
                "provider": "gemini",
                "model": model,
                "insights": "No LLM calls have been logged yet. Send a few prompts first, then generate insights.",
            }

        prompt = (
            "You are an AI FinOps & Observability Analyst. "
            """Analyze the following aggregated LLM telemetry JSON and return ONLY:
1. A concise **3-bullet Executive Summary** (usage, latency/reliability, spend).
2. **Cost-Saving Recommendations** (2-3 actionable bullets, e.g., model downshifting, retry/error fixes).

"""
            f"""Telemetry JSON:
{json.dumps(_json_safe(stats), indent=2)}"""
        )

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents=prompt,
        )
        return {
            "provider": "gemini",
            "model": model,
            "insights": response.text or "No insights returned.",
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to generate insights: {exc}")


# --- Multi-Org Auth & OpenTelemetry (OTLP) Binding ---
def _load_tenant_keys() -> dict[str, str]:
    """Parse TENANT_API_KEYS env var ('key1:team1,key2:team2') into a lookup dict."""
    raw = os.getenv("TENANT_API_KEYS", "")
    mapping: dict[str, str] = {}
    for pair in raw.split(","):
        if ":" in pair:
            key, team = pair.split(":", 1)
            mapping[key.strip()] = team.strip()
    return mapping


def verify_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> str:
    """Validate X-API-Key header and return the mapped team name.

    If TENANT_API_KEYS is not configured, falls back to 'default' for local testing.
    """
    keys = _load_tenant_keys()
    if not keys:
        return "default"
    if not x_api_key or x_api_key not in keys:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header.")
    return keys[x_api_key]


def _otlp_attrs(items: list[dict]) -> dict[str, object]:
    """Flatten OTLP key/value attribute arrays into a plain Python dict."""
    out: dict[str, object] = {}
    for item in items or []:
        k = item.get("key")
        v = item.get("value", {})
        if not k or not isinstance(v, dict):
            continue
        if "stringValue" in v:
            out[k] = v["stringValue"]
        elif "intValue" in v:
            out[k] = int(v["intValue"])
        elif "doubleValue" in v:
            out[k] = float(v["doubleValue"])
        elif "boolValue" in v:
            out[k] = bool(v["boolValue"])
    return out


@app.post("/v1/traces")
def receive_otlp_traces(payload: dict, team: str = Depends(verify_api_key)):
    """Receive standard OTLP/HTTP JSON trace payloads and log them to telemetry.db.

    External agents (Docker/K8s/Python/Java/Node) bind via:
      OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:8000
      OTEL_EXPORTER_OTLP_HEADERS=x-api-key=key-goofy
    """
    ingested = 0
    for rs in payload.get("resourceSpans", []):
        res_attrs = _otlp_attrs(rs.get("resource", {}).get("attributes", []))
        agent_name = str(res_attrs.get("service.name", "unknown-agent"))
        for ss in rs.get("scopeSpans", []):
            for span in ss.get("spans", []):
                attrs = _otlp_attrs(span.get("attributes", []))
                start_ns = int(span.get("startTimeUnixNano", 0))
                end_ns = int(span.get("endTimeUnixNano", 0))
                latency_ms = max(0, (end_ns - start_ns) // 1_000_000) if end_ns >= start_ns else 0

                status_code = span.get("status", {}).get("code", 0)
                is_error = status_code == 2 or str(attrs.get("status", "")).lower() == "error"

                log_llm_call(
                    team=team,
                    agent_name=agent_name,
                    provider=str(attrs.get("gen_ai.system", attrs.get("provider", "custom"))),
                    model=str(attrs.get("gen_ai.request.model", attrs.get("model", "unknown"))),
                    input_tokens=int(attrs.get("gen_ai.usage.input_tokens", 0)),
                    output_tokens=int(attrs.get("gen_ai.usage.output_tokens", 0)),
                    latency_ms=latency_ms,
                    status="error" if is_error else "success",
                    error_message=span.get("status", {}).get("message") if is_error else None,
                )
                ingested += 1
    return {"status": "ok", "team": team, "ingested_spans": ingested}
