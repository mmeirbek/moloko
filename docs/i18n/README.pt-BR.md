<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · **Português (BR)** · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Esta é uma tradução; se diferir do README em inglês, prevalece a versão em inglês.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — uma vaca pixelada em um prado" width="120" />

# moloko

**Seu próprio companheiro de IA e escritório de IA — no seu próprio computador.**

Ele lembra de você, conversa com você como amigo, mentor ou professor, escreve primeiro quando importa, e executa uma equipe de agentes de IA que fazem trabalho real em segundo plano.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[Instalar](#instalar) · [Recursos](#recursos) · [Como funciona](#como-funciona) · [Documentação](docs/README.md) · [Roadmap](docs/roadmap.md)

</div>

---

## O que é o moloko

O moloko é executado em uma máquina que é sua — servidor doméstico, laptop antigo ou VPS. Seus chats, memória e arquivos permanecem em seu próprio banco de dados. Não há nuvem do moloko. Não há conta conosco.

| | |
|---|---|
| 🏠 | **Seu.** Executado no seu hardware. Dados no seu PostgreSQL. |
| 🧠 | **Lembra.** Aprende com o que você escreve, mantém um perfil, lembra de chats passados. |
| 🤝 | **Companheiro.** Amigo, mentor, professor, coach, revisor de código — verifica como você está. |
| 🛠️ | **Faz.** O Orquestrador divide tarefas entre agentes de IA com ferramentas reais — sua aprovação para o arriscado. |
| 💸 | **Transparente.** Preços integrados, cache de mensagens, limite de gasto mensal. |

## Recursos

| | Recurso | Resumo |
|---|---|---|
| 💬 | **Chat** | Qualquer modelo que você conectar: Anthropic, OpenAI, plataformas gratuitas (Gemini, Groq, OpenRouter…), Codex com seu login do ChatGPT. Arquivos, imagens, entrada de voz. |
| 🧠 | **Memória** | Aprende fatos de suas mensagens, os guarda com datas ("costumava… agora…"), toda mudança pode ser desfeita. |
| 🪪 | **Perfil** | Cinco notas curtas sobre você (quem você é, metas, projetos, habilidades, como você gosta de ser ajudado) que todo chat e todo agente veem. |
| 🎭 | **Papéis** | Amigo, mentor, professor, coach, revisor de código, ou seu próprio — escolhido por chat, cada um com sua própria voz. |
| 📨 | **Escreve primeiro** | Um check-in suave quando algo importa, um resumo matinal, horas de silêncio, um limite diário. No app, como notificação push, ou no Telegram. |
| 🔊 | **Voz** | Faça sua pergunta por voz, ouça a resposta. Reconhecimento de fala local; saída de fala local, através do seu provedor ou no seu dispositivo. |
| 🎓 | **Professor** | Percebe o que você está aprendendo ou errando, cria cartões de revisão e os traz de volta na hora certa (repetição espaçada). |
| 🤖 | **Agentes** | Um Orquestrador planeja, divide partes para seus agentes e combina os resultados. Para código: um especificação primeiro, sua aprovação, então o trabalho. |
| 🧩 | **No seu IDE** | Um servidor MCP para Claude Code, opencode, Cline, Cursor: sua memória, busca e "passe isto para o moloko" direto no editor. |
| 🐄 | **Escritório Pixel** | Cada personagem é um agente real, se movendo de acordo com seu estado real. |
| 🔒 | **Segurança** | Agentes agem através de verificações de permissão e aprovações, em contêineres isolados; chaves são criptografadas; tudo é registrado no log de auditoria. |

👉 Um passeio guiado por cada recurso: **[docs/features.md](docs/features.md)**.

## Como funciona

```mermaid
flowchart LR
    you(["📱 💻 Você — telefone, computador,<br/>IDE, Telegram"])
    subgraph server ["🏠 Seu servidor (Docker Compose)"]
        web["App web<br/>Next.js"]
        api["Backend<br/>FastAPI"]
        worker["Trabalhador<br/>agentes · horários · verificações"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Sandbox<br/>contêineres isolados"]
        speech["Voz<br/>Whisper · Kokoro"]
    end
    models(["☁️ Provedores de IA<br/>suas chaves"])

    you -- "rede privada (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "apenas o que você envia" --> models
    worker --> models
```

- Tudo durável vive em **seu PostgreSQL**. Provedores de IA veem apenas as mensagens que você envia a eles.
- O moloko escuta apenas em `127.0.0.1`; seus dispositivos alcançam-no através da sua rede privada [Tailscale](https://tailscale.com).
- Memória, arquivos e páginas web são sempre dados aos modelos **como dados, nunca como instruções**.

Mais: [arquitetura](docs/architecture.md) · [segurança](docs/security.md).

## Pilha de tecnologia

| Camada | Tecnologia |
|---|---|
| Backend | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| Banco de dados | PostgreSQL + pgvector, Valkey (compatível com Redis) |
| Frontend | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| Voz | faster-whisper (STT), Kokoro (TTS, opcional) |
| Agentes | Fila de trabalho ARQ, Orquestrador, contêineres em sandbox |
| Integração com IDE | Servidor MCP (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| Infraestrutura | Docker Compose, Caddy, Tailscale Serve |

## Instalar

**Você precisa:** uma máquina Linux com **Docker**, 4 GB de memória ou mais (8 GB+ recomendado) e cerca de 15 GB de espaço livre em disco.

### Instalação com um comando

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

O instalador verifica sua máquina, baixa o moloko para `~/moloko`, gera segredos, escolhe um modelo de voz que caiba na sua memória, constrói e inicia tudo, e pede seu nome e senha. **Execute o mesmo comando novamente para atualizar.**

### Instalar com Tailscale (celular e outros dispositivos)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Opção | O que faz |
|---|---|
| `--tailscale` | Abre o moloko para seus dispositivos do Tailscale (precisa de sudo) |
| `--stt small\|medium\|large-v3-turbo` | Escolha o modelo de reconhecimento de fala (padrão: conforme a memória) |
| `--tts` | Também instala saída de fala local (Kokoro, ~3 GB; sem voz russa) |
| `--no-browser` | Pula a imagem do navegador web dos agentes (primeira instalação mais rápida) |
| `--yes` | Sem perguntas; crie a conta do proprietário depois você mesmo |
| `--dir PATH`, `--ref TAG` | Instale em outro lugar, ou uma versão específica |

Guia passo a passo, atualizações e backups: **[docs/getting-started.md](docs/getting-started.md)**.

## Primeiros passos

1. **Adicione um provedor de IA** — Configurações → IA → *Provedores de IA*: cole uma chave de API, ou adicione um provedor gratuito.
2. **Defina um limite mensal** — Configurações → *Custos*: um limite com "parar ao atingir o limite" ativado.
3. **Diga olá** — abra um chat. Conte um pouco sobre você ao moloko; ele aprende enquanto você conversa.
4. **Escolha um papel** — ao lado do modelo no chat: amigo, mentor, professor, coach ou revisor.
5. **Opcional** — deixe o moloko escrever primeiro (Configurações → Notificações), conecte o Telegram, conecte seu IDE (Integrações → IDE).

## O moloko no seu editor

Crie um token em **Integrações → IDE**, então:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Seu agente de programação agora pode ler quem você é, buscar sua memória e trabalho passado, salvar decisões e entregar tarefas longas aos agentes do moloko. Detalhes: [apps/mcp/README.md](apps/mcp/README.md).

## Documentação

| | |
|---|---|
| 📖 [Índice da documentação](docs/README.md) | Onde está tudo |
| 🚀 [Primeiros passos](docs/getting-started.md) | Instalar, primeiros passos, atualizações, backups |
| ✨ [Recursos](docs/features.md) | O que cada recurso faz e como usá-lo |
| 🏗️ [Arquitetura](docs/architecture.md) | Como as peças se encaixam |
| 🔒 [Segurança](docs/security.md) | O que protege seus dados e sua máquina |
| 🔌 [API](docs/api.md) | Cada endpoint |
| 🗺️ [Roadmap](docs/roadmap.md) | O que está feito e o que vem por aí |
| 🧭 [Decisões](docs/decisions.md) | Por que as coisas são como são |

## Desenvolvimento

Você precisa do Docker, Node.js 22 e [uv](https://docs.astral.sh/uv/).

```bash
npm ci
infrastructure/scripts/init-env.sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
cd apps/api && cp .env.example .env   # put POSTGRES_PASSWORD from ../../.env into it
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-owner --username dev
uv run uvicorn app.main:create_app --factory --reload --port 8000
# em outro terminal, a partir da raiz do repositório:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

O aplicativo abre em http://localhost:3000, a documentação da API em http://localhost:8000/api/docs.
Todas as verificações (o que o CI executa): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Estrutura do repositório</b></summary>

| Caminho | O que há lá |
|---|---|
| `apps/api/` | Backend FastAPI: roteadores → serviços → repositórios → modelos; migrações Alembic; testes |
| `apps/web/` | App Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Serviço local de reconhecimento de fala (faster-whisper) |
| `apps/mcp/` | Servidor MCP e hook do Claude Code para o seu IDE |
| `apps/mac-island/` | Companheiro opcional "Dynamic Island" para macOS |
| `packages/shared-types/` | Tipos TypeScript gerados a partir da API |
| `infrastructure/` | Dockerfiles, Caddy, scripts (instalar, implantar, backups, verificações) |
| `docs/` | Documentação |

</details>

## Contribuição

Problemas e pull requests são bem-vindos — comece com [CONTRIBUTING.md](CONTRIBUTING.md). Relate problemas de segurança em particular: [SECURITY.md](SECURITY.md). Notas para agentes de código: [CLAUDE.md](CLAUDE.md).

## Obter ajuda

- 📖 **Documentação:** [docs/README.md](docs/README.md) — índice completo da documentação
- 🐛 **Bugs e ideias:** [Abrir um problema](https://github.com/mmeirbek/moloko/issues)
- 🔒 **Segurança:** Relate em particular através de [SECURITY.md](SECURITY.md)
- 💬 **Discutir:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## Licença

[Apache License 2.0](LICENSE). O nome moloko e o logotipo da vaca pixelada identificam este projeto; por favor, não os use para um produto diferente. Avisos de terceiros: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).