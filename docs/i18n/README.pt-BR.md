<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · **Português (BR)** · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Esta é uma tradução; se ela for diferente do README em inglês, vale a versão em inglês.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — uma vaca pixelada num pasto" width="120" />

# moloko

**Seu próprio companheiro de IA e escritório de IA — no seu próprio computador.**

Ele se lembra de você, conversa como um amigo, mentor ou professor, manda mensagem primeiro quando importa<br/>
e comanda uma equipe de agentes de IA que fazem trabalho de verdade em segundo plano.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[Instalação](#instalação) · [Recursos](#o-que-o-moloko-faz) · [Como funciona](#como-funciona) · [Documentação](../README.md) · [Roadmap](../roadmap.md)

</div>

---

## Por que moloko

A maioria dos assistentes de IA "pessoais" mora no servidor de outra pessoa e esquece você de uma conversa para outra.
O moloko é diferente:

- 🏠 **Ele é seu.** Roda numa máquina que é sua (um servidor em casa, um notebook antigo, uma VPS). Suas conversas,
  sua memória e seus arquivos ficam no seu próprio banco de dados. Não existe nuvem do moloko nem conta com a gente.
- 🧠 **Ele se lembra.** Aprende fatos sobre você a partir do que *você* escreve, mantém um perfil curto de quem
  você é e relembra conversas e trabalhos anteriores quando são relevantes.
- 🤝 **É um companheiro, não só um chatbot.** Escolha um papel — amigo, mentor, professor, coach, revisor de
  código — e ele pode puxar conversa por conta própria, ler as respostas em voz alta e ajudar você a aprender.
- 🛠️ **Ele resolve as coisas.** Um Orquestrador divide tarefas grandes entre agentes de IA que usam ferramentas reais
  (arquivos, um terminal isolado, a web, o GitHub) — com a sua aprovação para qualquer coisa arriscada.
- 💸 **Você vê cada centavo.** Preços embutidos, cache de prompts e um limite mensal que pode interromper os
  gastos.

O moloko é código aberto sob a [Apache License 2.0](../../LICENSE).

## O que o moloko faz

| | Recurso | Em resumo |
|---|---|---|
| 💬 | **Chat** | Qualquer modelo que você conectar: Anthropic, OpenAI, plataformas gratuitas (Gemini, Groq, OpenRouter…), Codex com o seu login do ChatGPT. Arquivos, imagens, entrada por voz. |
| 🧠 | **Memória** | Aprende fatos com as suas mensagens, guarda tudo com datas ("antes… agora…"), e toda mudança pode ser desfeita. |
| 🪪 | **Perfil** | Cinco notas curtas sobre você (quem você é, objetivos, projetos, habilidades, como gosta de ser ajudado) que todo chat e todo agente enxergam. |
| 🎭 | **Papéis** | Amigo, mentor, professor, coach, revisor de código ou um criado por você — escolhido por chat, cada um com a sua própria voz. |
| 📨 | **Manda mensagem primeiro** | Um toque gentil quando algo importa, um resumo matinal, horário de silêncio, um limite diário. No app, como notificação push ou no Telegram. |
| 🔊 | **Voz** | Fale a sua pergunta e ouça a resposta. Reconhecimento de fala local; fala sintetizada localmente, pelo seu provedor ou no seu dispositivo. |
| 🎓 | **Professor** | Percebe o que você está aprendendo ou errou, cria cartões de revisão e traz de volta na hora certa (repetição espaçada). |
| 🤖 | **Agentes** | Um Orquestrador planeja, passa partes para os seus agentes e junta os resultados. Para código: primeiro uma especificação, depois a sua aprovação, e então o trabalho. |
| 🧩 | **No seu IDE** | Um servidor MCP para Claude Code, opencode, Cline e Cursor: sua memória, a busca e "passa isso pro moloko" direto no editor. |
| 🐄 | **Escritório pixelado** | Cada personagem é um agente real, que se move de acordo com o seu estado real. |
| 🔒 | **Segurança** | Os agentes agem com verificação de permissões e aprovações, em contêineres isolados; as chaves são criptografadas; tudo fica registrado em log de auditoria. |

👉 Um tour guiado por todos os recursos: **[docs/features.md](../features.md)**.

## Como funciona

```mermaid
flowchart LR
    you(["📱 💻 Você — celular, notebook,<br/>IDE, Telegram"])
    subgraph server ["🏠 Seu servidor (Docker Compose)"]
        web["App web<br/>Next.js"]
        api["Backend<br/>FastAPI"]
        worker["Worker<br/>agentes · agendamentos · mensagens"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Sandbox<br/>contêineres isolados"]
        speech["Fala<br/>Whisper · Kokoro"]
    end
    models(["☁️ Provedores de IA<br/>suas chaves"])

    you -- "rede privada (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "só o que você envia" --> models
    worker --> models
```

- Tudo o que é permanente fica no **seu PostgreSQL**. Os provedores de IA só veem as mensagens que você envia a eles.
- O moloko escuta apenas em `127.0.0.1`; seus dispositivos chegam até ele pela sua rede privada do
  [Tailscale](https://tailscale.com).
- Memória, arquivos e páginas web são sempre entregues aos modelos **como dados, nunca como instruções**.

Mais: [arquitetura](../architecture.md) · [segurança](../security.md).

## Instalação

**Você precisa de:** uma máquina Linux com **Docker**, 4 GB de memória ou mais (8 GB+ recomendado) e cerca de
15 GB de disco livre.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

O instalador verifica a sua máquina, baixa o moloko em `~/moloko`, gera os segredos, escolhe um modelo de fala
que caiba na sua memória, compila e inicia tudo, e pede o seu nome e uma senha.
**Para atualizar, é só rodar o mesmo comando de novo.**

Para usar o moloko no celular e em outros dispositivos, instale o [Tailscale](https://tailscale.com/download)
e adicione `--tailscale`:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Opção | O que faz |
|---|---|
| `--tailscale` | Libera o moloko para os seus dispositivos do Tailscale (precisa de sudo) |
| `--stt small\|medium\|large-v3-turbo` | Escolhe o modelo de reconhecimento de fala (padrão: de acordo com a memória) |
| `--tts` | Também instala a fala sintetizada local (Kokoro, ~3 GB; sem voz em russo) |
| `--no-browser` | Pula a imagem do navegador web dos agentes (primeira instalação mais rápida) |
| `--dir PATH`, `--ref TAG` | Instala em outro lugar, ou uma versão específica |

Guia passo a passo, atualizações e backups: **[docs/getting-started.md](../getting-started.md)**.

## Primeiros passos

1. **Adicione um provedor de IA** — Configurações → IA → *Provedores de IA* (Settings → AI → AI providers): cole uma chave de API ou adicione um provedor gratuito.
2. **Defina um limite mensal** — Configurações → *Custos* (Settings → Costs): um limite com "parar no limite" ativado.
3. **Diga oi** — abra um chat. Conte um pouco sobre você para o moloko; ele aprende enquanto vocês conversam.
4. **Escolha um papel** — ao lado do modelo no chat: amigo, mentor, professor, coach ou revisor.
5. **Opcional** — deixe o moloko mandar mensagem primeiro (Configurações → Notificações (Settings → Notifications)), conecte o Telegram, conecte o seu
   IDE (Integrações → IDE (Integrations → IDE)).

## moloko no seu editor

Crie um token em **Integrações → IDE** e depois:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Agora o seu agente de programação consegue saber quem você é, buscar na sua memória e em trabalhos anteriores, salvar decisões e
passar tarefas longas para os agentes do moloko. Detalhes: [apps/mcp/README.md](../../apps/mcp/README.md).

## Documentação

| | |
|---|---|
| 📖 [Índice da documentação](../README.md) | Onde fica cada coisa |
| 🚀 [Primeiros passos](../getting-started.md) | Instalação, primeiros passos, atualizações, backups |
| ✨ [Recursos](../features.md) | O que cada recurso faz e como usar |
| 🏗️ [Arquitetura](../architecture.md) | Como as peças se encaixam |
| 🔒 [Segurança](../security.md) | O que protege os seus dados e a sua máquina |
| 🔌 [API](../api.md) | Todos os endpoints |
| 🗺️ [Roadmap](../roadmap.md) | O que já está pronto e o que vem a seguir |
| 🧭 [Decisões](../decisions.md) | Por que as coisas são do jeito que são |

## Desenvolvimento

Você precisa de Docker, Node.js 22 e [uv](https://docs.astral.sh/uv/).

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

O app abre em http://localhost:3000, e a documentação da API em http://localhost:8000/api/docs.
Todas as verificações (o que a CI roda): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Estrutura do repositório</b></summary>

| Caminho | O que tem lá |
|---|---|
| `apps/api/` | Backend FastAPI: routers → serviços → repositórios → modelos; migrações do Alembic; testes |
| `apps/web/` | App Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Serviço local de reconhecimento de fala (faster-whisper) |
| `apps/mcp/` | Servidor MCP e hook do Claude Code para o seu IDE |
| `apps/mac-island/` | Companheiro opcional "Dynamic Island" para macOS |
| `packages/shared-types/` | Tipos TypeScript gerados a partir da API |
| `infrastructure/` | Dockerfiles, Caddy, scripts (instalação, deploy, backups, verificações) |
| `docs/` | Documentação |

</details>

## Como contribuir

Issues e pull requests são bem-vindos — comece pelo [CONTRIBUTING.md](../../CONTRIBUTING.md). Relate
problemas de segurança em particular: [SECURITY.md](../../SECURITY.md). Notas para agentes de programação:
[CLAUDE.md](../../CLAUDE.md).

## Licença

[Apache License 2.0](../../LICENSE). O nome moloko e o logo da vaca pixelada identificam este projeto;
por favor, não os use em outro produto. Avisos de terceiros: [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).
