<!-- i18n:langbar -->
**English** · [Русский](docs/i18n/README.ru.md) · [Қазақша](docs/i18n/README.kk.md) · [O‘zbekcha](docs/i18n/README.uz.md) · [Українська](docs/i18n/README.uk.md) · [简体中文](docs/i18n/README.zh-CN.md) · [日本語](docs/i18n/README.ja.md) · [한국어](docs/i18n/README.ko.md) · [Español](docs/i18n/README.es.md) · [Português (BR)](docs/i18n/README.pt-BR.md) · [Français](docs/i18n/README.fr.md) · [Deutsch](docs/i18n/README.de.md) · [Türkçe](docs/i18n/README.tr.md) · [العربية](docs/i18n/README.ar.md) · [हिन्दी](docs/i18n/README.hi.md) · [Bahasa Indonesia](docs/i18n/README.id.md)
<!-- /i18n:langbar -->

# moloko

**Your own AI companion and AI office, on your own computer.** moloko chats with you, remembers
what matters to you, and runs a team of AI agents that do real work in the background: research,
code, reviews, translations. Everything runs on a machine you own; you reach it from your phone and
laptop over your private network.

moloko is open source (Apache-2.0) and self-hosted: there is no moloko cloud and no account with us.
You bring your own AI provider keys, or use free providers, and you see what every call costs.

## What it does today

- **Chat** with any model you connect: Anthropic, OpenAI, free platforms (Gemini, Groq, OpenRouter,
  and more) or Codex with your ChatGPT sign-in. Streaming, history, files and pictures, voice input.
- **Memory**: pinned facts about you, a running summary of long chats, and search across all your
  past chats, tasks and files. Memory is always passed to models as data, never as instructions.
- **Agents**: an Orchestrator splits a big task between temporary helpers; your own permanent agents
  have their own model, instructions, memory, tools and monthly budget.
- **Tools with permission checks**: files, terminal in an isolated Docker sandbox, web, browser,
  GitHub and MCP servers. Risky actions wait for your approval; everything is audit-logged.
- **Pixel office**: every character is a real agent and moves according to its real state.
- **Works everywhere**: start a task on the laptop, watch it finish on the phone (installable web app,
  push notifications).
- **Costs under control**: built-in prices, prompt caching, a monthly limit that can stop spending.
- **Local speech recognition** (Whisper on your CPU): voice input without sending audio anywhere.

Coming next ([roadmap](docs/roadmap.md)): moloko learns facts about you on its own, keeps a profile
it maintains itself, takes on roles (friend, mentor, teacher, coach), writes first when it matters,
answers by voice, helps you learn with spaced repetition, and plugs into your IDE as an MCP server.

## Install

You need a Linux machine (a home server, an old laptop or a VPS) with **Docker**, 4 GB of memory or
more (8 GB+ recommended) and about 15 GB of free disk.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

The installer checks your machine, downloads moloko to `~/moloko`, generates secrets, picks a speech
model that fits your memory, builds and starts everything, and asks for your owner name and password.
Run the same command again to update.

To use moloko from your phone and other devices, install [Tailscale](https://tailscale.com/download)
and add `--tailscale`:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

Other options: `--stt small|medium|large-v3-turbo`, `--tts` (local speech output), `--no-browser`, `--dir PATH`, `--ref TAG`.
Detailed guide (Ubuntu and Manjaro, backups, access rules): [docs/deployment.md](docs/deployment.md).

After installing: open **Settings → AI providers** and add a key (or a free provider), then
**Settings → Costs** and set a monthly limit with "stop at the limit".

## Privacy and safety

- Your data stays in your PostgreSQL database on your machine. Model providers see only what you
  send to them.
- moloko listens on `127.0.0.1` only. Remote access goes through your private Tailscale network.
- Agents run commands in isolated containers with limits; API keys are encrypted and never reach the
  browser.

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
All checks (what CI runs): `infrastructure/scripts/check.sh`. Notes for coding agents: [CLAUDE.md](CLAUDE.md).

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## Documentation

[Architecture](docs/architecture.md) · [API](docs/api.md) · [Database](docs/database.md) ·
[Security](docs/security.md) · [Deployment](docs/deployment.md) · [Decisions](docs/decisions.md) ·
[Roadmap](docs/roadmap.md) · [External repositories](docs/external-repositories.md) ·
[Third-party licenses](THIRD_PARTY_NOTICES.md)

## Contributing

Issues and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Report security
problems privately: see [SECURITY.md](SECURITY.md).

## License

[Apache License 2.0](LICENSE). The moloko name and the pixel cow logo identify this project; please
don't use them for a different product.
