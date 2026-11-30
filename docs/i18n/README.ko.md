<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · **한국어** · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*이 문서는 번역본입니다. 영어 README와 다른 경우 영어 버전이 우선합니다.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — 초원의 픽셀 소" width="120" />

# moloko

**당신만의 컴퓨터에서 실행되는 나만의 AI 동반자이자 AI 오피스.**

당신을 기억하고, 친구, 멘토, 교사처럼 대화하며, 중요한 일이 생기면 먼저 메시지를 보내고, 백그라운드에서 실제로 일하는 AI 에이전트 팀을 운영합니다.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[설치](#설치) · [기능](#기능) · [작동 원리](#작동-원리) · [문서](docs/README.md) · [로드맵](docs/roadmap.md)

</div>

---

## moloko란 무엇인가

moloko는 당신이 소유한 머신(홈 서버, 구형 노트북, VPS)에서 실행됩니다. 대화, 기억, 파일은 모두 당신만의 데이터베이스에 저장됩니다. moloko 클라우드도, 계정도 없습니다.

| | |
|---|---|
| 🏠 | **당신의 것입니다.** 당신의 하드웨어에서 실행. 데이터는 당신의 PostgreSQL에 저장. |
| 🧠 | **기억합니다.** 당신이 작성한 내용에서 학습, 프로필 유지, 과거 대화 회상. |
| 🤝 | **동반자.** 친구, 멘토, 교사, 코치, 코드 리뷰어 — 당신에게 연락을 취함. |
| 🛠️ | **완수합니다.** 오케스트레이터가 큰 작업을 AI 에이전트에게 분할 — 위험한 작업은 당신의 승인이 필요. |
| 💸 | **투명합니다.** 기본 제공 가격, 프롬프트 캐싱, 월간 지출 제한. |

## 기능

| | 기능 | 간략 설명 |
|---|---|---|
| 💬 | **채팅** | 연결한 모든 모델 사용 가능: Anthropic, OpenAI, 무료 플랫폼(Gemini, Groq, OpenRouter…), ChatGPT 로그인 기반 Codex. 파일, 이미지, 음성 입력 지원. |
| 🧠 | **메모리** | 메시지에서 사실을 학습하고 날짜와 함께 저장("과거… 현재…"), 모든 변경 사항은 취소 가능. |
| 🪪 | **프로필** | 당신에 대한 5가지 짧은 메모(당신은 누구인가, 목표, 프로젝트, 기술, 도움받는 방식)가 모든 채팅과 에이전트에서 표시됨. |
| 🎭 | **역할** | 친구, 멘토, 교사, 코치, 코드 리뷰어, 또는 자신만의 역할 — 채팅별로 선택 가능, 각 역할은 고유한 음성 보유. |
| 📨 | **먼저 메시지 보내기** | 중요한 일이 있을 때 부드러운 확인, 아침 다이제스트, 조용한 시간, 일일 제한. 앱 내, 푸시 알림, 또는 Telegram. |
| 🔊 | **음성** | 질문을 음성으로 말하고 답을 듣기. 로컬 음성 인식; 음성 출력은 로컬, 제공자 또는 장치에서. |
| 🎓 | **교사** | 당신이 배우는 내용이나 틀린 부분을 인지하고, 복습 카드를 생성하며, 적절한 시점에 다시 제공(간격 반복). |
| 🤖 | **에이전트** | 오케스트레이터가 계획을 세우고, 당신의 에이전트에게 작업을 할당하고, 결과를 병합. 코드 작업의 경우: 사양서 작성 후, 당신의 승인 후, 작업 시작. |
| 🧩 | **IDE에서 사용** | Claude Code, opencode, Cline, Cursor용 MCP 서버: 에디터에서 직접 메모리, 검색, "moloko에 이 작업을 맡기기". |
| 🐄 | **픽셀 오피스** | 모든 캐릭터는 실제 에이전트이며, 실제 상태에 따라 이동합니다. |
| 🔒 | **안전** | 에이전트는 권한 확인과 승인을 통해 작동하며, 격리된 컨테이너에서 실행되고, 키는 암호화되며, 모든 작업은 감사 로그에 기록됩니다. |

👉 모든 기능 둘러보기: **[docs/features.md](docs/features.md)**.

## 작동 원리

```mermaid
flowchart LR
    you(["📱 💻 당신 — 휴대폰, 노트북,<br/>IDE, Telegram"])
    subgraph server ["🏠 당신의 서버 (Docker Compose)"]
        web["웹 앱<br/>Next.js"]
        api["백엔드<br/>FastAPI"]
        worker["워커<br/>에이전트 · 일정 · 확인"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["샌드박스<br/>격리된 컨테이너"]
        speech["음성<br/>Whisper · Kokoro"]
    end
    models(["☁️ AI 제공자<br/>당신의 키"])

    you -- "사설 네트워크 (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "당신이 전송한 것만" --> models
    worker --> models
```

- 모든 영구 데이터는 **당신의 PostgreSQL**에 저장됩니다. AI 제공자는 당신이 전송하는 메시지만 확인합니다.
- moloko는 `127.0.0.1`에서만 수신 대기하며, 당신의 기기는 사설 [Tailscale](https://tailscale.com) 네트워크를 통해 접속합니다.
- 메모리, 파일, 웹페이지는 항상 모델에게 **명령이 아닌 데이터**로 제공됩니다.

더 많은 정보: [아키텍처](docs/architecture.md) · [보안](docs/security.md).

## 기술 스택

| 계층 | 기술 |
|---|---|
| 백엔드 | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| 데이터베이스 | PostgreSQL + pgvector, Valkey (Redis 호환) |
| 프론트엔드 | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| 음성 | faster-whisper (STT), Kokoro (TTS, 선택 사항) |
| 에이전트 | ARQ 워커 큐, 오케스트레이터, 샌드박스 컨테이너 |
| IDE 통합 | MCP 서버 (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| 인프라 | Docker Compose, Caddy, Tailscale Serve |

## 설치

**필요 사항:** **Docker**가 설치된 Linux 머신, 메모리 4GB 이상 (8GB 이상 권장), 약 15GB의 디스크 여유 공간.

### 한 줄 설치

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

설치 스크립트가 머신을 확인하고, `~/moloko`에 moloko를 다운로드하며, 비밀을 생성하고, 메모리에 맞는 음성 모델을 선택하고, 모든 것을 빌드하고 시작하며, 당신의 이름과 비밀번호를 묻습니다. **같은 명령을 다시 실행하면 업데이트됩니다.**

### Tailscale 설치 (휴대폰 및 기타 기기용)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| 옵션 | 기능 |
|---|---|
| `--tailscale` | Tailscale 기기에서 moloko에 접근할 수 있도록 열기 (sudo 필요) |
| `--stt small\|medium\|large-v3-turbo` | 음성 인식 모델 선택 (기본값: 메모리에 따라) |
| `--tts` | 로컬 음성 출력도 설치 (Kokoro, ~3 GB; 러시아어 음성 없음) |
| `--no-browser` | 에이전트용 웹 브라우저 이미지 건너뛰기 (첫 설치 더 빠름) |
| `--yes` | 질문 없음; 소유자 계정은 나중에 직접 생성 |
| `--dir PATH`, `--ref TAG` | 다른 위치에 설치 또는 특정 버전 지정 |

단계별 가이드, 업데이트, 백업: **[docs/getting-started.md](docs/getting-started.md)**.

## 첫 번째 단계

1. **AI 제공자 추가** — 설정 → AI → *AI 제공자*: API 키 붙여넣기 또는 무료 제공자 추가.
2. **월간 제한 설정** — 설정 → *비용*: "제한 도달 시 중지" 옵션이 켜진 제한 설정.
3. **인사하기** — 채팅 열기. moloko에게 당신에 대해 조금 이야기하면, 대화하면서 학습합니다.
4. **역할 선택** — 채팅의 모델 옆에서: 친구, 멘토, 교사, 코치 또는 코드 리뷰어.
5. **선택 사항** — moloko에게 먼저 메시지 보내기 허용 (설정 → 알림), Telegram 연결, IDE 연결 (통합 → IDE).

## IDE에서 moloko 사용

**통합 → IDE**에서 토큰을 생성한 후:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

당신의 코딩 에이전트는 이제 당신이 누군지 읽고, 당신의 메모리와 과거 작업을 검색하며, 결정을 저장하고, 긴 작업을 moloko의 에이전트에게 맡길 수 있습니다. 세부사항: [apps/mcp/README.md](apps/mcp/README.md).

## 문서

| | |
|---|---|
| 📖 [문서 인덱스](docs/README.md) | 모든 문서 위치 |
| 🚀 [시작하기](docs/getting-started.md) | 설치, 첫 단계, 업데이트, 백업 |
| ✨ [기능](docs/features.md) | 각 기능의 설명과 사용 방법 |
| 🏗️ [아키텍처](docs/architecture.md) | 구성 요소 간의 관계 |
| 🔒 [보안](docs/security.md) | 데이터와 기기를 보호하는 내용 |
| 🔌 [API](docs/api.md) | 모든 엔드포인트 |
| 🗺️ [로드맵](docs/roadmap.md) | 완료된 내용과 향후 계획 |
| 🧭 [의사 결정](docs/decisions.md) | 이런 방식이 선택된 이유 |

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
# 다른 터미널에서, 저장소 루트에서:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

앱은 http://localhost:3000에서 열리며, API 문서는 http://localhost:8000/api/docs입니다.
모든 검사(CI가 실행하는 것): `infrastructure/scripts/check.sh`.

<details>
<summary><b>저장소 구조</b></summary>

| 경로 | 내용 |
|---|---|
| `apps/api/` | FastAPI 백엔드: 라우터 → 서비스 → 리포지토리 → 모델; Alembic 마이그레이션; 테스트 |
| `apps/web/` | Next.js 앱 (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | 로컬 음성 인식 서비스 (faster-whisper) |
| `apps/mcp/` | MCP 서버 및 Claude Code 후크 (IDE용) |
| `apps/mac-island/` | 선택 사항 macOS "Dynamic Island" 동반자 |
| `packages/shared-types/` | API에서 생성된 TypeScript 타입 |
| `infrastructure/` | Dockerfile, Caddy, 스크립트 (설치, 배포, 백업, 검사) |
| `docs/` | 문서 |

</details>

## 기여

이슈와 풀 리퀘스트는 환영합니다 — [CONTRIBUTING.md](CONTRIBUTING.md)에서 시작하세요. 보안 문제는 [SECURITY.md](SECURITY.md)로 개인적으로 보고해 주세요. 코딩 에이전트를 위한 메모: [CLAUDE.md](CLAUDE.md).

## 도움 받기

- 📖 **문서:** [docs/README.md](docs/README.md) — 전체 문서 인덱스
- 🐛 **버그 및 아이디어:** [이슈 열기](https://github.com/mmeirbek/moloko/issues)
- 🔒 **보안:** [SECURITY.md](SECURITY.md)를 통해 개인적으로 보고
- 💬 **토론:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## 라이선스

[Apache License 2.0](LICENSE). moloko 이름과 픽셀 소 로고는 이 프로젝트를 식별합니다. 다른 제품에 사용하지 마십시오. 서드파티 공지: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).