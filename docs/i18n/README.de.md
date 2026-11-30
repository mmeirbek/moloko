<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · **Deutsch** · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Dies ist eine Übersetzung; bei Abweichungen ist die englische README-Version maßgeblich.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — eine Pixel-Kuh auf einer Wiese" width="120" />

# moloko

**Dein eigener KI-Begleiter und KI-Büro — auf deinem eigenen Computer.**

Er erinnert sich an dich, spricht mit dir als Freund, Mentor oder Lehrer, schreibt zuerst, wenn es wichtig ist, und leitet ein Team von KI-Agenten, die im Hintergrund echte Arbeit erledigen.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[Installieren](#installieren) · [Funktionen](#funktionen) · [Wie es funktioniert](#wie-es-funktioniert) · [Dokumentation](docs/README.md) · [Roadmap](docs/roadmap.md)

</div>

---

## Was moloko ist

moloko läuft auf einer Maschine, die dir gehört — Heimserver, alter Laptop oder VPS. Deine Chats, dein Speicher und deine Dateien bleiben in deiner eigenen Datenbank. Keine moloko-Cloud. Kein Konto bei uns.

| | |
|---|---|
| 🏠 | **Deins.** Läuft auf deiner Hardware. Daten in deiner PostgreSQL. |
| 🧠 | **Erinnert sich.** Lernt aus dem, was du schreibst, führt ein Profil, ruft frühere Chats ab. |
| 🤝 | **Begleiter.** Freund, Mentor, Lehrer, Coach, Code-Reviewer — meldet sich bei dir. |
| 🛠️ | **Erledigt.** Orchestrator teilt Aufgaben zwischen KI-Agenten mit echten Tools — deine Zustimmung für Riskantes. |
| 💸 | **Transparent.** Integrierte Preise, Prompt-Caching, monatliches Ausgabenlimit. |

## Funktionen

| | Funktion | Kurz gesagt |
|---|---|---|
| 💬 | **Chat** | Jedes Modell, das du verbindest: Anthropic, OpenAI, kostenlose Plattformen (Gemini, Groq, OpenRouter…), Codex mit deinem ChatGPT-Login. Dateien, Bilder, Spracheingabe. |
| 🧠 | **Speicher** | Lernt Fakten aus deinen Nachrichten, speichert sie mit Daten ("früher… jetzt…"), jede Änderung kann rückgängig gemacht werden. |
| 🪪 | **Profil** | Fünf kurze Notizen über dich (wer du bist, Ziele, Projekte, Fähigkeiten, wie du gerne geholfen wirst), die jeder Chat und jeder Agent sieht. |
| 🎭 | **Rollen** | Freund, Mentor, Lehrer, Coach, Code-Reviewer oder deine eigene — pro Chat wählbar, jede mit ihrer eigenen Stimme. |
| 📨 | **Schreibt zuerst** | Ein sanfter Check-in, wenn etwas wichtig ist, ein Morgen-Digest, Ruhezeiten, ein Tageslimit. In der App, als Push-Benachrichtigung oder in Telegram. |
| 🔊 | **Sprache** | Stelle deine Frage per Sprachinput, höre die Antwort. Lokale Spracherkennung; Sprachausgabe lokal, über deinen Anbieter oder auf deinem Gerät. |
| 🎓 | **Lehrer** | Bemerkt, was du lernst oder bei dem du Fehler machst, erstellt Lernkarten und bringt sie zum richtigen Zeitpunkt zurück (Spaced Repetition). |
| 🤖 | **Agenten** | Ein Orchestrator plant, teilt Aufgaben deinen Agenten zu und fasst die Ergebnisse zusammen. Für Code: erst eine Spezifikation, dann deine Zustimmung, dann die Arbeit. |
| 🧩 | **In deinem IDE** | Ein MCP-Server für Claude Code, opencode, Cline, Cursor: dein Speicher, Suche und "dies an moloko übergeben" direkt im Editor. |
| 🐄 | **Pixel-Büro** | Jeder Charakter ist ein echter Agent, der sich entsprechend seinem realen Zustand bewegt. |
| 🔒 | **Sicherheit** | Agenten handeln über Berechtigungsprüfungen und Zustimmungen, in isolierten Containern; Schlüssel sind verschlüsselt; alles wird audit-protokolliert. |

👉 Eine geführte Tour durch jede Funktion: **[docs/features.md](docs/features.md)**.

## Wie es funktioniert

```mermaid
flowchart LR
    you(["📱 💻 Du — Telefon, Laptop,<br/>IDE, Telegram"])
    subgraph server ["🏠 Dein Server (Docker Compose)"]
        web["Web-App<br/>Next.js"]
        api["Backend<br/>FastAPI"]
        worker["Worker<br/>Agenten · Zeitpläne · Check-ins"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Sandbox<br/>isolierte Container"]
        speech["Sprache<br/>Whisper · Kokoro"]
    end
    models(["☁️ KI-Anbieter<br/>deine Schlüssel"])

    you -- "privates Netzwerk (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "nur das, was du sendest" --> models
    worker --> models
```

- Alles Dauerhafte lebt in **deiner PostgreSQL**. KI-Anbieter sehen nur die Nachrichten, die du an sie sendest.
- moloko lauscht nur auf `127.0.0.1`; deine Geräte erreichen es über dein privates [Tailscale](https://tailscale.com)-Netzwerk.
- Speicher, Dateien und Webseiten werden den Modellen immer **als Daten, niemals als Anweisungen** gegeben.

Mehr: [Architektur](docs/architecture.md) · [Sicherheit](docs/security.md).

## Tech-Stack

| Ebene | Technologie |
|---|---|
| Backend | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| Datenbank | PostgreSQL + pgvector, Valkey (Redis-kompatibel) |
| Frontend | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| Sprache | faster-whisper (STT), Kokoro (TTS, optional) |
| Agenten | ARQ-Warteschlange, Orchestrator, isolierte Container |
| IDE-Integration | MCP-Server (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| Infrastruktur | Docker Compose, Caddy, Tailscale Serve |

## Installieren

**Du brauchst:** eine Linux-Maschine mit **Docker**, 4 GB Arbeitsspeicher oder mehr (8 GB+ empfohlen) und ca. 15 GB freien Speicherplatz.

### Installation mit einem Befehl

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Der Installer prüft deine Maschine, lädt moloko nach `~/moloko` herunter, generiert Geheimnisse, wählt ein Spracherkennungsmodell passend zu deinem Speicher, baut und startet alles und fragt nach deinem Namen und Passwort. **Führe denselben Befehl erneut aus, um zu aktualisieren.**

### Installation mit Tailscale (Telefon und andere Geräte)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Option | Was sie tut |
|---|---|
| `--tailscale` | Öffnet moloko für deine Tailscale-Geräte (benötigt sudo) |
| `--stt small\|medium\|large-v3-turbo` | Spracherkennungsmodell wählen (Standard: nach Speicher) |
| `--tts` | Zusätzlich lokale Sprachausgabe installieren (Kokoro, ~3 GB; keine russische Stimme) |
| `--no-browser` | Browser-Image der Agenten überspringen (schnellere Erstinstallation) |
| `--yes` | Keine Fragen; Besitzerkonto später selbst erstellen |
| `--dir PATH`, `--ref TAG` | An einem anderen Ort installieren oder eine bestimmte Version |

Schritt-für-Schritt-Anleitung, Updates und Backups: **[docs/getting-started.md](docs/getting-started.md)**.

## Erste Schritte

1. **KI-Anbieter hinzufügen** — Einstellungen → KI → *KI-Anbieter*: API-Schlüssel einfügen oder einen kostenlosen Anbieter hinzufügen.
2. **Monatliches Limit setzen** — Einstellungen → *Kosten*: ein Limit mit "Stop at the limit" aktiviert.
3. **Hallo sagen** — öffne einen Chat. Erzähl moloko ein bisschen über dich; es lernt während du sprichst.
4. **Rolle wählen** — neben dem Modell im Chat: Freund, Mentor, Lehrer, Coach oder Reviewer.
5. **Optional** — lass moloko zuerst schreiben (Einstellungen → Benachrichtigungen), verbinde Telegram, verbinde deine IDE (Integrationen → IDE).

## moloko in deinem Editor

Erstelle ein Token in **Integrationen → IDE**, dann:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Dein Coding-Agent kann nun lesen, wer du bist, deinen Speicher und deine vergangene Arbeit durchsuchen, Entscheidungen speichern und lange Aufgaben an molokos Agenten übergeben. Details: [apps/mcp/README.md](apps/mcp/README.md).

## Dokumentation

| | |
|---|---|
| 📖 [Dokumentationsindex](docs/README.md) | Wo alles ist |
| 🚀 [Erste Schritte](docs/getting-started.md) | Installieren, erste Schritte, Updates, Backups |
| ✨ [Funktionen](docs/features.md) | Was jede Funktion tut und wie man sie benutzt |
| 🏗️ [Architektur](docs/architecture.md) | Wie die Teile zusammenpassen |
| 🔒 [Sicherheit](docs/security.md) | Was deine Daten und deine Maschine schützt |
| 🔌 [API](docs/api.md) | Jeder Endpunkt |
| 🗺️ [Roadmap](docs/roadmap.md) | Was erledigt ist und was kommt |
| 🧭 [Entscheidungen](docs/decisions.md) | Warum die Dinge so sind, wie sie sind |

## Entwicklung

Du benötigst Docker, Node.js 22 und [uv](https://docs.astral.sh/uv/).

```bash
npm ci
infrastructure/scripts/init-env.sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
cd apps/api && cp .env.example .env   # put POSTGRES_PASSWORD from ../../.env into it
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-owner --username dev
uv run uvicorn app.main:create_app --factory --reload --port 8000
# in einem anderen Terminal, vom Repository-Stamm aus:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

Die App öffnet sich unter http://localhost:3000, die API-Dokumentation unter http://localhost:8000/api/docs.
Alle Prüfungen (was CI ausführt): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Repository-Struktur</b></summary>

| Pfad | Was dort ist |
|---|---|
| `apps/api/` | FastAPI-Backend: Router → Services → Repositories → Modelle; Alembic-Migrationen; Tests |
| `apps/web/` | Next.js-App (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Lokaler Spracherkennungsdienst (faster-whisper) |
| `apps/mcp/` | MCP-Server und Claude Code-Hook für deine IDE |
| `apps/mac-island/` | Optionaler macOS "Dynamic Island"-Begleiter |
| `packages/shared-types/` | TypeScript-Typen, die aus der API generiert werden |
| `infrastructure/` | Dockerfiles, Caddy, Skripte (Installation, Deployment, Backups, Prüfungen) |
| `docs/` | Dokumentation |

</details>

## Mitmachen

Issues und Pull Requests sind willkommen — starte mit [CONTRIBUTING.md](CONTRIBUTING.md). Sicherheitsprobleme privat melden: [SECURITY.md](SECURITY.md). Hinweise für Coding-Agenten: [CLAUDE.md](CLAUDE.md).

## Hilfe erhalten

- 📖 **Dokumentation:** [docs/README.md](docs/README.md) — vollständiger Dokumentationsindex
- 🐛 **Bugs und Ideen:** [Issue öffnen](https://github.com/mmeirbek/moloko/issues)
- 🔒 **Sicherheit:** Privat melden via [SECURITY.md](SECURITY.md)
- 💬 **Diskutieren:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## Lizenz

[Apache License 2.0](LICENSE). Der Name moloko und das Pixel-Kuh-Logo identifizieren dieses Projekt; bitte nicht für ein anderes Produkt verwenden. Drittanbieter-Hinweise: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).