<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · **简体中文** · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*本文为译文；如与英文 README 有出入，以英文版本为准。*

# moloko

**属于你自己的 AI 伙伴和 AI 办公室，运行在你自己的电脑上。** moloko 与你聊天，记住对你重要的事情，
并管理一支在后台完成实际工作的 AI 智能体团队：调研、编码、评审、翻译。一切都运行在你拥有的机器上；
你可以通过自己的私有网络从手机和笔记本电脑访问它。

moloko 是开源（Apache-2.0）且自托管的：没有 moloko 云，也无需在我们这里注册账号。你可以使用自己的
AI 服务商密钥，或使用免费服务商，并且能看到每次调用的费用。

## 目前的功能

- **聊天**：可使用你接入的任何模型：Anthropic、OpenAI、免费平台（Gemini、Groq、OpenRouter 等），
  或使用 ChatGPT 账号登录的 Codex。支持流式输出、历史记录、文件和图片、语音输入。
- **记忆**：置顶的关于你的事实、长对话的滚动摘要，以及对所有历史聊天、任务和文件的搜索。记忆始终作为
  数据传给模型，绝不作为指令。
- **智能体**：编排器（Orchestrator）将大任务拆分给临时助手；你的常驻智能体拥有各自的模型、指令、
  记忆、工具和月度预算。
- **带权限检查的工具**：文件、隔离 Docker 沙箱中的终端、网页、浏览器、GitHub 和 MCP 服务器。
  有风险的操作会等待你批准；所有操作都记录在审计日志中。
- **像素办公室**：每个角色都是一个真实的智能体，并根据其真实状态移动。
- **随处可用**：在笔记本上开始任务，在手机上看它完成（可安装的 Web 应用，推送通知）。
- **成本可控**：内置价格表、提示词缓存、可停止消费的月度限额。
- **本地语音识别**（在你的 CPU 上运行 Whisper）：语音输入无需把音频发送到任何地方。

即将推出（[路线图](../roadmap.md)）：moloko 将自行了解关于你的事实，维护一份由它自己更新的档案，
扮演不同角色（朋友、导师、老师、教练），在重要时刻主动发消息，用语音回答，借助间隔重复帮助你学习，
并作为 MCP 服务器接入你的 IDE。

## 安装

你需要一台 Linux 机器（家庭服务器、旧笔记本或 VPS），装有 **Docker**，内存 4 GB 及以上
（推荐 8 GB 以上），并有约 15 GB 可用磁盘空间。

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

安装程序会检查你的机器，将 moloko 下载到 `~/moloko`，生成密钥，根据内存大小选择合适的语音模型，
构建并启动所有服务，然后询问所有者的用户名和密码。再次运行同一命令即可更新。

要从手机和其他设备使用 moloko，请安装 [Tailscale](https://tailscale.com/download) 并加上
`--tailscale`：

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

其他选项：`--stt small|medium|large-v3-turbo`、`--no-browser`、`--dir PATH`、`--ref TAG`。
详细指南（Ubuntu 和 Manjaro、备份、访问规则）：[docs/deployment.md](../deployment.md)。

安装完成后：打开 **设置 → AI 服务商**（**Settings → AI providers**）并添加密钥（或免费服务商），
然后打开 **设置 → 费用**（**Settings → Costs**），设置月度限额并启用“达到限额时停止”
（"stop at the limit"）。

## 隐私与安全

- 你的数据保存在你机器上的 PostgreSQL 数据库中。模型服务商只能看到你发送给它们的内容。
- moloko 只监听 `127.0.0.1`。远程访问通过你的私有 Tailscale 网络进行。
- 智能体在有资源限制的隔离容器中执行命令；API 密钥加密存储，绝不会到达浏览器。

## 开发

你需要 Docker、Node.js 22 和 [uv](https://docs.astral.sh/uv/)。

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

应用在 http://localhost:3000 打开，API 文档在 http://localhost:8000/api/docs。
全部检查（即 CI 运行的内容）：`infrastructure/scripts/check.sh`。给编码智能体的说明：[CLAUDE.md](../../CLAUDE.md)。

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## 文档

[架构](../architecture.md) · [API](../api.md) · [数据库](../database.md) ·
[安全](../security.md) · [部署](../deployment.md) · [决策记录](../decisions.md) ·
[路线图](../roadmap.md) · [外部仓库](../external-repositories.md) ·
[第三方许可](../../THIRD_PARTY_NOTICES.md)

## 参与贡献

欢迎提交 issue 和 pull request：请参阅 [CONTRIBUTING.md](../../CONTRIBUTING.md)。安全问题请私下报告：
请参阅 [SECURITY.md](../../SECURITY.md)。

## 许可证

[Apache License 2.0](../../LICENSE)。moloko 名称和像素奶牛标志代表本项目；请勿将它们用于其他产品。
