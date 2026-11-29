<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · **Português (BR)** · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Esta é uma tradução; se ela divergir do README em inglês, a versão em inglês é a que vale.*

# moloko

**Seu próprio companheiro de IA e seu próprio escritório de IA, no seu próprio computador.** O moloko conversa
com você, lembra do que importa para você e comanda uma equipe de agentes de IA que fazem trabalho de verdade em
segundo plano: pesquisa, código, revisões, traduções. Tudo roda em uma máquina que é sua; você acessa pelo celular
e pelo notebook através da sua rede privada.

O moloko é open source (Apache-2.0) e auto-hospedado: não existe nuvem do moloko nem conta com a gente.
Você usa suas próprias chaves de provedores de IA, ou provedores gratuitos, e vê quanto custa cada chamada.

## O que ele faz hoje

- **Chat** com qualquer modelo que você conectar: Anthropic, OpenAI, plataformas gratuitas (Gemini, Groq,
  OpenRouter e outras) ou Codex com o seu login do ChatGPT. Streaming, histórico, arquivos e imagens, entrada por voz.
- **Memória**: fatos fixados sobre você, um resumo contínuo das conversas longas e busca em todos os seus chats,
  tarefas e arquivos anteriores. A memória é sempre passada aos modelos como dados, nunca como instruções.
- **Agentes**: um Orquestrador divide uma tarefa grande entre ajudantes temporários; seus próprios agentes
  permanentes têm modelo, instruções, memória, ferramentas e orçamento mensal próprios.
- **Ferramentas com verificação de permissões**: arquivos, terminal em um sandbox Docker isolado, web, navegador,
  GitHub e servidores MCP. Ações arriscadas aguardam sua aprovação; tudo é registrado em log de auditoria.
- **Escritório em pixel art**: cada personagem é um agente de verdade e se move de acordo com o seu estado real.
- **Funciona em qualquer lugar**: comece uma tarefa no notebook e acompanhe a conclusão no celular (web app
  instalável, notificações push).
- **Custos sob controle**: preços embutidos, cache de prompts e um limite mensal que pode interromper os gastos.
- **Reconhecimento de fala local** (Whisper na sua CPU): entrada por voz sem enviar o áudio para lugar nenhum.

Em breve ([roadmap](../roadmap.md)): o moloko vai aprender fatos sobre você por conta própria, manter um perfil
que ele mesmo atualiza, assumir papéis (amigo, mentor, professor, coach), puxar conversa quando for importante,
responder por voz, ajudar você a estudar com repetição espaçada e se conectar à sua IDE como servidor MCP.

## Instalação

Você precisa de uma máquina Linux (um servidor doméstico, um notebook antigo ou uma VPS) com **Docker**, 4 GB de
memória ou mais (8 GB ou mais recomendados) e cerca de 15 GB de disco livre.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

O instalador verifica sua máquina, baixa o moloko em `~/moloko`, gera os segredos, escolhe um modelo de fala
adequado à sua memória, compila e inicia tudo e pede o nome do proprietário e uma senha.
Execute o mesmo comando de novo para atualizar.

Para usar o moloko pelo celular e por outros dispositivos, instale o [Tailscale](https://tailscale.com/download)
e adicione `--tailscale`:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

Outras opções: `--stt small|medium|large-v3-turbo`, `--no-browser`, `--dir PATH`, `--ref TAG`.
Guia detalhado (Ubuntu e Manjaro, backups, regras de acesso): [docs/deployment.md](../deployment.md).

Depois de instalar: abra **Configurações → Provedores de IA (Settings → AI providers)** e adicione uma chave (ou um
provedor gratuito); depois, em **Configurações → Custos (Settings → Costs)**, defina um limite mensal com "parar no
limite" (stop at the limit).

## Privacidade e segurança

- Seus dados ficam no seu banco de dados PostgreSQL, na sua máquina. Os provedores de modelos só veem o que você
  envia para eles.
- O moloko escuta apenas em `127.0.0.1`. O acesso remoto passa pela sua rede privada do Tailscale.
- Os agentes executam comandos em contêineres isolados e com limites; as chaves de API são criptografadas e nunca
  chegam ao navegador.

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

O app abre em http://localhost:3000 e a documentação da API em http://localhost:8000/api/docs.
Todas as verificações (o que a CI executa): `infrastructure/scripts/check.sh`. Notas para agentes de programação: [CLAUDE.md](../../CLAUDE.md).

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## Documentação

[Arquitetura](../architecture.md) · [API](../api.md) · [Banco de dados](../database.md) ·
[Segurança](../security.md) · [Implantação](../deployment.md) · [Decisões](../decisions.md) ·
[Roadmap](../roadmap.md) · [Repositórios externos](../external-repositories.md) ·
[Licenças de terceiros](../../THIRD_PARTY_NOTICES.md)

## Como contribuir

Issues e pull requests são bem-vindos: veja [CONTRIBUTING.md](../../CONTRIBUTING.md). Relate problemas de
segurança de forma privada: veja [SECURITY.md](../../SECURITY.md).

## Licença

[Apache License 2.0](../../LICENSE). O nome moloko e o logo da vaca em pixel art identificam este projeto;
por favor, não os use em outro produto.
