<!-- i18n:langbar -->
**English** · [Русский](docs/i18n/README.ru.md) · [Қазақша](docs/i18n/README.kk.md) · [O‘zbekcha](docs/i18n/README.uz.md) · [Українська](docs/i18n/README.uk.md) · [简体中文](docs/i18n/README.zh-CN.md) · [日本語](docs/i18n/README.ja.md) · [한국어](docs/i18n/README.ko.md) · [Español](docs/i18n/README.es.md) · [Português (BR)](docs/i18n/README.pt-BR.md) · [Français](docs/i18n/README.fr.md) · [Deutsch](docs/i18n/README.de.md) · [Türkçe](docs/i18n/README.tr.md) · [العربية](docs/i18n/README.ar.md) · [हिन्दी](docs/i18n/README.hi.md) · [Bahasa Indonesia](docs/i18n/README.id.md)
<!-- /i18n:langbar -->

<div align="center">

<img src="apps/web/public/icons/icon-192.png" alt="moloko — a pixel cow on a meadow" width="120" />

# moloko

**Your own AI companion and AI office — on your own computer.**

It remembers you, talks to you as a friend or mentor, writes first when it matters,
and runs a team of AI agents that do real work in the background.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[Install](#install) · [Features](#features) · [How it works](#how-it-works) · [Docs](docs/README.md) · [Roadmap](docs/roadmap.md)

</div>

---

## What moloko is

moloko runs on a machine you own — a home server, old laptop, or VPS. Your chats, memory and files stay in your own database. No moloko cloud. No account with us.

| | |
|---|---|
| 🏠 | **Yours.** Runs on your hardware. Data stays in your PostgreSQL. |
| 🧠 | **Remembers.** Learns from what you write, keeps a profile, recalls past chats. |
| 🤝 | **Companion.** Friend, mentor, code reviewer — checks in on you. |
| 🛠️ | **Works.** Orchestrator splits tasks between AI agents with real tools — your approval for anything risky. |
| 💸 | **Transparent.** Built-in prices, prompt caching, monthly spending limit. |

## Features

| | Feature | In short |
|---|---|---|
| 💬 | **Chat** | Any model you connect: Anthropic, OpenAI, free platforms (Gemini, Groq, OpenRouter…), Codex with your ChatGPT sign-in, Claude Code with your Claude subscription. Files, pictures, voice input. |
| 🧠 | **Memory** | Learns facts from your messages, keeps them with dates ("used to… now…"), every change can be undone. |
| 🪪 | **Profile** | Five short notes about you (who you are, goals, projects, skills, how you like help) that every chat and agent sees. |
| 🎭 | **Roles** | Friend, mentor, code reviewer, or your own — chosen per chat, each with its own voice. |
| 📨 | **Writes first** | A gentle check-in when something matters, a morning digest, quiet hours, a daily cap. In the app, as a push notification, or in Telegram. |
| 🔊 | **Voice** | Speak your question, hear the answer. Local speech recognition; speech output locally, through your provider or on your device. |
| 🎓 | **Learning** | Moved to its own product, [moloko learn](https://github.com/mmeirbek/moloko-learn): review cards, streaks, weekly plans. |
| 🤖 | **Agents** | An Orchestrator plans, hands parts to your agents, merges the results. For code: a spec first, your approval, then the work. |
| 🧩 | **In your IDE** | An MCP server for Claude Code, opencode, Cline, Cursor: your memory, search and "hand this to moloko" right in the editor. |
| 🟢 | **Agents at a glance** | A chip at the top of every page: who is working, who waits for you, what failed — open it for the tree of tasks and parts. |
| 🔒 | **Safety** | Agents act through permission checks and approvals, in isolated containers; keys are encrypted; everything is audit-logged. |

👉 A guided tour of every feature: **[docs/features.md](docs/features.md)**.

## How it works

```mermaid
flowchart LR
    you(["📱 💻 You — phone, laptop,<br/>IDE, Telegram"])
    subgraph server ["🏠 Your server (Docker Compose)"]
        web["Web app<br/>Next.js"]
        api["Backend<br/>FastAPI"]
        worker["Worker<br/>agents · schedules · check-ins"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Sandbox<br/>isolated containers"]
        speech["Speech<br/>Whisper · Kokoro"]
    end
    models(["☁️ AI providers<br/>your keys"])

    you -- "private network (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "only what you send" --> models
    worker --> models
```

- Everything durable lives in **your PostgreSQL**. AI providers only see the messages you send them.
- moloko listens on `127.0.0.1` only; your devices reach it through your private
  [Tailscale](https://tailscale.com) network.
- Memory, files and web pages are always given to models **as data, never as instructions**.

More: [architecture](docs/architecture.md) · [security](docs/security.md).

## Tech stack

| Layer | Technology |
|---|---|
| Backend | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| Database | PostgreSQL + pgvector, Valkey (Redis-compatible) |
| Frontend | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| Speech | faster-whisper (STT), Kokoro (TTS, optional) |
| Agents | ARQ worker queue, Orchestrator, sandboxed containers |
| IDE integration | MCP server (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| Infrastructure | Docker Compose, Caddy, Tailscale Serve |

## Install

**You need:** a Linux machine with **Docker**, 4 GB of memory or more (8 GB+ recommended) and about
15 GB of free disk.

### One-command install

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

The installer checks your machine, downloads moloko to `~/moloko`, generates secrets, picks a speech
model that fits your memory, builds and starts everything, and asks for your name and password.
**Run the same command again to update.**

### Install with Tailscale (phone & other devices)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Option | What it does |
|---|---|
| `--tailscale` | Opens moloko to your Tailscale devices (needs sudo) |
| `--stt small\|medium\|large-v3-turbo` | Choose the speech-recognition model (default: by memory) |
| `--tts` | Also install local speech output (Kokoro, ~3 GB; no Russian voice) |
| `--no-browser` | Skip the agents' web browser image (faster first install) |
| `--yes` | No questions; create the owner account later yourself |
| `--dir PATH`, `--ref TAG` | Install somewhere else, or a specific version |

Step-by-step guide, updates and backups: **[docs/getting-started.md](docs/getting-started.md)**.

## First steps

1. **Add an AI provider** — Settings → AI → *AI providers*: paste an API key, or add a free provider.
2. **Set a monthly limit** — Settings → *Costs*: a limit with "stop at the limit" on.
3. **Say hello** — open a chat. Tell moloko a bit about yourself; it learns as you talk.
4. **Pick a role** — next to the model in the chat: friend, mentor or reviewer.
5. **Optional** — let moloko write first (Settings → Notifications), connect Telegram, connect your
   IDE (Integrations → IDE).

## moloko in your editor

Create a token in **Integrations → IDE**, then:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Your coding agent can now read who you are, search your memory and past work, save decisions and
hand long tasks to moloko's agents. Details: [apps/mcp/README.md](apps/mcp/README.md).

## Documentation

| | |
|---|---|
| 📖 [Documentation index](docs/README.md) | Where everything is |
| 🚀 [Getting started](docs/getting-started.md) | Install, first steps, updates, backups |
| ✨ [Features](docs/features.md) | What each feature does and how to use it |
| 🏗️ [Architecture](docs/architecture.md) | How the pieces fit together |
| 🔒 [Security](docs/security.md) | What protects your data and your machine |
| 🔌 [API](docs/api.md) | Every endpoint |
| 🗺️ [Roadmap](docs/roadmap.md) | What is done and what comes next |
| 🧭 [Decisions](docs/decisions.md) | Why things are the way they are |

## Development

You need Docker, Node.js 22 and [uv](https://docs.astral.sh/uv/).

```bash
npm ci
infrastructure/scripts/init-env.sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
cd apps/api && cp .env.example .env   # put POSTGRES_PASSWORD from ../../.env into it
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-owner --username dev
uv run uvicorn app.main:create_app --factory --reload --port 8000
# in another terminal, from the repository root:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

The app opens on http://localhost:3000, the API docs on http://localhost:8000/api/docs.
All checks (what CI runs): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Repository layout</b></summary>

| Path | What is there |
|---|---|
| `apps/api/` | FastAPI backend: routers → services → repositories → models; Alembic migrations; tests |
| `apps/web/` | Next.js app (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Local speech recognition service (faster-whisper) |
| `apps/mcp/` | MCP server and Claude Code hook for your IDE |
| `apps/mac-island/` | Optional macOS "Dynamic Island" companion |
| `packages/shared-types/` | TypeScript types generated from the API |
| `infrastructure/` | Dockerfiles, Caddy, scripts (install, deploy, backups, checks) |
| `docs/` | Documentation |

</details>

## Contributing

Issues and pull requests are welcome — start with [CONTRIBUTING.md](CONTRIBUTING.md). Report
security problems privately: [SECURITY.md](SECURITY.md). Notes for coding agents:
[AGENTS.md](AGENTS.md).

## Getting help

- 📖 **Docs:** [docs/README.md](docs/README.md) — full documentation index
- 🐛 **Bugs & ideas:** [Open an issue](https://github.com/mmeirbek/moloko/issues)
- 🔒 **Security:** Report privately via [SECURITY.md](SECURITY.md)
- 💬 **Discuss:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## License

[Apache License 2.0](LICENSE). The moloko name and the pixel cow logo identify this project; please
don't use them for a different product. Third-party notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).