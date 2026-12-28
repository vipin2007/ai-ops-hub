# os: lets us read environment variables (API keys, model names) via os.getenv()
import os

# Path: gives us clean, cross-platform file paths (Windows, Mac, Linux)
from pathlib import Path

# Anthropic: the official client class from the `anthropic` SDK
from anthropic import Anthropic

# load_dotenv: reads the .env file in the project folder and puts values into os.environ
from dotenv import load_dotenv

# FastAPI: main web app class; HTTPException: lets us return clean HTTP errors (400, 500)
from fastapi import FastAPI, HTTPException

# FileResponse: lets an endpoint send back a raw file (our index.html) directly
from fastapi.responses import FileResponse

# StaticFiles: serves everything inside the /static folder under the /static URL path
from fastapi.staticfiles import StaticFiles

# genai: the official Google Gemini SDK module
from google import genai

# BaseModel: from Pydantic; automatically validates incoming/outgoing JSON shapes
from pydantic import BaseModel


# ------------------------------------------------------------------------------
# 1. ENVIRONMENT & APP SETUP
# ------------------------------------------------------------------------------
# Load variables from .env into the process environment BEFORE reading them
load_dotenv()

# Create the FastAPI application instance; title appears in auto-docs (/docs)
app = FastAPI(title="LLM Switcher Demo")

# __file__ is the path to app.py; .parent is the llm-switcher-demo/ folder itself
BASE_DIR = Path(__file__).parent

# Mount the local `static/` folder so URLs like /static/index.html are reachable
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")


# ------------------------------------------------------------------------------
# 2. LLM CLIENT INITIALIZATION (Anthropic + Gemini)
# ------------------------------------------------------------------------------
# Read Anthropic settings from .env; fall back to claude-3-5-sonnet-latest if model unset
anthropic_api_key = os.getenv("ANTHROPIC_API_KEY")
anthropic_model = os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")
# Only create the Anthropic client if a key exists so startup won't crash if it's missing
anthropic_client = Anthropic(api_key=anthropic_api_key) if anthropic_api_key else None

# Read Gemini settings from .env; fall back to gemini-2.5-flash if model unset
gemini_api_key = os.getenv("GEMINI_API_KEY")
gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
# Only create the Gemini client if GEMINI_API_KEY is configured
gemini_client = genai.Client(api_key=gemini_api_key) if gemini_api_key else None


# ------------------------------------------------------------------------------
# 3. REQUEST & RESPONSE SCHEMAS (DATA CONTRACTS)
# ------------------------------------------------------------------------------
class PromptRequest(BaseModel):
    """Defines the exact JSON structure the browser must send to POST /ask."""

    # The text question or instruction typed by the user (required)
    prompt: str

    # Which LLM provider to use: "anthropic" or "gemini" (defaults to "anthropic")
    provider: str = "anthropic"


class PromptResponse(BaseModel):
    """Defines the exact JSON structure POST /ask returns to the browser."""

    # Echoes back which provider answered ("anthropic" or "gemini")
    provider: str

    # Echoes back the exact model ID that generated the answer
    model: str

    # The plain-text answer returned by the LLM
    reply: str


# ------------------------------------------------------------------------------
# 4. PROVIDER HELPER FUNCTIONS
# ------------------------------------------------------------------------------
def call_anthropic(user_prompt: str) -> PromptResponse:
    """Sends the user prompt to Anthropic's Messages API and returns a PromptResponse."""
    # Guard: return a clear HTTP 500 error if ANTHROPIC_API_KEY wasn't set in .env
    if anthropic_client is None:
        raise HTTPException(
            status_code=500,
            detail="ANTHROPIC_API_KEY is missing. Add it to your .env file.",
        )

    try:
        # Call Anthropic's Messages API
        # - model: which Claude model generates the answer
        # - max_tokens: upper limit on reply length
        # - messages: conversation list with role="user"
        message = anthropic_client.messages.create(
            model=anthropic_model,
            max_tokens=1024,
            messages=[{"role": "user", "content": user_prompt}],
        )
        # message.content is a list of content blocks; index [0].text is the reply string
        return PromptResponse(
            provider="anthropic",
            model=anthropic_model,
            reply=message.content[0].text,
        )
    except Exception as exc:
        # Catch SDK/network/auth errors and return them cleanly instead of crashing
        raise HTTPException(status_code=500, detail=f"Anthropic error: {exc}")


def call_gemini(user_prompt: str) -> PromptResponse:
    """Sends the user prompt to Google's Gemini API and returns a PromptResponse."""
    # Guard: return a clear HTTP 500 error if GEMINI_API_KEY wasn't set in .env
    if gemini_client is None:
        raise HTTPException(
            status_code=500,
            detail="GEMINI_API_KEY is missing. Add it to your .env file.",
        )

    try:
        # Call Gemini's generate_content API
        # - model: which Gemini model generates the answer
        # - contents: the prompt text sent to the model
        response = gemini_client.models.generate_content(
            model=gemini_model,
            contents=user_prompt,
        )
        # response.text contains the generated plain-text reply (fallback if empty)
        return PromptResponse(
            provider="gemini",
            model=gemini_model,
            reply=response.text or "(Empty response from Gemini)",
        )
    except Exception as exc:
        # Catch SDK/network/auth errors and return them cleanly instead of crashing
        raise HTTPException(status_code=500, detail=f"Gemini error: {exc}")


# ------------------------------------------------------------------------------
# 5. ROUTES / ENDPOINTS
# ------------------------------------------------------------------------------
@app.get("/")
def serve_home():
    """
    Handles GET requests to the root URL ("/").
    Streams static/index.html directly so the browser renders the web UI.
    Without this route, visiting "/" would return a 404 Not Found error.
    """
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.post("/ask", response_model=PromptResponse)
def ask_llm(payload: PromptRequest):
    """
    Handles POST requests to "/ask".
    1. Trims whitespace and rejects empty prompts (HTTP 400)
    2. Normalizes the provider name to lowercase
    3. Routes to call_anthropic() or call_gemini()
    """
    user_prompt = payload.prompt.strip()
    if not user_prompt:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")

    provider = payload.provider.strip().lower()
    if provider == "anthropic":
        return call_anthropic(user_prompt)
    if provider == "gemini":
        return call_gemini(user_prompt)

    # Reject any unknown provider name with HTTP 400 Bad Request
    raise HTTPException(
        status_code=400,
        detail=f"Unsupported provider '{provider}'. Choose 'anthropic' or 'gemini'.",
    )
