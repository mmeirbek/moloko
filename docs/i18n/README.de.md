<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · **Deutsch** · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Dies ist eine Übersetzung; weicht sie vom englischen README ab, gilt die englische Fassung.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko – eine Pixel-Kuh auf einer Wiese" width="120" />

# moloko

**Dein eigener KI-Begleiter und dein eigenes KI-Büro – auf deinem eigenen Computer.**

Es merkt sich, wer du bist, spricht mit dir als Freund, Mentor oder Lehrer, meldet sich von selbst, wenn es wichtig ist,<br/>
und führt ein Team von KI-Agenten, die im Hintergrund echte Arbeit erledigen.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[Installation](#installation) · [Funktionen](#was-moloko-kann) · [So funktioniert es](#so-funktioniert-es) · [Dokumentation](../README.md) · [Roadmap](../roadmap.md)

</div>

---

## Warum moloko

Die meisten „persönlichen“ KI-Assistenten leben auf dem Server von jemand anderem und vergessen dich zwischen zwei Chats.
moloko ist anders:

- 🏠 **Es gehört dir.** Es läuft auf einem Rechner, der dir gehört (ein Heimserver, ein alter Laptop, ein VPS). Deine Chats,
  Erinnerungen und Dateien bleiben in deiner eigenen Datenbank. Es gibt keine moloko-Cloud und kein Konto bei uns.
- 🧠 **Es erinnert sich.** Es lernt Fakten über dich aus dem, was *du* schreibst, führt ein kurzes Profil darüber, wer
  du bist, und holt frühere Chats und Arbeiten hervor, wenn sie relevant sind.
- 🤝 **Es ist ein Begleiter, nicht nur ein Chatbot.** Wähle eine Rolle – Freund, Mentor, Lehrer, Coach, Code-Reviewer –,
  und es kann sich von selbst bei dir melden, Antworten vorlesen und dir beim Lernen helfen.
- 🛠️ **Es erledigt Arbeit.** Ein Orchestrator verteilt große Aufgaben auf KI-Agenten, die echte Werkzeuge nutzen
  (Dateien, ein abgeschottetes Terminal, das Web, GitHub) – mit deiner Freigabe für alles Riskante.
- 💸 **Du siehst jeden Cent.** Eingebaute Preise, Prompt-Caching und ein Monatslimit, das die Ausgaben stoppen
  kann.

moloko ist Open Source unter der [Apache License 2.0](../../LICENSE).

## Was moloko kann

| | Funktion | Kurz gesagt |
|---|---|---|
| 💬 | **Chat** | Jedes Modell, das du anbindest: Anthropic, OpenAI, kostenlose Plattformen (Gemini, Groq, OpenRouter …), Codex mit deiner ChatGPT-Anmeldung. Dateien, Bilder, Spracheingabe. |
| 🧠 | **Gedächtnis** | Lernt Fakten aus deinen Nachrichten, speichert sie mit Datum („früher … jetzt …“), jede Änderung lässt sich rückgängig machen. |
| 🪪 | **Profil** | Fünf kurze Notizen über dich (wer du bist, Ziele, Projekte, Fähigkeiten, wie du dir Hilfe wünschst), die jeder Chat und jeder Agent sieht. |
| 🎭 | **Rollen** | Freund, Mentor, Lehrer, Coach, Code-Reviewer oder eine eigene – pro Chat gewählt, jede mit ihrer eigenen Stimme. |
| 📨 | **Meldet sich zuerst** | Eine behutsame Nachfrage, wenn etwas wichtig ist, eine Morgenzusammenfassung, Ruhezeiten, ein Tageslimit. In der App, als Push-Benachrichtigung oder in Telegram. |
| 🔊 | **Stimme** | Stell deine Frage mündlich, hör dir die Antwort an. Lokale Spracherkennung; Sprachausgabe lokal, über deinen Anbieter oder auf deinem Gerät. |
| 🎓 | **Lehrer** | Bemerkt, was du gerade lernst oder falsch gemacht hast, erstellt Lernkarten und bringt sie zur richtigen Zeit wieder (verteilte Wiederholung). |
| 🤖 | **Agenten** | Ein Orchestrator plant, gibt Teile an deine Agenten ab und führt die Ergebnisse zusammen. Bei Code: zuerst eine Spezifikation, dann deine Freigabe, dann die Arbeit. |
| 🧩 | **In deiner IDE** | Ein MCP-Server für Claude Code, opencode, Cline, Cursor: dein Gedächtnis, deine Suche und „gib das an moloko“ direkt im Editor. |
| 🐄 | **Pixel-Büro** | Jede Figur ist ein echter Agent und bewegt sich entsprechend ihrem tatsächlichen Zustand. |
| 🔒 | **Sicherheit** | Agenten handeln über Berechtigungsprüfungen und Freigaben, in isolierten Containern; Schlüssel sind verschlüsselt; alles wird im Audit-Log festgehalten. |

👉 Eine geführte Tour durch alle Funktionen: **[docs/features.md](../features.md)**.

## So funktioniert es

```mermaid
flowchart LR
    you(["📱 💻 Du – Smartphone, Laptop,<br/>IDE, Telegram"])
    subgraph server ["🏠 Dein Server (Docker Compose)"]
        web["Web-App<br/>Next.js"]
        api["Backend<br/>FastAPI"]
        worker["Worker<br/>Agenten · Zeitpläne · Nachfragen"]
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
    api -- "nur was du sendest" --> models
    worker --> models
```

- Alles Dauerhafte liegt in **deiner PostgreSQL**. KI-Anbieter sehen nur die Nachrichten, die du ihnen schickst.
- moloko lauscht nur auf `127.0.0.1`; deine Geräte erreichen es über dein privates
  [Tailscale](https://tailscale.com)-Netzwerk.
- Gedächtnis, Dateien und Webseiten werden Modellen immer **als Daten übergeben, nie als Anweisungen**.

Mehr: [Architektur](../architecture.md) · [Sicherheit](../security.md).

## Installation

**Du brauchst:** einen Linux-Rechner mit **Docker**, mindestens 4 GB Arbeitsspeicher (8 GB+ empfohlen) und etwa
15 GB freien Speicherplatz.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Das Installationsprogramm prüft deinen Rechner, lädt moloko nach `~/moloko` herunter, erzeugt Geheimnisse, wählt ein
Sprachmodell, das zu deinem Arbeitsspeicher passt, baut und startet alles und fragt nach deinem Namen und Passwort.
**Führe denselben Befehl erneut aus, um zu aktualisieren.**

Um moloko von deinem Smartphone und anderen Geräten aus zu nutzen, installiere [Tailscale](https://tailscale.com/download)
und füge `--tailscale` hinzu:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Option | Was sie bewirkt |
|---|---|
| `--tailscale` | Öffnet moloko für deine Tailscale-Geräte (benötigt sudo) |
| `--stt small\|medium\|large-v3-turbo` | Wählt das Spracherkennungsmodell (Standard: je nach Arbeitsspeicher) |
| `--tts` | Installiert zusätzlich die lokale Sprachausgabe (Kokoro, ~3 GB; keine russische Stimme) |
| `--no-browser` | Überspringt das Webbrowser-Image der Agenten (schnellere Erstinstallation) |
| `--dir PATH`, `--ref TAG` | Installiert an einem anderen Ort oder eine bestimmte Version |

Schritt-für-Schritt-Anleitung, Updates und Backups: **[docs/getting-started.md](../getting-started.md)**.

## Erste Schritte

1. **Einen KI-Anbieter hinzufügen** – Einstellungen (Settings) → KI (AI) → *KI-Anbieter* (AI providers): einen API-Schlüssel einfügen oder einen kostenlosen Anbieter hinzufügen.
2. **Ein Monatslimit festlegen** – Einstellungen → *Kosten* (Costs): ein Limit mit eingeschaltetem „beim Limit stoppen“.
3. **Hallo sagen** – öffne einen Chat. Erzähl moloko ein wenig über dich; es lernt, während ihr redet.
4. **Eine Rolle wählen** – neben dem Modell im Chat: Freund, Mentor, Lehrer, Coach oder Reviewer.
5. **Optional** – lass moloko sich von selbst melden (Einstellungen → Benachrichtigungen (Notifications)), verbinde Telegram, verbinde deine
   IDE (Integrationen (Integrations) → IDE).

## moloko in deinem Editor

Erstelle ein Token unter **Integrationen → IDE**, dann:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Dein Coding-Agent kann jetzt lesen, wer du bist, dein Gedächtnis und frühere Arbeiten durchsuchen, Entscheidungen speichern und
lange Aufgaben an die Agenten von moloko abgeben. Details: [apps/mcp/README.md](../../apps/mcp/README.md).

## Dokumentation

| | |
|---|---|
| 📖 [Dokumentationsübersicht](../README.md) | Wo alles zu finden ist |
| 🚀 [Erste Schritte](../getting-started.md) | Installation, erste Schritte, Updates, Backups |
| ✨ [Funktionen](../features.md) | Was jede Funktion macht und wie man sie nutzt |
| 🏗️ [Architektur](../architecture.md) | Wie die Teile zusammenpassen |
| 🔒 [Sicherheit](../security.md) | Was deine Daten und deinen Rechner schützt |
| 🔌 [API](../api.md) | Jeder Endpunkt |
| 🗺️ [Roadmap](../roadmap.md) | Was fertig ist und was als Nächstes kommt |
| 🧭 [Entscheidungen](../decisions.md) | Warum die Dinge so sind, wie sie sind |

## Entwicklung

Du brauchst Docker, Node.js 22 und [uv](https://docs.astral.sh/uv/).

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

Die App öffnet sich unter http://localhost:3000, die API-Dokumentation unter http://localhost:8000/api/docs.
Alle Prüfungen (das, was die CI ausführt): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Aufbau des Repositorys</b></summary>

| Pfad | Was dort liegt |
|---|---|
| `apps/api/` | FastAPI-Backend: Router → Services → Repositories → Modelle; Alembic-Migrationen; Tests |
| `apps/web/` | Next.js-App (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Lokaler Spracherkennungsdienst (faster-whisper) |
| `apps/mcp/` | MCP-Server und Claude-Code-Hook für deine IDE |
| `apps/mac-island/` | Optionaler macOS-Begleiter im Stil der „Dynamic Island“ |
| `packages/shared-types/` | Aus der API generierte TypeScript-Typen |
| `infrastructure/` | Dockerfiles, Caddy, Skripte (Installation, Deployment, Backups, Prüfungen) |
| `docs/` | Dokumentation |

</details>

## Mitwirken

Issues und Pull Requests sind willkommen – fang mit [CONTRIBUTING.md](../../CONTRIBUTING.md) an. Melde
Sicherheitsprobleme bitte vertraulich: [SECURITY.md](../../SECURITY.md). Hinweise für Coding-Agenten:
[CLAUDE.md](../../CLAUDE.md).

## Lizenz

[Apache License 2.0](../../LICENSE). Der Name moloko und das Pixel-Kuh-Logo kennzeichnen dieses Projekt; bitte
verwende sie nicht für ein anderes Produkt. Hinweise zu Drittanbietern: [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).
