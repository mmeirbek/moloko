<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · **Deutsch** · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Dies ist eine Übersetzung; weicht sie vom englischen README ab, gilt die englische Fassung.*

# moloko

**Dein eigener KI-Begleiter und dein eigenes KI-Büro, auf deinem eigenen Computer.** moloko chattet mit dir,
merkt sich, was dir wichtig ist, und führt ein Team von KI-Agenten, die im Hintergrund echte Arbeit erledigen:
Recherche, Code, Reviews, Übersetzungen. Alles läuft auf einem Rechner, der dir gehört; du erreichst ihn
von Smartphone und Laptop über dein privates Netzwerk.

moloko ist Open Source (Apache-2.0) und selbst gehostet: Es gibt keine moloko-Cloud und kein Konto bei uns.
Du bringst deine eigenen Schlüssel für KI-Anbieter mit oder nutzt kostenlose Anbieter, und du siehst, was jeder
einzelne Aufruf kostet.

## Was es heute kann

- **Chat** mit jedem Modell, das du anbindest: Anthropic, OpenAI, kostenlose Plattformen (Gemini, Groq, OpenRouter
  und weitere) oder Codex mit deiner ChatGPT-Anmeldung. Streaming, Verlauf, Dateien und Bilder, Spracheingabe.
- **Gedächtnis**: angeheftete Fakten über dich, eine fortlaufende Zusammenfassung langer Chats und eine Suche über
  alle deine bisherigen Chats, Aufgaben und Dateien. Das Gedächtnis wird Modellen immer als Daten übergeben, nie als
  Anweisungen.
- **Agenten**: Ein Orchestrator teilt eine große Aufgabe auf temporäre Helfer auf; deine eigenen dauerhaften Agenten
  haben ihr eigenes Modell, ihre eigenen Anweisungen, ihr eigenes Gedächtnis, eigene Werkzeuge und ein eigenes
  Monatsbudget.
- **Werkzeuge mit Berechtigungsprüfung**: Dateien, ein Terminal in einer isolierten Docker-Sandbox, Web, Browser,
  GitHub und MCP-Server. Riskante Aktionen warten auf deine Freigabe; alles wird im Audit-Log protokolliert.
- **Pixel-Büro**: Jede Figur ist ein echter Agent und bewegt sich entsprechend ihrem tatsächlichen Zustand.
- **Funktioniert überall**: Starte eine Aufgabe auf dem Laptop und sieh auf dem Smartphone zu, wie sie fertig wird
  (installierbare Web-App, Push-Benachrichtigungen).
- **Kosten unter Kontrolle**: integrierte Preise, Prompt-Caching, ein Monatslimit, das Ausgaben stoppen kann.
- **Lokale Spracherkennung** (Whisper auf deiner CPU): Spracheingabe, ohne Audio irgendwohin zu senden.

Als Nächstes geplant ([Roadmap](../roadmap.md)): moloko lernt selbstständig Fakten über dich, pflegt ein eigenes
Profil von dir, übernimmt Rollen (Freund, Mentor, Lehrer, Coach), meldet sich von sich aus, wenn es wichtig ist,
antwortet per Sprache, hilft dir beim Lernen mit verteilter Wiederholung und lässt sich als MCP-Server in deine IDE
einbinden.

## Installation

Du brauchst einen Linux-Rechner (einen Heimserver, einen alten Laptop oder einen VPS) mit **Docker**, mindestens
4 GB Arbeitsspeicher (8 GB+ empfohlen) und etwa 15 GB freiem Speicherplatz.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Das Installationsskript prüft deinen Rechner, lädt moloko nach `~/moloko` herunter, erzeugt Secrets, wählt ein
Sprachmodell passend zu deinem Arbeitsspeicher, baut und startet alles und fragt nach deinem Besitzernamen und
Passwort. Führe denselben Befehl erneut aus, um zu aktualisieren.

Um moloko von deinem Smartphone und anderen Geräten aus zu nutzen, installiere [Tailscale](https://tailscale.com/download)
und füge `--tailscale` hinzu:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

Weitere Optionen: `--stt small|medium|large-v3-turbo`, `--no-browser`, `--dir PATH`, `--ref TAG`.
Ausführliche Anleitung (Ubuntu und Manjaro, Backups, Zugriffsregeln): [docs/deployment.md](../deployment.md).

Nach der Installation: Öffne **Einstellungen → KI-Anbieter** (Settings → AI providers) und füge einen Schlüssel
(oder einen kostenlosen Anbieter) hinzu, dann **Einstellungen → Kosten** (Settings → Costs) und lege ein Monatslimit
mit „beim Limit stoppen“ („stop at the limit“) fest.

## Datenschutz und Sicherheit

- Deine Daten bleiben in deiner PostgreSQL-Datenbank auf deinem Rechner. Modellanbieter sehen nur, was du an sie
  sendest.
- moloko lauscht nur auf `127.0.0.1`. Fernzugriff läuft über dein privates Tailscale-Netzwerk.
- Agenten führen Befehle in isolierten Containern mit Limits aus; API-Schlüssel werden verschlüsselt und gelangen
  nie in den Browser.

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
Alle Prüfungen (das, was die CI ausführt): `infrastructure/scripts/check.sh`. Hinweise für Coding-Agenten:
[CLAUDE.md](../../CLAUDE.md).

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## Dokumentation

[Architektur](../architecture.md) · [API](../api.md) · [Datenbank](../database.md) ·
[Sicherheit](../security.md) · [Deployment](../deployment.md) · [Entscheidungen](../decisions.md) ·
[Roadmap](../roadmap.md) · [Externe Repositories](../external-repositories.md) ·
[Lizenzen von Drittanbietern](../../THIRD_PARTY_NOTICES.md)

## Mitwirken

Issues und Pull Requests sind willkommen: siehe [CONTRIBUTING.md](../../CONTRIBUTING.md). Melde Sicherheitsprobleme
vertraulich: siehe [SECURITY.md](../../SECURITY.md).

## Lizenz

[Apache License 2.0](../../LICENSE). Der Name moloko und das Pixel-Kuh-Logo kennzeichnen dieses Projekt; bitte
verwende sie nicht für ein anderes Produkt.
