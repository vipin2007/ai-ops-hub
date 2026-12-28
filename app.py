import os
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google import genai
from pydantic import BaseModel

# Load variables from .env before reading them
load_dotenv()

app = FastAPI(title="LLM Switcher Demo")
BASE_DIR = Path(__file__).parent
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

# Initialize clients only if their API key is set
anthropic_api_key = os.getenv("ANTHROPIC_API_KEY")
anthropic_model = os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")
anthropic_client = Anthropic(api_key=anthropic_api_key) if anthropic_api_key else None

gemini_api_key = os.getenv("GEMINI_API_KEY")
gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
gemini_client = genai.Client(api_key=gemini_api_key) if gemini_api_key else None


class PromptRequest(BaseModel):
    prompt: str
    provider: str = "anthropic"


class PromptResponse(BaseModel):
    provider: str
    model: str
    reply: str


def call_anthropic(user_prompt: str) -> PromptResponse:
    if anthropic_client is None:
        raise HTTPException(
            status_code=500,
            detail="ANTHROPIC_API_KEY is missing. Add it to your .env file.",
        )
    try:
        message = anthropic_client.messages.create(
            model=anthropic_model,
            max_tokens=1024,
            messages=[{"role": "user", "content": user_prompt}],
        )
        return PromptResponse(
            provider="anthropic",
            model=anthropic_model,
            reply=message.content[0].text,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Anthropic error: {exc}")


def call_gemini(user_prompt: str) -> PromptResponse:
    if gemini_client is None:
        raise HTTPException(
            status_code=500,
            detail="GEMINI_API_KEY is missing. Add it to your .env file.",
        )
    try:
        response = gemini_client.models.generate_content(
            model=gemini_model,
            contents=user_prompt,
        )
        return PromptResponse(
            provider="gemini",
            model=gemini_model,
            reply=response.text or "(Empty response from Gemini)",
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Gemini error: {exc}")


@app.get("/")
def serve_home():
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.post("/ask", response_model=PromptResponse)
def ask_llm(payload: PromptRequest):
    user_prompt = payload.prompt.strip()
    if not user_prompt:
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")

    provider = payload.provider.strip().lower()
    if provider == "anthropic":
        return call_anthropic(user_prompt)
    if provider == "gemini":
        return call_gemini(user_prompt)

    raise HTTPException(
        status_code=400,
        detail=f"Unsupported provider '{provider}'. Choose 'anthropic' or 'gemini'.",
    )
