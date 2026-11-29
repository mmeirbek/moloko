<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · **简体中文** · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*这是一份译文；如与英文 README 不一致，以英文版为准。*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko —— 草地上的一头像素奶牛" width="120" />

# moloko

**属于你自己的 AI 伙伴和 AI 办公室——就在你自己的电脑上。**

它记得你，像朋友、导师或老师一样和你交流，在重要的时候主动给你发消息，<br/>
还会指挥一支 AI 智能体团队在后台完成真正的工作。

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[安装](#安装) · [功能](#moloko-能做什么) · [工作原理](#工作原理) · [文档](../README.md) · [路线图](../roadmap.md)

</div>

---

## 为什么选择 moloko

大多数“个人”AI 助手都运行在别人的服务器上，而且每次对话结束就把你忘了。
moloko 不一样：

- 🏠 **它属于你。** 它运行在你自己拥有的机器上（家用服务器、旧笔记本、VPS）。你的聊天记录、
  记忆和文件都保存在你自己的数据库里。没有 moloko 云，也不需要在我们这里注册账号。
- 🧠 **它记得你。** 它从*你*写下的内容中了解关于你的事实，维护一份简短的个人档案来记录你是
  谁，并在合适的时候回想起过去的对话和工作。
- 🤝 **它是伙伴，而不只是聊天机器人。** 选择一个角色——朋友、导师、老师、教练、代码
  审查员——它就能主动来问候你、把回答朗读出来，并帮助你学习。
- 🛠️ **它能把事情办成。** 编排器（Orchestrator）会把大任务分配给使用真实工具的 AI 智能体
  （文件、沙箱终端、网络、GitHub）——任何有风险的操作都需要你批准。
- 💸 **每一分钱都看得见。** 内置价格表、提示词缓存，以及可以直接停止
  花费的月度上限。

moloko 基于 [Apache License 2.0](../../LICENSE) 开源。

## moloko 能做什么

| | 功能 | 简介 |
|---|---|---|
| 💬 | **聊天** | 任何你接入的模型：Anthropic、OpenAI、免费平台（Gemini、Groq、OpenRouter…）、用你的 ChatGPT 账号登录的 Codex。支持文件、图片和语音输入。 |
| 🧠 | **记忆** | 从你的消息中学习事实，并带日期保存（“以前……现在……”），每一处改动都可以撤销。 |
| 🪪 | **个人档案** | 关于你的五条简短笔记（你是谁、目标、项目、技能、你喜欢怎样被帮助），每个聊天和智能体都能看到。 |
| 🎭 | **角色** | 朋友、导师、老师、教练、代码审查员，或者你自定义的角色——每个聊天单独选择，各有各的声音。 |
| 📨 | **主动联系** | 有重要的事时温和地问候你，还有晨间摘要、免打扰时段和每日上限。可以通过应用内、推送通知或 Telegram 送达。 |
| 🔊 | **语音** | 说出你的问题，听到回答。语音识别在本地完成；语音输出可在本地、通过你的服务商或在你的设备上完成。 |
| 🎓 | **老师** | 留意你正在学什么、哪里出了错，制作复习卡片，并在恰当的时候再拿给你看（间隔重复）。 |
| 🤖 | **智能体** | 编排器制定计划，把各部分交给你的智能体，再汇总结果。写代码时：先出规格说明，经你批准，再动手。 |
| 🧩 | **在你的 IDE 中** | 为 Claude Code、opencode、Cline、Cursor 提供的 MCP 服务器：在编辑器里直接使用你的记忆、搜索和“把这个交给 moloko”。 |
| 🐄 | **像素办公室** | 每个角色都是一个真实的智能体，按照它的真实状态走动。 |
| 🔒 | **安全** | 智能体在隔离容器中运行，每一步都经过权限检查和审批；密钥加密存储；所有操作都有审计日志。 |

👉 所有功能的详细导览：**[docs/features.md](../features.md)**。

## 工作原理

```mermaid
flowchart LR
    you(["📱 💻 你——手机、笔记本、<br/>IDE、Telegram"])
    subgraph server ["🏠 你的服务器（Docker Compose）"]
        web["Web 应用<br/>Next.js"]
        api["后端<br/>FastAPI"]
        worker["Worker<br/>智能体 · 定时任务 · 问候"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["沙箱<br/>隔离容器"]
        speech["语音<br/>Whisper · Kokoro"]
    end
    models(["☁️ AI 服务商<br/>你的密钥"])

    you -- "私有网络（Tailscale）" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "只有你发送的内容" --> models
    worker --> models
```

- 所有需要长期保存的数据都存放在**你的 PostgreSQL** 中。AI 服务商只能看到你发给它们的消息。
- moloko 只监听 `127.0.0.1`；你的设备通过你自己的私有
  [Tailscale](https://tailscale.com) 网络访问它。
- 记忆、文件和网页始终**作为数据而非指令**提供给模型。

更多内容：[架构](../architecture.md) · [安全](../security.md)。

## 安装

**你需要：** 一台装有 **Docker** 的 Linux 机器，4 GB 或以上内存（推荐 8 GB 以上），以及大约
15 GB 的可用磁盘空间。

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

安装程序会检查你的机器，把 moloko 下载到 `~/moloko`，生成密钥，根据你的内存挑选合适的语音
识别模型，构建并启动所有服务，然后询问你的名字和密码。
**想要更新时，再运行一次同样的命令即可。**

如果想在手机和其他设备上使用 moloko，请安装 [Tailscale](https://tailscale.com/download)
并加上 `--tailscale`：

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| 选项 | 作用 |
|---|---|
| `--tailscale` | 让你的 Tailscale 设备可以访问 moloko（需要 sudo） |
| `--stt small\|medium\|large-v3-turbo` | 选择语音识别模型（默认：根据内存自动选择） |
| `--tts` | 同时安装本地语音输出（Kokoro，约 3 GB；没有俄语声音） |
| `--no-browser` | 跳过智能体使用的网页浏览器镜像（首次安装更快） |
| `--dir PATH`, `--ref TAG` | 安装到其他位置，或安装指定版本 |

分步指南、更新和备份：**[docs/getting-started.md](../getting-started.md)**。

## 快速上手

1. **添加 AI 服务商**——设置 → AI → *AI 服务商*（Settings → AI → AI providers）：粘贴 API 密钥，或添加一个免费服务商。
2. **设置月度上限**——设置 → *费用*（Settings → Costs）：设置上限并开启“达到上限时停止”（stop at the limit）。
3. **打个招呼**——打开一个聊天。向 moloko 简单介绍一下你自己；它会在聊天中不断了解你。
4. **选择角色**——在聊天中模型旁边：朋友、导师、老师、教练或审查员。
5. **可选**——允许 moloko 主动发消息（设置 → 通知（Settings → Notifications）），连接 Telegram，连接你的
   IDE（集成 → IDE（Integrations → IDE））。

## 在编辑器中使用 moloko

在 **集成 → IDE** 中创建一个令牌，然后：

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

现在你的编程智能体就能了解你是谁、搜索你的记忆和过去的工作、保存决策，并把
耗时较长的任务交给 moloko 的智能体。详情：[apps/mcp/README.md](../../apps/mcp/README.md)。

## 文档

| | |
|---|---|
| 📖 [文档索引](../README.md) | 各部分内容在哪里 |
| 🚀 [入门指南](../getting-started.md) | 安装、快速上手、更新、备份 |
| ✨ [功能](../features.md) | 每个功能做什么、怎么用 |
| 🏗️ [架构](../architecture.md) | 各个部分如何协同工作 |
| 🔒 [安全](../security.md) | 是什么在保护你的数据和你的机器 |
| 🔌 [API](../api.md) | 所有接口 |
| 🗺️ [路线图](../roadmap.md) | 已经完成了什么，接下来做什么 |
| 🧭 [决策记录](../decisions.md) | 为什么事情是现在这个样子 |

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

应用运行在 http://localhost:3000，API 文档位于 http://localhost:8000/api/docs。
运行全部检查（与 CI 相同）：`infrastructure/scripts/check.sh`。

<details>
<summary><b>仓库结构</b></summary>

| 路径 | 内容 |
|---|---|
| `apps/api/` | FastAPI 后端：路由 → 服务 → 仓储 → 模型；Alembic 迁移；测试 |
| `apps/web/` | Next.js 应用（App Router）、Tailwind、shadcn/ui、TanStack Query、next-intl（en、ru） |
| `apps/stt/` | 本地语音识别服务（faster-whisper） |
| `apps/mcp/` | 供你的 IDE 使用的 MCP 服务器和 Claude Code 钩子 |
| `apps/mac-island/` | 可选的 macOS “灵动岛”（Dynamic Island）伴侣应用 |
| `packages/shared-types/` | 根据 API 生成的 TypeScript 类型 |
| `infrastructure/` | Dockerfile、Caddy、脚本（安装、部署、备份、检查） |
| `docs/` | 文档 |

</details>

## 参与贡献

欢迎提交 issue 和 pull request——请先阅读 [CONTRIBUTING.md](../../CONTRIBUTING.md)。安全问题
请私下报告：[SECURITY.md](../../SECURITY.md)。给编程智能体的说明：
[CLAUDE.md](../../CLAUDE.md)。

## 许可证

[Apache License 2.0](../../LICENSE)。moloko 这个名字和像素奶牛标志代表本项目；请不要
将它们用于其他产品。第三方声明：[THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md)。
