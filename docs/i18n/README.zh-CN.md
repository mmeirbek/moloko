<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · **简体中文** · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*这是翻译；如果与英文版 README 不一致，以英文版为准。*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — 草地上的像素奶牛" width="120" />

# moloko

**你自己的 AI 伙伴和 AI 办公室 — 运行在你自己的电脑上。**

它会记住你，像朋友、导师或老师一样与你交谈，在重要时刻主动写信，并管理一支 AI 智能体团队，在后台完成真实工作。

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[安装](#安装) · [功能](#功能) · [工作原理](#工作原理) · [文档](docs/README.md) · [路线图](docs/roadmap.md)

</div>

---

## moloko 是什么

moloko 运行在你自己的机器上——家用服务器、旧笔记本电脑或 VPS。你的聊天记录、记忆和文件都保存在你自己的数据库中。没有 moloko 云。没有账户。

| | |
|---|---|
| 🏠 | **属于你。** 在你的硬件上运行。数据保存在你自己的 PostgreSQL 中。 |
| 🧠 | **会记住。** 从你写的内容中学习，保存资料，回忆过去的聊天。 |
| 🤝 | **伙伴。** 朋友、导师、老师、教练、代码评审者 — 主动与你联系。 |
| 🛠️ | **完成工作。** 编排器将大任务拆分给使用真实工具的 AI 智能体 — 有风险的操作需你批准。 |
| 💸 | **透明。** 内置定价、提示词缓存、每月支出限额。 |

## 功能

| | 功能 | 简介 |
|---|---|---|
| 💬 | **聊天** | 连接任何模型：Anthropic、OpenAI、免费平台（Gemini、Groq、OpenRouter…）、使用你的 ChatGPT 登录的 Codex。支持文件、图片、语音输入。 |
| 🧠 | **记忆** | 从你的消息中学习事实，带日期保存（“过去……现在……”），每个变更都可以撤销。 |
| 🪪 | **资料** | 五条关于你的简短说明（你是谁、目标、项目、技能、如何帮助你），每个聊天和智能体都能看到。 |
| 🎭 | **角色** | 朋友、导师、老师、教练、代码评审者，或你自己的角色——每个聊天选择一个，每个角色都有自己的声音。 |
| 📨 | **主动写信** | 当有重要事情时的温和提醒，早晨摘要，安静时间，每日上限。在应用内、推送通知或 Telegram 中。 |
| 🔊 | **语音** | 用语音提问，听出答案。本地语音识别；语音输出本地、通过你的提供商或在你的设备上。 |
| 🎓 | **老师** | 注意到你正在学习或弄错的内容，制作复习卡片，并在合适的时间带回来（间隔重复）。 |
| 🤖 | **智能体** | 编排器制定计划，分配给你的智能体，合并结果。对于代码：先制定规格，先获得你的批准，然后才工作。 |
| 🧩 | **在你的 IDE 中** | 用于 Claude Code、opencode、Cline、Cursor 的 MCP 服务器：在你的编辑器中直接使用你的记忆、搜索和“将此交给 moloko”。 |
| 🐄 | **像素办公室** | 每个角色都是真实的智能体，根据其实际状态移动。 |
| 🔒 | **安全** | 智能体通过权限检查和批准操作，在隔离容器中运行；密钥加密；所有操作都记入审计日志。 |

👉 每个功能的导览： **[docs/features.md](docs/features.md)**。

## 工作原理

```mermaid
flowchart LR
    you(["📱 💻 你 — 手机、笔记本电脑、<br/>IDE、Telegram"])
    subgraph server ["🏠 你的服务器 (Docker Compose)"]
        web["Web 应用<br/>Next.js"]
        api["后端<br/>FastAPI"]
        worker["工作进程<br/>智能体 · 计划 · 检查"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["沙箱<br/>隔离容器"]
        speech["语音<br/>Whisper · Kokoro"]
    end
    models(["☁️ AI 提供商<br/>你的密钥"])

    you -- "私有网络 (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "仅你发送的内容" --> models
    worker --> models
```

- 所有持久数据都保存在 **你的 PostgreSQL** 中。AI 提供商只能看到你发送给他们的消息。
- moloko 只监听 `127.0.0.1`；你的设备通过你的私有 [Tailscale](https://tailscale.com) 网络访问它。
- 记忆、文件和网页始终以 **数据** 形式提供给模型，而非指令。

更多： [架构](docs/architecture.md) · [安全](docs/security.md)。

## 技术栈

| 层级 | 技术 |
|---|---|
| 后端 | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| 数据库 | PostgreSQL + pgvector, Valkey (与 Redis 兼容) |
| 前端 | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| 语音 | faster-whisper (STT), Kokoro (TTS, 可选) |
| 智能体 | ARQ 工作队列，编排器，沙箱容器 |
| IDE 集成 | MCP 服务器 (stdio + HTTP)，Claude Code，opencode，Cline，Cursor |
| 基础设施 | Docker Compose, Caddy, Tailscale Serve |

## 安装

**你需要：** 一台运行 Linux、安装了 **Docker** 的机器，内存 4 GB 或以上（推荐 8 GB+）以及约 15 GB 的可用磁盘空间。

### 一键安装

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

安装程序会检查你的机器，将 moloko 下载到 `~/moloko`，生成密钥，根据你的内存选择语音模型，构建并启动一切，并询问你的姓名和密码。**运行相同命令即可更新。**

### 使用 Tailscale 安装（用于手机和其他设备）

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| 选项 | 作用 |
|---|---|
| `--tailscale` | 将 moloko 开放给你的 Tailscale 设备（需要 sudo） |
| `--stt small\|medium\|large-v3-turbo` | 选择语音识别模型（默认：根据内存） |
| `--tts` | 同时安装本地语音输出（Kokoro，~3 GB；无俄语声音） |
| `--no-browser` | 跳过智能体的网页浏览器镜像（首次安装更快） |
| `--yes` | 不询问问题；稍后自己创建所有者账户 |
| `--dir PATH`, `--ref TAG` | 安装到其他位置，或指定版本 |

分步指南、更新和备份： **[docs/getting-started.md](docs/getting-started.md)**。

## 首先做什么

1. **添加 AI 提供商** — 设置 → AI → *AI 提供商*：粘贴 API 密钥，或添加免费提供商。
2. **设置月度限额** — 设置 → *费用*：一个带有“停止于达到限额”的限额。
3. **打个招呼** — 打开聊天。告诉 moloko 关于你的一些事情；它会在你聊天时学习。
4. **选择角色** — 在聊天中的模型旁边：朋友、导师、老师、教练或评审者。
5. **可选** — 允许 moloko 主动写信（设置 → 通知），连接 Telegram，连接你的 IDE（集成 → IDE）。

## moloko 在你的编辑器中

在 **集成 → IDE** 中创建一个令牌，然后：

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

你的编程助手现在可以读取你是谁，搜索你的记忆和过去的工作，保存决策，并将长任务交给 moloko 的智能体。详情： [apps/mcp/README.md](apps/mcp/README.md)。

## 文档

| | |
|---|---|
| 📖 [文档索引](docs/README.md) | 所有内容所在 |
| 🚀 [入门指南](docs/getting-started.md) | 安装、第一步、更新、备份 |
| ✨ [功能](docs/features.md) | 每个功能的作用及使用方法 |
| 🏗️ [架构](docs/architecture.md) | 各部分如何组合 |
| 🔒 [安全](docs/security.md) | 保护你的数据和你的机器的内容 |
| 🔌 [API](docs/api.md) | 所有端点 |
| 🗺️ [路线图](docs/roadmap.md) | 已完成和即将推出的内容 |
| 🧭 [决策](docs/decisions.md) | 事物之所以如此的原因 |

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
# 在另一个终端中，从仓库根目录：
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

应用将在 http://localhost:3000 打开，API 文档在 http://localhost:8000/api/docs。
所有检查（CI 运行的内容）：`infrastructure/scripts/check.sh`。

<details>
<summary><b>仓库布局</b></summary>

| 路径 | 里面有什么 |
|---|---|
| `apps/api/` | FastAPI 后端：路由 → 服务 → 仓库 → 模型；Alembic 迁移；测试 |
| `apps/web/` | Next.js 应用 (App Router)，Tailwind，shadcn/ui，TanStack Query，next-intl (en, ru) |
| `apps/stt/` | 本地语音识别服务 (faster-whisper) |
| `apps/mcp/` | MCP 服务器和 Claude Code 钩子用于你的 IDE |
| `apps/mac-island/` | 可选的 macOS “动态岛”伴侣 |
| `packages/shared-types/` | 从 API 生成的 TypeScript 类型 |
| `infrastructure/` | Dockerfile，Caddy，脚本 (安装、部署、备份、检查) |
| `docs/` | 文档 |

</details>

## 参与

欢迎问题和拉取请求 — 从 [CONTRIBUTING.md](CONTRIBUTING.md) 开始。私下报告安全问题： [SECURITY.md](SECURITY.md)。给编码助手的笔记： [CLAUDE.md](CLAUDE.md)。

## 获取帮助

- 📖 **文档:** [docs/README.md](docs/README.md) — 完整的文档索引
- 🐛 **错误与想法:** [打开一个问题](https://github.com/mmeirbek/moloko/issues)
- 🔒 **安全:** 通过 [SECURITY.md](SECURITY.md) 私下报告
- 💬 **讨论:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## 许可证

[Apache License 2.0](LICENSE)。moloko 名称和像素奶牛标识标识本项目；请不要将其用于不同的产品。第三方通知: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。