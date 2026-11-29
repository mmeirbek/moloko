<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · **한국어** · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*이 문서는 번역본입니다. 영어 README와 내용이 다르다면 영어 버전이 최신입니다.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — 초원 위의 픽셀 소" width="120" />

# moloko

**나만의 AI 동반자이자 AI 사무실 — 내 컴퓨터에서.**

당신을 기억하고, 친구·멘토·선생님처럼 대화하며, 중요한 순간에는 먼저 말을 걸어 옵니다.<br/>
그리고 뒤에서 실제 일을 해내는 AI 에이전트 팀을 운영합니다.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[설치](#설치) · [기능](#moloko가-하는-일) · [작동 방식](#작동-방식) · [문서](../README.md) · [로드맵](../roadmap.md)

</div>

---

## 왜 moloko인가

"개인용"이라는 AI 비서 대부분은 다른 누군가의 서버에 살면서, 대화가 바뀔 때마다 당신을 잊어버립니다.
moloko는 다릅니다.

- 🏠 **당신의 것입니다.** 홈 서버, 오래된 노트북, VPS처럼 당신이 가진 기기에서 실행됩니다. 대화,
  기억, 파일은 모두 당신의 데이터베이스에 남습니다. moloko 클라우드도, 저희 쪽 계정도 없습니다.
- 🧠 **기억합니다.** *당신*이 쓴 내용에서 당신에 관한 사실을 배우고, 당신이 어떤 사람인지 짧은 프로필로 정리하며,
  관련이 있을 때 지난 대화와 작업을 떠올립니다.
- 🤝 **단순한 챗봇이 아니라 동반자입니다.** 친구, 멘토, 선생님, 코치, 코드 리뷰어 중 역할을 고르면
  스스로 안부를 묻고, 답변을 소리 내어 읽어 주고, 공부를 도와줍니다.
- 🛠️ **일을 해냅니다.** 오케스트레이터가 큰 작업을 AI 에이전트들에게 나누어 주고, 에이전트는 실제 도구
  (파일, 샌드박스 터미널, 웹, GitHub)를 사용합니다. 위험할 수 있는 작업은 모두 당신의 승인을 받습니다.
- 💸 **한 푼까지 다 보입니다.** 내장된 가격표, 프롬프트 캐싱, 그리고 지출을 멈출 수 있는 월별 한도가 있습니다.

moloko는 [Apache License 2.0](../../LICENSE)에 따른 오픈 소스입니다.

## moloko가 하는 일

| | 기능 | 한마디로 |
|---|---|---|
| 💬 | **채팅** | 연결한 어떤 모델이든: Anthropic, OpenAI, 무료 플랫폼(Gemini, Groq, OpenRouter…), ChatGPT 로그인으로 쓰는 Codex. 파일, 사진, 음성 입력도 됩니다. |
| 🧠 | **기억** | 메시지에서 사실을 배우고 날짜와 함께 보관합니다("예전에는… 지금은…"). 모든 변경은 되돌릴 수 있습니다. |
| 🪪 | **프로필** | 당신에 관한 다섯 개의 짧은 메모(어떤 사람인지, 목표, 프로젝트, 기술, 원하는 도움 방식). 모든 대화와 에이전트가 이를 봅니다. |
| 🎭 | **역할** | 친구, 멘토, 선생님, 코치, 코드 리뷰어 또는 직접 만든 역할. 대화마다 고를 수 있고, 각자 고유한 목소리를 가집니다. |
| 📨 | **먼저 연락** | 중요한 일이 있을 때의 다정한 안부, 아침 요약, 방해 금지 시간, 하루 한도. 앱 안에서, 푸시 알림으로, 또는 Telegram으로. |
| 🔊 | **음성** | 말로 묻고, 귀로 답을 듣습니다. 음성 인식은 로컬에서, 음성 출력은 로컬·프로바이더·내 기기 중에서 선택합니다. |
| 🎓 | **선생님** | 당신이 배우고 있는 것이나 틀린 것을 알아차리고, 복습 카드를 만들어 알맞은 때에 다시 보여 줍니다(간격 반복). |
| 🤖 | **에이전트** | 오케스트레이터가 계획을 세우고, 일을 나누어 에이전트에게 맡긴 뒤 결과를 합칩니다. 코드라면 먼저 명세, 그다음 당신의 승인, 그리고 작업. |
| 🧩 | **IDE 안에서** | Claude Code, opencode, Cline, Cursor용 MCP 서버: 당신의 기억, 검색, "이건 moloko에게 맡기기"를 에디터에서 바로. |
| 🐄 | **픽셀 사무실** | 모든 캐릭터는 실제 에이전트이며, 실제 상태에 따라 움직입니다. |
| 🔒 | **안전** | 에이전트는 권한 확인과 승인을 거쳐 격리된 컨테이너 안에서 움직입니다. 키는 암호화되고, 모든 것이 감사 로그에 남습니다. |

👉 모든 기능을 둘러보는 가이드: **[docs/features.md](../features.md)**.

## 작동 방식

```mermaid
flowchart LR
    you(["📱 💻 당신 — 휴대폰, 노트북,<br/>IDE, Telegram"])
    subgraph server ["🏠 당신의 서버 (Docker Compose)"]
        web["웹 앱<br/>Next.js"]
        api["백엔드<br/>FastAPI"]
        worker["워커<br/>에이전트 · 일정 · 안부"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["샌드박스<br/>격리된 컨테이너"]
        speech["음성<br/>Whisper · Kokoro"]
    end
    models(["☁️ AI 프로바이더<br/>당신의 키"])

    you -- "사설 네트워크 (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "당신이 보낸 것만" --> models
    worker --> models
```

- 오래 보관되는 모든 데이터는 **당신의 PostgreSQL**에 있습니다. AI 프로바이더는 당신이 보낸 메시지만 봅니다.
- moloko는 `127.0.0.1`에서만 연결을 받습니다. 당신의 기기들은 사설
  [Tailscale](https://tailscale.com) 네트워크를 통해 접속합니다.
- 기억, 파일, 웹 페이지는 언제나 **지시가 아닌 데이터로** 모델에 전달됩니다.

더 보기: [아키텍처](../architecture.md) · [보안](../security.md).

## 설치

**필요한 것:** **Docker**가 설치된 Linux 기기, 4 GB 이상의 메모리(8 GB 이상 권장), 그리고 약
15 GB의 여유 디스크 공간.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

설치 프로그램은 기기를 확인하고, moloko를 `~/moloko`에 내려받고, 비밀 값을 생성하고, 메모리에 맞는 음성
모델을 고르고, 모든 것을 빌드해 실행한 뒤, 이름과 비밀번호를 묻습니다.
**업데이트하려면 같은 명령을 다시 실행하면 됩니다.**

휴대폰이나 다른 기기에서 moloko를 쓰려면 [Tailscale](https://tailscale.com/download)을 설치하고
`--tailscale`을 붙이세요.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| 옵션 | 하는 일 |
|---|---|
| `--tailscale` | moloko를 당신의 Tailscale 기기들에 열어 줍니다(sudo 필요) |
| `--stt small\|medium\|large-v3-turbo` | 음성 인식 모델을 고릅니다(기본값: 메모리에 따라) |
| `--tts` | 로컬 음성 출력도 설치합니다(Kokoro, 약 3 GB, 러시아어 음성 없음) |
| `--no-browser` | 에이전트용 웹 브라우저 이미지를 건너뜁니다(첫 설치가 더 빨라짐) |
| `--dir PATH`, `--ref TAG` | 다른 위치에, 또는 특정 버전으로 설치합니다 |

단계별 가이드, 업데이트, 백업: **[docs/getting-started.md](../getting-started.md)**.

## 첫걸음

1. **AI 프로바이더 추가** — 설정 → AI → *AI 프로바이더*(Settings → AI → AI providers): API 키를 붙여 넣거나 무료 프로바이더를 추가합니다.
2. **월별 한도 설정** — 설정 → *비용*(Settings → Costs): 한도를 정하고 "한도에서 중지"를 켭니다.
3. **인사하기** — 대화를 열어 보세요. moloko에게 자신에 대해 조금 이야기해 주세요. 대화할수록 배웁니다.
4. **역할 고르기** — 대화창의 모델 옆에서: 친구, 멘토, 선생님, 코치 또는 리뷰어.
5. **선택 사항** — moloko가 먼저 연락하게 하기(설정 → 알림(Settings → Notifications)), Telegram 연결, IDE
   연결(연동 → IDE(Integrations → IDE)).

## 에디터에서 쓰는 moloko

**연동 → IDE**에서 토큰을 만든 다음:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

이제 코딩 에이전트가 당신이 누구인지 읽고, 기억과 지난 작업을 검색하고, 결정 사항을 저장하고,
오래 걸리는 작업을 moloko의 에이전트에게 넘길 수 있습니다. 자세히: [apps/mcp/README.md](../../apps/mcp/README.md).

## 문서

| | |
|---|---|
| 📖 [문서 목차](../README.md) | 무엇이 어디에 있는지 |
| 🚀 [시작하기](../getting-started.md) | 설치, 첫걸음, 업데이트, 백업 |
| ✨ [기능](../features.md) | 각 기능이 하는 일과 사용법 |
| 🏗️ [아키텍처](../architecture.md) | 각 부분이 어떻게 맞물리는지 |
| 🔒 [보안](../security.md) | 당신의 데이터와 기기를 지키는 것들 |
| 🔌 [API](../api.md) | 모든 엔드포인트 |
| 🗺️ [로드맵](../roadmap.md) | 끝난 일과 다음에 할 일 |
| 🧭 [결정 사항](../decisions.md) | 왜 지금의 모습이 되었는지 |

## 개발

Docker, Node.js 22, [uv](https://docs.astral.sh/uv/)가 필요합니다.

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

앱은 http://localhost:3000에서, API 문서는 http://localhost:8000/api/docs에서 열립니다.
모든 검사(CI가 실행하는 것): `infrastructure/scripts/check.sh`.

<details>
<summary><b>저장소 구조</b></summary>

| 경로 | 들어 있는 것 |
|---|---|
| `apps/api/` | FastAPI 백엔드: 라우터 → 서비스 → 리포지토리 → 모델, Alembic 마이그레이션, 테스트 |
| `apps/web/` | Next.js 앱(App Router), Tailwind, shadcn/ui, TanStack Query, next-intl(en, ru) |
| `apps/stt/` | 로컬 음성 인식 서비스(faster-whisper) |
| `apps/mcp/` | IDE용 MCP 서버와 Claude Code 훅 |
| `apps/mac-island/` | 선택 사항인 macOS "Dynamic Island" 동반 앱 |
| `packages/shared-types/` | API에서 생성한 TypeScript 타입 |
| `infrastructure/` | Dockerfile, Caddy, 스크립트(설치, 배포, 백업, 검사) |
| `docs/` | 문서 |

</details>

## 기여하기

이슈와 풀 리퀘스트를 환영합니다. [CONTRIBUTING.md](../../CONTRIBUTING.md)부터 읽어 주세요.
보안 문제는 비공개로 알려 주세요: [SECURITY.md](../../SECURITY.md). 코딩 에이전트를 위한 메모:
[CLAUDE.md](../../CLAUDE.md).

## 라이선스

[Apache License 2.0](../../LICENSE). moloko라는 이름과 픽셀 소 로고는 이 프로젝트를 나타냅니다.
다른 제품에는 사용하지 말아 주세요. 서드파티 고지: [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).
