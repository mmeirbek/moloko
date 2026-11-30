<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · **Français** · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Ceci est une traduction ; si elle diffère du README en anglais, la version anglaise prévaut.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — une vache pixelisée dans une prairie" width="120" />

# moloko

**Votre propre compagnon IA et bureau IA — sur votre propre ordinateur.**

Il se souvient de vous, parle avec vous comme un ami, un mentor ou un professeur, écrit en premier quand c'est important, et dirige une équipe d'agents IA qui effectuent un vrai travail en arrière-plan.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[Installer](#installer) · [Fonctionnalités](#fonctionnalités) · [Comment ça marche](#comment-ça-marche) · [Documentation](docs/README.md) · [Feuille de route](docs/roadmap.md)

</div>

---

## Qu'est-ce que moloko

moloko s'exécute sur une machine que vous possédez — serveur domestique, vieil ordinateur portable ou VPS. Vos discussions, votre mémoire et vos fichiers restent dans votre propre base de données. Pas de cloud moloko. Pas de compte chez nous.

| | |
|---|---|
| 🏠 | **Votre.** S'exécute sur votre matériel. Données dans votre PostgreSQL. |
| 🧠 | **Se souvient.** Apprend de ce que vous écrivez, garde un profil, se rappelle des discussions passées. |
| 🤝 | **Compagnon.** Ami, mentor, professeur, coach, réviseur de code — prend de vos nouvelles. |
| 🛠️ | **Fonctionne.** L'Orchestrateur divise les tâches entre agents IA avec de vrais outils — votre approbation pour le risqué. |
| 💸 | **Transparent.** Prix intégrés, cache de messages, limite de dépenses mensuelle. |

## Fonctionnalités

| | Fonctionnalité | En résumé |
|---|---|---|
| 💬 | **Chat** | N'importe quel modèle que vous connectez : Anthropic, OpenAI, plateformes gratuites (Gemini, Groq, OpenRouter…), Codex avec votre connexion ChatGPT. Fichiers, images, saisie vocale. |
| 🧠 | **Mémoire** | Apprend des faits à partir de vos messages, les conserve avec des dates ("avait l'habitude… maintenant…"), chaque changement peut être annulé. |
| 🪪 | **Profil** | Cinq courtes notes sur vous (qui vous êtes, objectifs, projets, compétences, comment vous aimez être aidé) que voit chaque discussion et chaque agent. |
| 🎭 | **Rôles** | Ami, mentor, professeur, coach, réviseur de code, ou le vôtre — choisi par discussion, chacun avec sa propre voix. |
| 📨 | **Écrit en premier** | Un doux check-in quand quelque chose compte, un résumé matinal, des heures de silence, une limite quotidienne. Dans l'application, comme notification push, ou sur Telegram. |
| 🔊 | **Voix** | Posez votre question à l'oral, écoutez la réponse. Reconnaissance vocale locale ; sortie vocale locale, via votre fournisseur ou sur votre appareil. |
| 🎓 | **Professeur** | Remarque ce que vous apprenez ou où vous vous trompez, crée des fiches de révision et les ramène au bon moment (répétition espacée). |
| 🤖 | **Agents** | Un Orchestrateur planifie, répartit les parties entre vos agents et fusionne les résultats. Pour le code : une spécification d'abord, votre approbation, puis le travail. |
| 🧩 | **Dans votre IDE** | Un serveur MCP pour Claude Code, opencode, Cline, Cursor : votre mémoire, recherche et "transmettre ceci à moloko" directement dans l'éditeur. |
| 🐄 | **Bureau pixelisé** | Chaque personnage est un agent réel, se déplaçant selon son état réel. |
| 🔒 | **Sécurité** | Les agents agissent via des vérifications de permissions et des approbations, dans des conteneurs isolés ; les clés sont chiffrées ; tout est journalisé dans un audit. |

👉 Une visite guidée de chaque fonctionnalité : **[docs/features.md](docs/features.md)**.

## Comment ça marche

```mermaid
flowchart LR
    you(["📱 💻 Vous — téléphone, ordinateur,<br/>IDE, Telegram"])
    subgraph server ["🏠 Votre serveur (Docker Compose)"]
        web["Application web<br/>Next.js"]
        api["Backend<br/>FastAPI"]
        worker["Travailleur<br/>agents · plannings · vérifications"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Sandbox<br/>conteneurs isolés"]
        speech["Voix<br/>Whisper · Kokoro"]
    end
    models(["☁️ Fournisseurs d'IA<br/>vos clés"])

    you -- "réseau privé (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "seulement ce que vous envoyez" --> models
    worker --> models
```

- Tout ce qui est durable vit dans **votre PostgreSQL**. Les fournisseurs d'IA ne voient que les messages que vous leur envoyez.
- moloko n'écoute que sur `127.0.0.1` ; vos appareils l'atteignent via votre réseau privé [Tailscale](https://tailscale.com).
- La mémoire, les fichiers et les pages web sont toujours donnés aux modèles **comme des données, jamais comme des instructions**.

Plus : [architecture](docs/architecture.md) · [sécurité](docs/security.md).

## Stack technique

| Couche | Technologie |
|---|---|
| Backend | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| Base de données | PostgreSQL + pgvector, Valkey (compatible Redis) |
| Frontend | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| Voix | faster-whisper (STT), Kokoro (TTS, optionnel) |
| Agents | File de workers ARQ, Orchestrateur, conteneurs en sandbox |
| Intégration IDE | Serveur MCP (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| Infrastructure | Docker Compose, Caddy, Tailscale Serve |

## Installer

**Vous avez besoin :** d'une machine Linux avec **Docker**, 4 Go de mémoire ou plus (8 Go+ recommandés) et environ 15 Go d'espace disque libre.

### Installation en une commande

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

L'installeur vérifie votre machine, télécharge moloko dans `~/moloko`, génère des secrets, choisit un modèle de reconnaissance vocale adapté à votre mémoire, construit et démarre tout, et vous demande votre nom et votre mot de passe. **Exécutez la même commande pour mettre à jour.**

### Installer avec Tailscale (téléphone et autres appareils)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Option | Ce qu'elle fait |
|---|---|
| `--tailscale` | Ouvre moloko à vos appareils Tailscale (nécessite sudo) |
| `--stt small\|medium\|large-v3-turbo` | Choisissez le modèle de reconnaissance vocale (par défaut : selon la mémoire) |
| `--tts` | Installe également la sortie vocale locale (Kokoro, ~3 Go ; pas de voix russe) |
| `--no-browser` | Ignore l'image du navigateur web des agents (première installation plus rapide) |
| `--yes` | Aucune question ; créez le compte propriétaire plus tard vous-même |
| `--dir PATH`, `--ref TAG` | Installez ailleurs, ou une version spécifique |

Guide étape par étape, mises à jour et sauvegardes : **[docs/getting-started.md](docs/getting-started.md)**.

## Premiers pas

1. **Ajoutez un fournisseur d'IA** — Paramètres → IA → *Fournisseurs d'IA* : collez une clé API, ou ajoutez un fournisseur gratuit.
2. **Définissez une limite mensuelle** — Paramètres → *Coûts* : une limite avec "arrêter à la limite" activée.
3. **Dites bonjour** — ouvrez une discussion. Parlez un peu de vous à moloko ; il apprend pendant que vous discutez.
4. **Choisissez un rôle** — à côté du modèle dans la discussion : ami, mentor, professeur, coach ou réviseur.
5. **Optionnel** — laissez moloko écrire d'abord (Paramètres → Notifications), connectez Telegram, connectez votre IDE (Intégrations → IDE).

## moloko dans votre éditeur

Créez un jeton dans **Intégrations → IDE**, puis :

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Votre agent de développement peut maintenant lire qui vous êtes, rechercher dans votre mémoire et votre travail passé, sauvegarder des décisions et confier de longues tâches aux agents de moloko. Détails : [apps/mcp/README.md](apps/mcp/README.md).

## Documentation

| | |
|---|---|
| 📖 [Index de la documentation](docs/README.md) | Où tout se trouve |
| 🚀 [Premiers pas](docs/getting-started.md) | Installation, premiers pas, mises à jour, sauvegardes |
| ✨ [Fonctionnalités](docs/features.md) | Ce que fait chaque fonctionnalité et comment l'utiliser |
| 🏗️ [Architecture](docs/architecture.md) | Comment les pièces s'assemblent |
| 🔒 [Sécurité](docs/security.md) | Ce qui protège vos données et votre machine |
| 🔌 [API](docs/api.md) | Chaque point de terminaison |
| 🗺️ [Feuille de route](docs/roadmap.md) | Ce qui est fait et ce qui vient |
| 🧭 [Décisions](docs/decisions.md) | Pourquoi les choses sont telles qu'elles sont |

## Développement

Vous avez besoin de Docker, Node.js 22 et [uv](https://docs.astral.sh/uv/).

```bash
npm ci
infrastructure/scripts/init-env.sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
cd apps/api && cp .env.example .env   # put POSTGRES_PASSWORD from ../../.env into it
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-owner --username dev
uv run uvicorn app.main:create_app --factory --reload --port 8000
# dans un autre terminal, depuis la racine du dépôt :
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

L'application s'ouvre sur http://localhost:3000, la documentation API sur http://localhost:8000/api/docs.
Toutes les vérifications (ce que CI exécute) : `infrastructure/scripts/check.sh`.

<details>
<summary><b>Structure du dépôt</b></summary>

| Chemin | Ce qu'il y a |
|---|---|
| `apps/api/` | Backend FastAPI : routeurs → services → répertoires → modèles ; migrations Alembic ; tests |
| `apps/web/` | Application Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Service de reconnaissance vocale local (faster-whisper) |
| `apps/mcp/` | Serveur MCP et hook Claude Code pour votre IDE |
| `apps/mac-island/` | Compagnon optionnel "Dynamic Island" pour macOS |
| `packages/shared-types/` | Types TypeScript générés depuis l'API |
| `infrastructure/` | Dockerfiles, Caddy, scripts (installation, déploiement, sauvegardes, vérifications) |
| `docs/` | Documentation |

</details>

## Contribuer

Les problèmes et les pull requests sont les bienvenus — commencez avec [CONTRIBUTING.md](CONTRIBUTING.md). Signalez les problèmes de sécurité en privé : [SECURITY.md](SECURITY.md). Notes pour les agents de codage : [CLAUDE.md](CLAUDE.md).

## Obtenir de l'aide

- 📖 **Documentation :** [docs/README.md](docs/README.md) — index complet de la documentation
- 🐛 **Bugs et idées :** [Ouvrir un problème](https://github.com/mmeirbek/moloko/issues)
- 🔒 **Sécurité :** Signalez en privé via [SECURITY.md](SECURITY.md)
- 💬 **Discuter :** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## Licence

[Apache License 2.0](LICENSE). Le nom moloko et le logo de la vache pixelée identifient ce projet ; veuillez ne pas les utiliser pour un produit différent. Avis tiers : [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).