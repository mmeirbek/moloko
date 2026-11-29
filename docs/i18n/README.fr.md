<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · **Français** · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Ceci est une traduction ; en cas de différence avec le README anglais, c’est la version anglaise qui fait foi.*

# moloko

**Votre propre compagnon IA et votre propre bureau IA, sur votre propre ordinateur.** moloko discute avec vous,
se souvient de ce qui compte pour vous et dirige une équipe d’agents IA qui font un vrai travail en arrière-plan :
recherche, code, revues, traductions. Tout tourne sur une machine qui vous appartient ; vous y accédez depuis votre
téléphone et votre ordinateur portable via votre réseau privé.

moloko est open source (Apache-2.0) et auto-hébergé : il n’y a pas de cloud moloko ni de compte chez nous.
Vous apportez vos propres clés de fournisseurs d’IA, ou utilisez des fournisseurs gratuits, et vous voyez ce que
coûte chaque appel.

## Ce qu’il fait aujourd’hui

- **Chat** avec n’importe quel modèle que vous connectez : Anthropic, OpenAI, plateformes gratuites (Gemini, Groq,
  OpenRouter, etc.) ou Codex avec votre connexion ChatGPT. Streaming, historique, fichiers et images, saisie vocale.
- **Mémoire** : des faits épinglés à votre sujet, un résumé continu des longues conversations et une recherche dans
  tous vos anciens chats, tâches et fichiers. La mémoire est toujours transmise aux modèles comme des données,
  jamais comme des instructions.
- **Agents** : un Orchestrateur répartit une grosse tâche entre des assistants temporaires ; vos propres agents
  permanents ont leur propre modèle, leurs instructions, leur mémoire, leurs outils et leur budget mensuel.
- **Outils avec contrôle des permissions** : fichiers, terminal dans un sandbox Docker isolé, web, navigateur,
  GitHub et serveurs MCP. Les actions risquées attendent votre approbation ; tout est consigné dans un journal d’audit.
- **Bureau en pixel art** : chaque personnage est un vrai agent et se déplace selon son état réel.
- **Fonctionne partout** : lancez une tâche sur l’ordinateur portable, regardez-la se terminer sur le téléphone
  (application web installable, notifications push).
- **Coûts maîtrisés** : tarifs intégrés, mise en cache des prompts, une limite mensuelle capable d’arrêter les dépenses.
- **Reconnaissance vocale locale** (Whisper sur votre CPU) : saisie vocale sans envoyer l’audio nulle part.

À venir ([feuille de route](../roadmap.md)) : moloko apprendra des choses sur vous de lui-même, tiendra un profil
qu’il met à jour tout seul, endossera des rôles (ami, mentor, professeur, coach), écrira en premier quand c’est
important, répondra à voix haute, vous aidera à apprendre grâce à la répétition espacée et se branchera sur votre
IDE en tant que serveur MCP.

## Installation

Il vous faut une machine Linux (un serveur domestique, un vieil ordinateur portable ou un VPS) avec **Docker**,
4 Go de mémoire ou plus (8 Go ou plus recommandés) et environ 15 Go d’espace disque libre.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

L’installateur vérifie votre machine, télécharge moloko dans `~/moloko`, génère les secrets, choisit un modèle de
reconnaissance vocale adapté à votre mémoire, compile et démarre le tout, puis vous demande un nom de propriétaire
et un mot de passe.
Relancez la même commande pour mettre à jour.

Pour utiliser moloko depuis votre téléphone et vos autres appareils, installez [Tailscale](https://tailscale.com/download)
et ajoutez `--tailscale` :

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

Autres options : `--stt small|medium|large-v3-turbo`, `--no-browser`, `--dir PATH`, `--ref TAG`.
Guide détaillé (Ubuntu et Manjaro, sauvegardes, règles d’accès) : [docs/deployment.md](../deployment.md).

Après l’installation : ouvrez **Paramètres → Fournisseurs d’IA (Settings → AI providers)** et ajoutez une clé (ou un
fournisseur gratuit), puis dans **Paramètres → Coûts (Settings → Costs)**, définissez une limite mensuelle avec
« s’arrêter à la limite » (stop at the limit).

## Confidentialité et sécurité

- Vos données restent dans votre base PostgreSQL, sur votre machine. Les fournisseurs de modèles ne voient que ce
  que vous leur envoyez.
- moloko n’écoute que sur `127.0.0.1`. L’accès à distance passe par votre réseau privé Tailscale.
- Les agents exécutent les commandes dans des conteneurs isolés et limités ; les clés d’API sont chiffrées et
  n’atteignent jamais le navigateur.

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

L’application s’ouvre sur http://localhost:3000, la documentation de l’API sur http://localhost:8000/api/docs.
Toutes les vérifications (ce que lance la CI) : `infrastructure/scripts/check.sh`. Notes pour les agents de code : [CLAUDE.md](../../CLAUDE.md).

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

[Architecture](../architecture.md) · [API](../api.md) · [Base de données](../database.md) ·
[Sécurité](../security.md) · [Déploiement](../deployment.md) · [Décisions](../decisions.md) ·
[Feuille de route](../roadmap.md) · [Dépôts externes](../external-repositories.md) ·
[Licences tierces](../../THIRD_PARTY_NOTICES.md)

## Contribuer

Les issues et les pull requests sont les bienvenues : voir [CONTRIBUTING.md](../../CONTRIBUTING.md). Signalez les
problèmes de sécurité en privé : voir [SECURITY.md](../../SECURITY.md).

## Licence

[Apache License 2.0](../../LICENSE). Le nom moloko et le logo de la vache en pixel art identifient ce projet ;
merci de ne pas les utiliser pour un autre produit.
