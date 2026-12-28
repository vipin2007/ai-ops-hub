# \# LLM Switcher Demo

# 

# A minimal \*\*FastAPI + plain HTML\*\* web app that lets you switch between \*\*Anthropic (Claude)\*\* and \*\*Google (Gemini)\*\* from a dropdown, send a prompt, and view the reply.

# 

# \## Project Structure

# 

# ```text

# llm-switcher-demo/

# ├── app.py              # FastAPI backend (serves UI + routes prompts to Anthropic/Gemini)

# ├── static/

# │   └── index.html      # Single-page frontend (HTML, CSS, JavaScript)

# ├── requirements.txt    # Python dependencies

# ├── .env.example        # Template for API keys and model names (safe to commit)

# ├── .env                # Your local secret keys (NEVER commit to Git)

# ├── CODE\_WALKTHROUGH.md # Step-by-step code walkthrough from scratch

# └── README.md           # Setup, configuration, run guide, and lessons learned

# ```

# 

# \---

# 

# \## Prerequisites

# 

# \- \*\*Python 3.10+\*\* (tested on Python 3.12 on Windows)

# \- \*\*Git\*\*

# \- At least one API key:

# &#x20; - \*\*Google Gemini:\*\* `GEMINI\_API\_KEY` (from Google AI Studio)

# &#x20; - \*\*Anthropic Claude:\*\* `ANTHROPIC\_API\_KEY` (from Anthropic Console)

# 

# \---

# 

# \## Step-by-Step Setup (Windows / PowerShell)

# 

# \### 1. Clone the repository

# ```powershell

# git clone \[https://github.com/vipin2007/llm-switcher-demo.git](https://github.com/vipin2007/llm-switcher-demo.git)

# cd llm-switcher-demo

# ```

# 

# \### 2. Choose Virtual Environment (`.venv`) OR Global Python

# 

# \#### Option A: Virtual Environment (Recommended — keeps dependencies isolated)

# ```powershell

# \# Create the .venv folder inside the project directory

# python -m venv .venv

# 

# \# Activate it (your prompt should now start with (.venv))

# .\\.venv\\Scripts\\Activate.ps1

# 

# \# Install dependencies inside .venv

# pip install -r requirements.txt

# ```

# 

# \#### Option B: Global Python (Quick local test)

# If you skip `.venv` and install directly into your system Python:

# ```powershell

# pip install -r requirements.txt

# ```

# > \*\*Important:\*\* Whichever environment you install into (`.venv` or global), make sure you run `uvicorn` from that \*\*same\*\* environment.

# 

# \### 3. Configure `.env` (Local Secrets)

# Copy the template file to `.env`:

# ```powershell

# Copy-Item .env.example .env

# notepad .env

# ```

# 

# Add your real API key(s), save (`Ctrl + S`), and close Notepad:

# ```env

# \# --- Anthropic (Claude) ---

# ANTHROPIC\_API\_KEY=sk-ant-your-key-here

# ANTHROPIC\_MODEL=claude-3-5-sonnet-latest

# 

# \# --- Google Gemini ---

# GEMINI\_API\_KEY=AIza-your-key-here

# GEMINI\_MODEL=gemini-2.5-flash

# ```

# 

# \#### Good to know about `.env`

# \- \*\*You can start with just one key\*\* (for example, only `GEMINI\_API\_KEY`). Because `app.py` initializes each client lazily (`if api\_key else None`), the server starts cleanly without crashing even if the other key is missing.

# \- Selecting a provider whose key isn't set returns a clear error message (`...\_API\_KEY is missing. Add it to your .env file.`) instead of crashing the app.

# \- \*\*Never commit `.env` to Git\*\* — it contains your private API keys. Only commit `.env.example`.

# 

# \### 4. Start the local server

# ```powershell

# uvicorn app:app --reload

# ```

# You should see:

# ```text

# INFO:     Uvicorn running on \[http://127.0.0.1:8000](http://127.0.0.1:8000) (Press CTRL+C to quit)

# INFO:     Application startup complete.

# ```

# 

# \### 5. Test in the browser

# 1\. Open \*\*`http://127.0.0.1:8000`\*\*

# 2\. Pick \*\*Google (Gemini)\*\* or \*\*Anthropic (Claude)\*\* from the \*\*LLM\*\* dropdown \*(note: the dropdown defaults to Anthropic on page load)\*

# 3\. Enter a prompt and click \*\*Send Prompt\*\*

# 4\. Above the reply you will see: `Provider: <provider> | Model: <model>`

# 

# \---

# 

# \## Troubleshooting \& Lessons Learned

# 

# Here are the exact issues hit during setup and how to avoid them:

# 

# \### 1. `.\\.venv\\Scripts\\Activate.ps1 is not recognized`

# \- \*\*Why it happens:\*\* You tried to activate `.venv` before creating it, or you ran the command outside the `llm-switcher-demo` folder.

# \- \*\*Fix:\*\* Make sure you are inside `llm-switcher-demo` and run `python -m venv .venv` first, then run `.\\.venv\\Scripts\\Activate.ps1`. Confirm `(.venv)` appears at the start of your PowerShell prompt.

# 

# \### 2. `ModuleNotFoundError: No module named 'anthropic'` (or `'google'`)

# \- \*\*Why it happens:\*\* `uvicorn` ran using a Python environment where `requirements.txt` wasn't installed yet (for example, running global `uvicorn` without activating `.venv` or before running `pip install -r requirements.txt`).

# \- \*\*Fix:\*\* Activate your `.venv` (if using one), run `pip install -r requirements.txt`, then restart `uvicorn app:app --reload`.

# 

# \### 3. Forgot to switch the dropdown when testing only Gemini

# \- \*\*Why it happens:\*\* On page load, the dropdown defaults to \*\*Anthropic (Claude)\*\*. If only `GEMINI\_API\_KEY` is in `.env`, clicking \*\*Send Prompt\*\* immediately returns `ANTHROPIC\_API\_KEY is missing`.

# \- \*\*Fix:\*\* Select \*\*Google (Gemini)\*\* in the dropdown before sending a prompt, or add `ANTHROPIC\_API\_KEY` to `.env`.

# 

# \### 4. PowerShell truncating long multi-line pastes (`>>` prompt stuck)

# \- \*\*Why it happens:\*\* Pasting very large `@' ... '@` here-strings directly into PowerShell can get cut off before the closing `'@`, leaving the terminal stuck at `>>`.

# \- \*\*Fix:\*\* Press \*\*`Ctrl + C`\*\* to cancel, then edit files cleanly in a text editor instead (e.g., `notepad README.md` or VS Code).

# 

# \---

# 

# \## Documentation

# \- See \[`CODE\_WALKTHROUGH.md`](CODE\_WALKTHROUGH.md) for an end-to-end explanation of how `app.py` and `static/index.html` work.

