<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · **한국어** · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*이 문서는 번역본입니다. 영어 README와 내용이 다르면 영어 버전이 최신입니다.*

# moloko

**나만의 AI 동반자이자 AI 오피스를, 내 컴퓨터에서.** moloko는 여러분과 대화하고, 여러분에게 중요한 것을
기억하며, 백그라운드에서 실제 업무를 처리하는 AI 에이전트 팀을 운영합니다: 리서치, 코딩, 리뷰, 번역.
모든 것은 여러분이 소유한 머신에서 실행되며, 프라이빗 네트워크를 통해 휴대폰과 노트북에서 접속합니다.

moloko는 오픈 소스(Apache-2.0)이며 셀프 호스팅 방식입니다. moloko 클라우드도 없고, 저희 쪽에 계정을 만들 필요도
없습니다. AI 제공자 키는 직접 가져오거나 무료 제공자를 사용하면 되며, 모든 호출에 드는 비용을 확인할 수 있습니다.

## 현재 제공하는 기능

- **채팅**: 연결한 어떤 모델과도 대화할 수 있습니다. Anthropic, OpenAI, 무료 플랫폼(Gemini, Groq, OpenRouter
  등), 또는 ChatGPT 로그인으로 사용하는 Codex. 스트리밍, 기록, 파일과 이미지, 음성 입력을 지원합니다.
- **메모리**: 여러분에 대한 고정된 사실, 긴 대화의 누적 요약, 지난 모든 채팅·작업·파일에 대한 통합 검색.
  메모리는 항상 데이터로 모델에 전달되며, 절대 지시로 전달되지 않습니다.
- **에이전트**: 오케스트레이터가 큰 작업을 임시 도우미들에게 나눠 줍니다. 여러분의 상설 에이전트는 각자 고유한
  모델, 지시, 메모리, 도구, 월 예산을 가집니다.
- **권한 검사가 있는 도구**: 파일, 격리된 Docker 샌드박스 안의 터미널, 웹, 브라우저, GitHub, MCP 서버.
  위험한 작업은 여러분의 승인을 기다리며, 모든 것이 감사 로그에 기록됩니다.
- **픽셀 오피스**: 모든 캐릭터가 실제 에이전트이며, 실제 상태에 따라 움직입니다.
- **어디서나 작동**: 노트북에서 작업을 시작하고 휴대폰에서 완료되는 것을 지켜보세요(설치 가능한 웹 앱,
  푸시 알림).
- **비용 관리**: 내장 가격표, 프롬프트 캐싱, 지출을 멈출 수 있는 월 한도.
- **로컬 음성 인식**(CPU에서 실행되는 Whisper): 오디오를 어디에도 보내지 않는 음성 입력.

다음 예정([로드맵](../roadmap.md)): moloko가 여러분에 대한 사실을 스스로 학습하고, 직접 관리하는 프로필을 유지하며,
역할(친구, 멘토, 선생님, 코치)을 맡고, 중요할 때는 먼저 말을 걸고, 음성으로 답하며, 간격 반복으로 학습을 돕고,
MCP 서버로서 IDE에 연결됩니다.

## 설치

**Docker**가 설치된 Linux 머신(홈 서버, 오래된 노트북 또는 VPS), 4 GB 이상의 메모리(8 GB 이상 권장),
약 15 GB의 여유 디스크 공간이 필요합니다.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

설치 프로그램은 머신을 점검하고, moloko를 `~/moloko`에 내려받고, 시크릿을 생성하고, 메모리에 맞는 음성 모델을
고르고, 모든 것을 빌드해 시작한 뒤, 소유자 이름과 비밀번호를 묻습니다.
업데이트하려면 같은 명령을 다시 실행하세요.

휴대폰과 다른 기기에서 moloko를 사용하려면 [Tailscale](https://tailscale.com/download)을 설치하고
`--tailscale`을 추가하세요:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

기타 옵션: `--stt small|medium|large-v3-turbo`, `--no-browser`, `--dir PATH`, `--ref TAG`.
자세한 가이드(Ubuntu와 Manjaro, 백업, 접근 규칙): [docs/deployment.md](../deployment.md).

설치 후: **설정 → AI 제공자**(Settings → AI providers)를 열어 키(또는 무료 제공자)를 추가한 다음,
**설정 → 비용**(Settings → Costs)에서 월 한도를 설정하고 "한도에서 중지(stop at the limit)"를 선택하세요.

## 개인정보 보호와 안전

- 데이터는 여러분 머신의 PostgreSQL 데이터베이스에 머뭅니다. 모델 제공자는 여러분이 보낸 내용만 볼 수
  있습니다.
- moloko는 `127.0.0.1`에서만 수신합니다. 원격 접속은 여러분의 프라이빗 Tailscale 네트워크를 통해 이루어집니다.
- 에이전트는 제한이 걸린 격리된 컨테이너에서 명령을 실행합니다. API 키는 암호화되며 브라우저에 절대 전달되지
  않습니다.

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
모든 검사(CI가 실행하는 것): `infrastructure/scripts/check.sh`. 코딩 에이전트를 위한 노트: [CLAUDE.md](../../CLAUDE.md).

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## 문서

[아키텍처](../architecture.md) · [API](../api.md) · [데이터베이스](../database.md) ·
[보안](../security.md) · [배포](../deployment.md) · [설계 결정](../decisions.md) ·
[로드맵](../roadmap.md) · [외부 저장소](../external-repositories.md) ·
[서드파티 라이선스](../../THIRD_PARTY_NOTICES.md)

## 기여하기

이슈와 풀 리퀘스트를 환영합니다: [CONTRIBUTING.md](../../CONTRIBUTING.md)를 참고하세요. 보안 문제는 비공개로
제보해 주세요: [SECURITY.md](../../SECURITY.md)를 참고하세요.

## 라이선스

[Apache License 2.0](../../LICENSE). moloko라는 이름과 픽셀 소 로고는 이 프로젝트를 나타냅니다. 다른 제품에는
사용하지 말아 주세요.
