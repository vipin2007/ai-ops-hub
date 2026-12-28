# Prerequisites & Installation Guide

Follow these steps **in order** to install everything needed to run **`llm-switcher-demo`** locally on Windows (PowerShell).

---

## 1. Install Git

Git is used to clone the repository.

- Download and install from: https://git-scm.com/download/win
- Verify installation in PowerShell:
```powershell
git --version
```

---

## 2. Install Python 3.10+

- Download Python (3.12 recommended) from: https://www.python.org/downloads/
- **Important:** Check **"Add python.exe to PATH"** during installation.
- Verify installation in PowerShell:
```powershell
python --version
pip --version
```

---

## 3. Get API Key(s)

You need **at least one** API key to test the app (or both to switch between providers):

- **Google Gemini (`GEMINI_API_KEY`)** — create a key in Google AI Studio: https://aistudio.google.com/
- **Anthropic Claude (`ANTHROPIC_API_KEY`)** — create a key in Anthropic Console: https://console.anthropic.com/

---

## 4. Clone the Repository & Enter the Folder

```powershell
git clone https://github.com/vipin2007/llm-switcher-demo.git
cd llm-switcher-demo
```

---

## 5. Create & Activate a Virtual Environment (Recommended)

This keeps the project's libraries isolated from your global Python.

```powershell
# 1. Create the .venv folder
python -m venv .venv

# 2. Activate it (you should see (.venv) at the start of your prompt)
.\.venv\Scripts\Activate.ps1
```

> If PowerShell blocks script execution, run this once and retry step 2:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
> ```

---

## 6. Install Python Libraries

### Option A: Install all at once (Recommended)
```powershell
pip install -r requirements.txt
```

### Option B: Install one by one (if you want to understand each package)

| Order | Package | Install Command | Purpose |
|---|---|---|---|
| 1 | **`fastapi`** | `pip install fastapi` | Web framework for `GET /`, `POST /ask`, and JSON validation |
| 2 | **`uvicorn`** | `pip install uvicorn` | Local ASGI server to run the app |
| 3 | **`python-dotenv`** | `pip install python-dotenv` | Loads API keys from `.env` into environment variables |
| 4 | **`anthropic`** | `pip install anthropic` | Official SDK for Anthropic Claude models |
| 5 | **`google-genai`** | `pip install google-genai` | Official SDK for Google Gemini models |

---

## 7. Verify Everything Is Installed

```powershell
pip list
```

Confirm you see `fastapi`, `uvicorn`, `python-dotenv`, `anthropic`, and `google-genai` in the output.

You are now ready to configure your `.env` file and run `uvicorn app:app --reload` (see [`README.md`](README.md)).
