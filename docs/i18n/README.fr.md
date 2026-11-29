<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · **Français** · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Ceci est une traduction ; en cas de différence avec le README anglais, c’est la version anglaise qui fait foi.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — une vache en pixels dans un pré" width="120" />

# moloko

**Votre propre compagnon IA et votre propre bureau IA — sur votre propre ordinateur.**

Il se souvient de vous, vous parle comme un ami, un mentor ou un professeur, vous écrit en premier quand c’est important,<br/>
et dirige une équipe d’agents IA qui font un vrai travail en arrière-plan.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[Installation](#installation) · [Fonctionnalités](#ce-que-fait-moloko) · [Comment ça marche](#comment-ça-marche) · [Documentation](../README.md) · [Feuille de route](../roadmap.md)

</div>

---

## Pourquoi moloko

La plupart des assistants IA « personnels » vivent sur le serveur de quelqu’un d’autre et vous oublient d’une conversation à l’autre.
moloko est différent :

- 🏠 **Il est à vous.** Il tourne sur une machine qui vous appartient (un serveur à la maison, un vieux portable, un VPS). Vos conversations,
  votre mémoire et vos fichiers restent dans votre propre base de données. Il n’y a pas de cloud moloko ni de compte chez nous.
- 🧠 **Il se souvient.** Il apprend des choses sur vous à partir de ce que *vous* écrivez, garde un court profil de qui
  vous êtes et se rappelle les conversations et travaux passés quand ils sont utiles.
- 🤝 **C’est un compagnon, pas seulement un chatbot.** Choisissez un rôle — ami, mentor, professeur, coach, relecteur de
  code — et il peut prendre de vos nouvelles de lui-même, lire ses réponses à voix haute et vous aider à apprendre.
- 🛠️ **Il abat le travail.** Un Orchestrateur répartit les grosses tâches entre des agents IA qui utilisent de vrais outils
  (fichiers, un terminal isolé, le web, GitHub) — avec votre accord pour tout ce qui est risqué.
- 💸 **Vous voyez chaque centime.** Tarifs intégrés, cache de prompts et une limite mensuelle qui peut bloquer les
  dépenses.

moloko est open source sous [Apache License 2.0](../../LICENSE).

## Ce que fait moloko

| | Fonctionnalité | En bref |
|---|---|---|
| 💬 | **Chat** | N’importe quel modèle que vous connectez : Anthropic, OpenAI, plateformes gratuites (Gemini, Groq, OpenRouter…), Codex avec votre connexion ChatGPT. Fichiers, images, saisie vocale. |
| 🧠 | **Mémoire** | Apprend des faits à partir de vos messages, les garde avec leurs dates (« avant… maintenant… »), et chaque modification peut être annulée. |
| 🪪 | **Profil** | Cinq courtes notes sur vous (qui vous êtes, vos objectifs, projets, compétences, la façon dont vous aimez être aidé) que chaque chat et chaque agent peut voir. |
| 🎭 | **Rôles** | Ami, mentor, professeur, coach, relecteur de code, ou le vôtre — choisi pour chaque chat, chacun avec sa propre voix. |
| 📨 | **Écrit en premier** | Un petit mot attentionné quand quelque chose compte, un résumé du matin, des heures calmes, un plafond quotidien. Dans l’app, en notification push ou sur Telegram. |
| 🔊 | **Voix** | Posez votre question à voix haute, écoutez la réponse. Reconnaissance vocale en local ; synthèse vocale en local, via votre fournisseur ou sur votre appareil. |
| 🎓 | **Professeur** | Remarque ce que vous apprenez ou ce sur quoi vous vous êtes trompé, crée des fiches de révision et vous les représente au bon moment (répétition espacée). |
| 🤖 | **Agents** | Un Orchestrateur planifie, confie des parties à vos agents et fusionne les résultats. Pour le code : d’abord une spécification, puis votre accord, ensuite le travail. |
| 🧩 | **Dans votre IDE** | Un serveur MCP pour Claude Code, opencode, Cline, Cursor : votre mémoire, la recherche et « confie ça à moloko » directement dans l’éditeur. |
| 🐄 | **Bureau en pixels** | Chaque personnage est un vrai agent, qui se déplace selon son état réel. |
| 🔒 | **Sécurité** | Les agents agissent via des contrôles de permissions et des validations, dans des conteneurs isolés ; les clés sont chiffrées ; tout est consigné dans un journal d’audit. |

👉 Une visite guidée de toutes les fonctionnalités : **[docs/features.md](../features.md)**.

## Comment ça marche

```mermaid
flowchart LR
    you(["📱 💻 Vous — téléphone, portable,<br/>IDE, Telegram"])
    subgraph server ["🏠 Votre serveur (Docker Compose)"]
        web["App web<br/>Next.js"]
        api["Backend<br/>FastAPI"]
        worker["Worker<br/>agents · planifications · prises de nouvelles"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Sandbox<br/>conteneurs isolés"]
        speech["Voix<br/>Whisper · Kokoro"]
    end
    models(["☁️ Fournisseurs d’IA<br/>vos clés"])

    you -- "réseau privé (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "seulement ce que vous envoyez" --> models
    worker --> models
```

- Tout ce qui est conservé vit dans **votre PostgreSQL**. Les fournisseurs d’IA ne voient que les messages que vous leur envoyez.
- moloko n’écoute que sur `127.0.0.1` ; vos appareils y accèdent via votre réseau privé
  [Tailscale](https://tailscale.com).
- La mémoire, les fichiers et les pages web sont toujours transmis aux modèles **comme des données, jamais comme des instructions**.

Plus d’infos : [architecture](../architecture.md) · [sécurité](../security.md).

## Installation

**Il vous faut :** une machine Linux avec **Docker**, 4 Go de mémoire ou plus (8 Go ou plus recommandés) et environ
15 Go d’espace disque libre.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

L’installateur vérifie votre machine, télécharge moloko dans `~/moloko`, génère les secrets, choisit un modèle vocal
adapté à votre mémoire, construit et démarre le tout, puis vous demande votre nom et un mot de passe.
**Pour mettre à jour, relancez simplement la même commande.**

Pour utiliser moloko depuis votre téléphone et vos autres appareils, installez [Tailscale](https://tailscale.com/download)
et ajoutez `--tailscale` :

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Option | Ce qu’elle fait |
|---|---|
| `--tailscale` | Ouvre moloko à vos appareils Tailscale (nécessite sudo) |
| `--stt small\|medium\|large-v3-turbo` | Choisit le modèle de reconnaissance vocale (par défaut : selon la mémoire) |
| `--tts` | Installe aussi la synthèse vocale locale (Kokoro, ~3 Go ; pas de voix russe) |
| `--no-browser` | Ignore l’image du navigateur web des agents (première installation plus rapide) |
| `--dir PATH`, `--ref TAG` | Installe ailleurs, ou une version précise |

Guide pas à pas, mises à jour et sauvegardes : **[docs/getting-started.md](../getting-started.md)**.

## Premiers pas

1. **Ajoutez un fournisseur d’IA** — Paramètres → IA → *Fournisseurs d’IA* (Settings → AI → AI providers) : collez une clé d’API ou ajoutez un fournisseur gratuit.
2. **Fixez une limite mensuelle** — Paramètres → *Coûts* (Settings → Costs) : une limite avec « arrêter à la limite » activé.
3. **Dites bonjour** — ouvrez un chat. Parlez un peu de vous à moloko ; il apprend au fil de la conversation.
4. **Choisissez un rôle** — à côté du modèle dans le chat : ami, mentor, professeur, coach ou relecteur.
5. **En option** — laissez moloko écrire en premier (Paramètres → Notifications (Settings → Notifications)), connectez Telegram, connectez votre
   IDE (Intégrations → IDE (Integrations → IDE)).

## moloko dans votre éditeur

Créez un jeton dans **Intégrations → IDE**, puis :

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Votre agent de code peut désormais savoir qui vous êtes, chercher dans votre mémoire et vos travaux passés, enregistrer des décisions et
confier les longues tâches aux agents de moloko. Détails : [apps/mcp/README.md](../../apps/mcp/README.md).

## Documentation

| | |
|---|---|
| 📖 [Sommaire de la documentation](../README.md) | Où trouver chaque chose |
| 🚀 [Bien démarrer](../getting-started.md) | Installation, premiers pas, mises à jour, sauvegardes |
| ✨ [Fonctionnalités](../features.md) | Ce que fait chaque fonctionnalité et comment l’utiliser |
| 🏗️ [Architecture](../architecture.md) | Comment les pièces s’assemblent |
| 🔒 [Sécurité](../security.md) | Ce qui protège vos données et votre machine |
| 🔌 [API](../api.md) | Tous les endpoints |
| 🗺️ [Feuille de route](../roadmap.md) | Ce qui est fait et ce qui arrive ensuite |
| 🧭 [Décisions](../decisions.md) | Pourquoi les choses sont comme elles sont |

## Développement

Il vous faut Docker, Node.js 22 et [uv](https://docs.astral.sh/uv/).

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

L’app s’ouvre sur http://localhost:3000, la documentation de l’API sur http://localhost:8000/api/docs.
Toutes les vérifications (ce que lance la CI) : `infrastructure/scripts/check.sh`.

<details>
<summary><b>Organisation du dépôt</b></summary>

| Chemin | Ce qu’on y trouve |
|---|---|
| `apps/api/` | Backend FastAPI : routeurs → services → dépôts → modèles ; migrations Alembic ; tests |
| `apps/web/` | App Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Service local de reconnaissance vocale (faster-whisper) |
| `apps/mcp/` | Serveur MCP et hook Claude Code pour votre IDE |
| `apps/mac-island/` | Compagnon macOS « Dynamic Island » optionnel |
| `packages/shared-types/` | Types TypeScript générés à partir de l’API |
| `infrastructure/` | Dockerfiles, Caddy, scripts (installation, déploiement, sauvegardes, vérifications) |
| `docs/` | Documentation |

</details>

## Contribuer

Les issues et pull requests sont les bienvenues — commencez par [CONTRIBUTING.md](../../CONTRIBUTING.md). Signalez
les problèmes de sécurité en privé : [SECURITY.md](../../SECURITY.md). Notes pour les agents de code :
[CLAUDE.md](../../CLAUDE.md).

## Licence

[Apache License 2.0](../../LICENSE). Le nom moloko et le logo de la vache en pixels identifient ce projet ;
merci de ne pas les utiliser pour un autre produit. Mentions tierces : [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).
