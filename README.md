# NOVA – AI Voice Assistant

NOVA is a futuristic, full-stack AI voice assistant built with **Python Flask**, **Google Gemini AI**, **Neon PostgreSQL** (with local **SQLite** fallback), **Web Speech API**, and **SpeechSynthesis API**.

It is architected for seamless local macOS development as well as production serverless deployment on **Vercel**.

---

## Architecture Overview

```
                      +------------------------------------------+
                      |         Browser Client (Frontend)        |
                      |  - Web Speech API (Microphone Input)     |
                      |  - SpeechSynthesis API (Voice Output)    |
                      |  - Canvas Waveform & Reactive UI         |
                      |  - Unique Session ID (LocalStorage)      |
                      +--------------------+---------------------+
                                           |
                              HTTP / REST  |  JSON Payload
                                           v
                      +------------------------------------------+
                      |       Flask Web Application (app.py)     |
                      |  - Security Headers & CORS/CSP Guard     |
                      |  - Sliding-Window Rate Limiting          |
                      |  - Safe AST Mathematical Evaluator       |
                      |  - Task & Intent Routing Engine          |
                      +---------+--------------------+-----------+
                                |                    |
         +----------------------+                    +-----------------------+
         | Google GenAI SDK                          | psycopg 3 / sqlite3   |
         v                                           v                       v
+------------------+                       +-------------------+   +-------------------+
|  Google Gemini   |                       |  Neon PostgreSQL  |   |   Local SQLite    |
|  2.5 Flash Model |                       |  (Production DB)  |   |  (Local macOS DB) |
+------------------+                       +-------------------+   +-------------------+
```

---

## Features

- **Voice Recognition (Web Speech API)**
  - Animated microphone button with glowing pulse rings and real-time audio waveform visualizer.
  - Live speech-to-text with interim transcript preview.
  - Seamless text input alternative with keyboard shortcuts (`Enter` to submit, `Shift + Enter` for new lines).
- **Gemini AI Integration (Official Google GenAI SDK)**
  - Powered by `google-genai` SDK and the `gemini-2.5-flash` model.
  - Contextual multi-turn awareness with recent session history.
  - Graceful handling of missing keys, quota limits (HTTP 429), and network errors.
- **Voice Output (SpeechSynthesis API)**
  - Spoken responses with customizable system voices.
  - Quick mute/unmute toggle, stop-speaking button, and per-message replay buttons.
- **Built-in Smart Commands**
  - Current time & today's date (`What is the current time?`, `What is today's date?`)
  - Assistant introduction (`Introduce yourself`, `Who are you?`)
  - Programmer & tech jokes (`Tell me a joke`)
  - Safe mathematical evaluator (`Calculate 25 * 14 + 50`, `What is 15 percent of 200?`, `Calculate sqrt(144)`)
  - External links & searches with user confirmation modal:
    - `"Open Google"`, `"Open YouTube"`, `"Open Gmail"`
    - `"Search artificial intelligence on Google"`
- **Multi-User Session Isolation & Database Persistence**
  - Cryptographically secure, unguessable session IDs ensure zero cross-talk between different users.
  - Production database: **Neon PostgreSQL** via `psycopg 3` (supports connection pooling).
  - Development database: Automatic local fallback to **SQLite** (`nova_assistant.db`).
  - Clear history functionality with confirmation modal.
- **Futuristic AI Dashboard & Design**
  - Dark and light theme toggle with smooth transitions.
  - Glowing blue & purple neon ambient gradients, glassmorphism panels.
  - Fully responsive design for mobile, tablet, and desktop viewports.
  - Dynamic status indicators: **Idle**, **Listening**, **Thinking**, **Speaking**.

---

## Project Structure

```text
.
├── app.py                  # Main Flask entry point (task routing, rate limiting, Gemini AI)
├── database.py             # Dual PostgreSQL (psycopg 3) & SQLite persistence layer
├── requirements.txt        # Production & test dependencies
├── vercel.json             # Vercel serverless routing configuration
├── .env.example            # Environment variables template
├── .gitignore              # Git ignore rules (.env, .venv, *.db, .vercel)
├── test_nova.py            # Automated pytest test suite (13 comprehensive tests)
├── templates/
│   └── index.html          # Main HTML5 dashboard template
├── static/
│   ├── css/
│   │   └── style.css       # Neon themes, animations, waveform visualizer, responsive layout
│   └── js/
│       └── script.js       # Web Speech API, SpeechSynthesis, session isolation, API client
└── README.md               # Documentation and deployment manual
```

---

## 1. How to Run Locally on macOS

### Prerequisites
- macOS with **Python 3.10+** installed (`python3 --version`).
- A modern web browser with microphone support (**Google Chrome**, **Microsoft Edge**, or **Safari**).

### Step-by-Step Setup
1. **Open your terminal and navigate to the project directory:**
   ```bash
   cd "/Users/prahladkumar/Downloads/NOVA-AI-Assistant 2"
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Create your `.env` file:**
   ```bash
   cp .env.example .env
   ```

5. **Start the Flask server:**
   ```bash
   python3 app.py
   ```

6. **Open in your browser:**
   ```text
   http://127.0.0.1:5001
   ```
   *(Port `5001` is used to prevent port conflicts with macOS AirPlay Receiver on port 5000).*

---

## 2. How to Configure Google Gemini API

