# 🤖 TARS Agent

A local AI-powered assistant that controls your computer via voice or text, inspired by TARS (Interstellar) and EVA (Wall‑E). 

TARS utilizes the **LiveKit Agents** framework, **NVIDIA NIM** for high-performance LLM reasoning, and **NVIDIA Riva** for ultra-low latency Speech-to-Text and Text-to-Speech.

## ✨ Features

- **🗣️ Voice & Text Modes** – Connect via voice (STT → LLM → TTS) or use the standalone Terminal Text Chat.
- **🌐 Web UI (Next.js)** – A beautiful web-based interface built with LiveKit Agents UI and Shadcn.
- **👁️ Vision & Screen Awareness** – Screen capture and webcam access for context‑aware tasks.
- **💻 Full Computer Control** – File management, terminal commands, browser automation (Playwright), and system utilities.
- **🛡️ 3-Tier Permission System** – Built-in `PermissionManager` with `SAFE` (auto), `MODERATE` (ask `y/n`), and `BLOCKED` (denied) levels.
- **🎭 EVA‑style Terminal UI** – Expressive ASCII-art eyes show *idle, thinking, speaking, error,* and *permission* states in the terminal.
- **😂 Adjustable Humor** – Configurable humor level (0-100%) injected into the system prompt.

---

## 🚀 Installation

This project uses [`uv`](https://github.com/astral-sh/uv) for fast Python package management.

```bash
# 1. Clone the repository
git clone https://github.com/ikhwanand/tars-agent.git
cd tars-agent

# 2. Sync dependencies
uv sync
```

### Configuration

Copy the example environment file and fill in your API keys:

```bash
cp .env.example .env.local
```

Ensure `.env.local` contains:
- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`
- `NVIDIA_API_KEY` (Required for LLM and Voice)
- *(Optional)* `NVIDIA_LLM_MODEL`, `TARS_HUMOR_LEVEL`, `AUTO_APPROVE`

---

## 🎮 Usage

TARS can run in two distinct modes depending on your needs.

### 1. Web UI (Next.js Frontend)
The recommended way to interact with TARS using a beautiful web interface. You need to run both the backend agent and the frontend server.

**Terminal 1 (Backend):**
```bash
uv run src/agent.py start
```

**Terminal 2 (Frontend):**
```bash
cd frontend
npm install
npm run dev
```
*Open your browser to `http://localhost:3000` and click "Wake TARS".*

### 2. Voice Mode (LiveKit Console)
Full voice interaction directly from your terminal using your microphone. *Note: In console mode, `MODERATE` permissions are auto-approved since LiveKit owns the terminal input.*

```bash
uv run src/agent.py console
```
*To exit: Close the terminal tab.*

### 3. Text Chat Mode (Terminal UI)
Standalone text interface featuring the animated EVA Eyes and Rich Markdown rendering. Perfect for quiet environments.

```bash
uv run src/text_chat.py
```
*Commands inside chat:* `/quit`, `/history`, `/clear`, `/humor <0-100>`

---

## 🔒 Security (Permission Manager)

TARS is designed to respect your privacy and system integrity:
- **SAFE**: Listing files, reading code, searching web. *(Auto-approved)*
- **MODERATE**: Writing files, running safe terminal commands, opening browser. *(Prompts `y/n` in Text Mode)*
- **BLOCKED**: Reading `.env`, accessing `.ssh` keys, formatting drives. *(Always denied)*

## 🤝 Contributing
Contributions are welcome! Please open issues or submit pull requests.

## 📄 License
MIT License