1. Go to [Google AI Studio](https://aistudio.google.com/apikey).
2. Sign in with your Google account.
3. Click **Create API Key** and copy your generated key.
4. Add it to your `.env` file:
   ```env
   GEMINI_API_KEY=AIzaSyYourGeneratedGeminiKeyHere
   GEMINI_MODEL=gemini-2.5-flash
   ```

---

## 3. How to Configure Neon PostgreSQL

In serverless production environments (like Vercel), local SQLite files are ephemeral. Neon provides a managed, serverless PostgreSQL database with instant autoscaling.

1. Go to [Neon Console](https://console.neon.tech/) and sign up or log in.
2. Click **Create Project**, name it (e.g. `nova-voice-assistant`), and select your preferred region.
3. Once created, copy the **Connection Details** string. It will look like:
   ```text
   postgresql://username:password@ep-sample-123456.us-east-2.aws.neon.tech/neondb?sslmode=require
   ```
4. Test it locally by adding it to `.env`:
   ```env
   DATABASE_URL=postgresql://username:password@ep-sample-123456.us-east-2.aws.neon.tech/neondb?sslmode=require
   ```
   *When `DATABASE_URL` is provided, NOVA automatically connects via `psycopg 3` and initializes the PostgreSQL tables. When left blank, NOVA automatically defaults to local SQLite.*

---

## 4. How to Upload the Project to GitHub

1. Initialize git in the project directory (if not already done):
   ```bash
   git init
   git branch -M main
   ```
2. Verify that `.gitignore` excludes your secrets:
   ```bash
   git status
   ```
   *(Ensure `.env`, `.venv`, and `*.db` are NOT tracked).*
3. Stage and commit all files:
   ```bash
   git add .
   git commit -m "Complete NOVA AI Voice Assistant for Vercel deployment"
   ```
4. Create a new repository on [GitHub](https://github.com/new).
5. Link and push to your remote repository:
   ```bash
   git remote add origin https://github.com/<your-username>/<your-repo-name>.git
   git push -u origin main
   ```

---

## 5. How to Connect GitHub to Vercel

1. Log into your [Vercel Dashboard](https://vercel.com/dashboard).
2. Click **Add New...** -> **Project**.
3. Select your Git provider (**GitHub**) and find your `NOVA-AI-Assistant` repository.
4. Click **Import**.

---

## 6. Environment Variables to Add on Vercel

In the Vercel project configuration page under **Environment Variables**, add:

| Key | Value | Description |
|---|---|---|
| `GEMINI_API_KEY` | `AIzaSy...` | Your Google Gemini API Key from Google AI Studio |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Selected Gemini Model |
| `DATABASE_URL` | `postgresql://...neon.tech/neondb?sslmode=require` | Your Neon PostgreSQL connection string |
| `FLASK_SECRET_KEY` | `(generate a random 64-char hex string)` | Flask session security key |

*Tip: You can generate a strong secret key in your terminal with:*
```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```

---

## 7. How to Deploy to Vercel

1. With the environment variables configured in Vercel, leave the **Build and Output Settings** at default (Vercel automatically detects Python via `vercel.json` and `app.py`).
2. Click **Deploy**.
3. Vercel will install dependencies from `requirements.txt` and deploy the serverless Python functions.
4. You will receive a live URL (e.g., `https://nova-voice-assistant.vercel.app`).

---

## 8. How to Test the Live Website

Once your site is live on Vercel:

1. **Verify Health Endpoint:**
   Visit `https://<your-app>.vercel.app/api/health`.
   It should return:
   ```json
   {
     "assistant": "NOVA",
     "gemini_configured": true,
     "status": "ok",
     "storage_engine": "PostgreSQL"
   }
   ```
2. **Microphone Voice Input:**
   Click the glowing microphone button. Accept browser microphone permissions. Speak: *"What is the current time?"* or *"Introduce yourself."*
3. **Speech Synthesis:**
   Ensure NOVA speaks its response aloud. Test the **Mute** button and **Stop** button.
4. **Gemini AI Conversation:**
   Ask: *"Explain photosynthesis in simple terms."* Follow up with: *"Give me 3 examples."* (Verify conversational context).
5. **Safe Math:**
   Type: `"Calculate 25 * 4 + 10"` or `"What is 15 percent of 200?"`.
6. **External Links:**
   Say: `"Open YouTube"`. Verify the external guard confirmation dialog pops up before opening a new tab.
7. **Session Isolation & History:**
   Refresh the page; previous chat messages remain displayed. Open the app in an Incognito window; notice that the incognito session starts fresh with zero messages, proving user session isolation.
8. **Clear History:**
   Click **Clear Chat History**, confirm in the modal, and verify the conversation resets.

---

## Running the Automated Test Suite

Run pytest inside your virtual environment:

```bash
./.venv/bin/pytest -v
```

All 13 tests cover:
- Route rendering and static asset integrity
- HTTP Security headers (`CSP`, `nosniff`, `DENY`)
- API health and secret key protection
- Request validation and format enforcement
- Rate limiting protection
- Built-in commands (time, date, intro, jokes)
- External link action confirmations
- Google search direct & follow-up logic
- AST safe math evaluator & injection defense
- Gemini AI SDK calling, conversational context, and error states
- User session isolation & database persistence
- Direct database persistence unit tests
- Total absence of weather APIs or remnants
