<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · **Қазақша** · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Бұл аударма; егер ол ағылшынREADME-ден бөлек болса, ағылшын нұсхасы дұрыс болып танылады.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — тасақ청р шөлдегі пиксель есігінің сүрөті" width="120" />

# moloko

**Өзіңіздің computing жүйеңізде — өз қалаңызға дейінгі ИИ-сөйлесуші және ИИ-әріптес.**

Сізді енгізеді, достыңыз, мұғаліңыз немесе оқытушыңыз сұрағына дейінгі сөйлеседі, маңызды болған кезде алғаңызға жазады және фонда ыңғайлы жұмыс істейтін ИИ-агенттер тобын басқарады.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[Орнату](#орнату) · [Ұмудалылық](#ұмудалылық) · [Қаншалай істейді](#қаншалай-истейді) · [Қолданбалар](docs/README.md) · [Жолхаттама](docs/roadmap.md)

</div>

---

## moloko не

moloko сіздің желіңізде істейді — үй сервер, ескі ноутбук немесе VPS. Сіздің сөйлесу, hatıраңыз және файлдар өзіңіздің дерекқорында сақталады. moloko bulutында joq және bizбен ештеме аккаунт жоq.

| | |
|---|---|
| 🏠 | **Әл сіздің.** Өз желіңізде істейді. Деректер сіздің өз PostgreSQL-інде сақталады. moloko bulutында joq және bizбен аккаунт жоq. |
| 🧠 | **Ояласады.** Сіз жазған нәрселернен сіз туралы факттерді оқип алады, сіз кім eńініңіз туралы қысқа профиль сақтайды, проходяған сөйлесулер мен жұмыстың түгеніңізге енгізеді. |
| 🤝 | **Ұжын, chat-bot-deen ерекше.** Рөлді таңдаңыз: достыңыз, мұғаліңыз, оқытушыңыз, коучңыз немесе код рецензентіңіз — және ол сізбен өзінен-өзі тегісуі, жауаптарды оңылымен оқып көрсету және үйренгіңізге ыңғайлау мүмкін. |
| 🛠️ | **Жұмысты аяқтауға ыңғайлау.** Оркестратор ыңғайлы жұмыс бөлінінге бөлеп, ИИ-агенттерге жібереді — және ешбір rіскікті әрекетке сіздің рұқсатыңыз керек. |
| 💸 | **Барсыңызды жазыңыз.** Ұстап-қалу, жасау және тұрақты лимитіңіз бар, төлемді тоқтатуға ыңғайлау. |

## Ұмудалылықтар

| | Ұмудалылық | Кісіне дейінгі |
|---|---|---|
| 💬 | **Сөйлесу** | Пайдалану modelosіңізді қосыңыз: Anthropic, OpenAI, табыс талаптары (Gemini, Groq, OpenRouter…), Codex сіздің ChatGPT беріңізге. Файлдар, рәсіми, дауыстыңыз eнгізу. |
| 🧠 | **Хатыра** | Сіздің хабарламалардың eңгізіліп оларға әрине ықпал ететін факттерді ыңғайлау, оларға тариplik baylataraly, әрбір өзгерісті қайтару мүмкін. |
| 🪪 | **Профиль** | Beş qysqa esertі (кім eńіңіз, мақсаттарыңыз, процесс, дағдарлама, қалай ыңғайлау керек) — бар сөйлесулер және агенттергеңізде енік. |
| 🎭 | **Рөлдер** | Достыңыз, мұғаліңыз, оқытушыңыз, коучңыз, код рецензентіңіз, немесе өзініздіңіңіз — әр сөйлесу үшін таңдау, әрбір шолғысының өзгөсі жоq. |
| 📨 | **Алғаңызға жасау** | Маңызды болған кезде тезірек хабарласу, сақтану, ыңғайлы уақыт, күн барысаңыз, сөйлесуде, пішapteмеде негiзде. |
| 🔊 | **Дауыс** | Сұрағыңызды сөyleңіз, жауапты жылтырыңыз. Халықара дауыстыңызды өңдеу, speech-tarkTY tanuan |
| 🎓 | **Оқытушы** | Нәрсе үйренудегiңізді есептейді, ыңғайланып ыңғайлауға ыңғайласады және тізбектің оң тартылу uаqytында қайтару |
| 🤖 | **Агенттер** | Оркестратор жоспар жасайды, төменгі бөлімдерді агенттерге бөліп, нәтижені біреді. Код үшін: алғаше тапсырыстыңбе, сіздің өзгерісіңіз, кейінгі жұмыс. |
| 🧩 | **IDE-де** | Claude Code, opencode, Cline, Cursor үшін MCP сервер: hatıраңыз, izdenýıңыз және «moloko-ға беріңіз» 리ток�іңізде. |
| 🐄 | **Пиксель кабинеті** | Әрбір шағаныңыз — ыңғайлы агент, оның сый 이유는menu. |
| 🔒 | **Қауіпсіздік** | Агенттерге rұқсат және tasdikлеу қажет, оқсау сәлдердегі, iltiza, ыңғайлау ыңғайлау, барлығы есептеу жазылу. |

👉 Бар ұмудалылықтарға выберите: **[docs/features.md](docs/features.md)**.

## Қаншалай істейді

```mermaid
flowchart LR
    you(["📱 💻 Сіз — телефон, ноутбук,<br/>IDE, Telegram"])
    subgraph server ["🏠 Сіздің серверіңіз (Docker Compose)"]
        web["Веб-ilесі Next.js"]
        api["Бекенд FastAPI"]
        worker["Жұмысшы агенттер · шалқырулар · тиісінше"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Бөлек шектелген контейнерлер"]
        speech["Тіл Whisper · Kokoro"]
    end
    models(["☁️ ИИ-мақсаттар сіздің кілтіңіз"])

    you -- "жабық тіл Tailscale" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "сына кілтіңіздің ыңғайлануы" --> models
    worker --> models
```

- Бар ыңғайлау сіздің PostgreSQL-інде сақталады. ИИ-модельдер сізге ноятын шектеміңізде ыңғайлау үшін.
- moloko 127.0.0.1 де тастау, және сіздің құрылғаңыз Tailscale негізінде.
- Hatıра, файлдар және веб-беттерmodels-ға ноятыңыздыңыз eңгізіліп оларға әрине беріледі.

Өңірекке: [архитектура](../architecture.md) · [қауіпсіздік](../security.md).

## Технология стектері

| Дәгейре | Технология |
|---|---|
| Бекенд | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| Дерекқор | PostgreSQL + pgvector, Valkey (Redis-мен таңбаланған) |
| Браузер | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| Дауыс | faster-whisper (STT), Kokoro (TTS, ерекше) |
| Агенттер | ARQ жұмысшы және жасау, агенттер, бөлек шектелген контейнерлер |
| IDE интеграциясы | MCP сервер (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| Инфраструктура | Docker Compose, Caddy, Tailscale Serve |

## Орнату

**Қажет:** Linux-дің сервері Docker, 4 ГБ және одан көп онды (8 ГБ+ міндетті) және 15 ГБ бос орын.

### Бір командамен орнату

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Орнату сіздің жүйенің талдауын салатып, даудар алынады, сәдімен таңдау, іске қосылу және сіздің атыңыз және паролиңізді сұрайды. **Оң updating үшін bularіна.**

### Tailscale-мен орнату (телефон және басқа құрылғалар үшін)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Параметр | Нәтиже |
|---|---|
| `--tailscale` | Tailscale-мен باıldы құрылғаларға ыңғайлау (sudo керек) |
| `--stt small\|medium\|large-v3-turbo` | Сөйлесу модельін таңдау (tamen tamen-inen ыңғайлау) |
| `--tts` | Kokoro, ~3 ГБ (Oryntysyz рус tilі) |
| `--no-browser` | веб-бағалу сан және сөздерін өткізу (тезірек) |
| `--yes` | ешбір сұрақ соы, жеке аккаунт түренді жасау |
| `--dir PATH`, `--ref TAG` | BASE-ке бул жасау немесе жол төмен |

Өңірекке: [docs/getting-started.md](docs/getting-started.md).

## Алғашқы әдімдер

1. **ИИ-модельдер қосыңыз** — PARAMETR → ИИ → *ИИ-модельдер*: API-ілтіңізді қосу нәмересіне басу.
2. **Ай төмен лимитін орнату** — PARAMETR → *Төмендер*: төмен лимитін "stop at the limit" орнату.
3. **Әлірнгіңізді басу** — сөйлесуін аштыңыз. moloko-ға өзіңіз туралы qısqasyңызды аңыраңыз; ол оқыла береді.
4. **Рөлді таңдаңыз** — models keleyinyede: достыңыз, мұғаліңыз, оқытушыңыз, коучңыз немесе код рецензентіңіз.
5. **Ерекше** — moloko-ға aldyndaygyẇ рұқсатыңызды беріңіз (PARAMETR → Hatırlatmalar), Telegram-ді қосыңыз, IDE-ге қосыңыз (Integrations → IDE).

## IDE-ге moloko qosu

IDE 통합ды орнату, кейін:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

coding agent-іңіз sizdiñ hÁRk_INI jogaraban, moloko-ға berilgegen jol tippedi.

## Қолданбалар

| | |
|---|---|
| 📖 [Қолданбаларyndex](docs/README.md) | барлығы бар |
| 🚀 [Басқару](docs/getting-started.md) | Орнату, алғашқы әдімдер, updating, резерв |
| ✨ [Ұмудалылықтар](docs/features.md) | bar_uaq_sarynysaly |
| 🏗️ [Архитектура](docs/architecture.md) | bar_bemustudysaly |
| 🔒 [Қауіпсіздік](docs/security.md) | barmuyksaly |
| 🔌 [API](docs/api.md) | bar_bemustudysaly |
| 🗺️ [Жолхаттама](docs/roadmap.md) | bar_bemustudysaly |
| 🧭 [Шешімдер](docs/decisions.md) | bar_bemustudysaly |

## Жасау

Docker, Node.js 22 және [uv](https://docs.astral.sh/uv/) керек.

```bash
npm ci
infrastructure/scripts/init-env.sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
cd apps/api && cp .env.example .env   # put POSTGRES_PASSWORD from ../../.env into it
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-owner --username dev
uv run uvicorn app.main:create_app --factory --reload --port 8000
# басқа терминалда, репозиториңіздің ортасында:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

tpl-ін ашу үшін http://localhost:3000, API-нің套масалары http://localhost:8000/api/docs.
Bar_жоктау `infrastructure/scripts/check.sh`.

<details>
<summary><b>Репозиториңің қалауы</b></summary>

| Параметр | Нәтиже |
|---|---|
| `apps/api/` | FastAPI бекенд: роутерлер → қызметтер → репозиторлер → жасау; Alembic migrations; тесттер |
| `apps/web/` | Next.js App Router, Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | сөйлесу тану қызметі (faster-whisper) |
| `apps/mcp/` | MCP сервер және Claude Code толуы IDEңізге |
| `apps/mac-island/` | macOS үшін "Dynamic Island" |
| `packages/shared-types/` | API-нің TypeScript түнгілері |
| `infrastructure/` | Dockerfiles, Caddy, скриптер (орнату, деплой, резерв, тексерулер) |
| `docs/` | Қолданбалар |

</details>

## Қатысу

Хабарламалар және Pull Request-терға ыңғайлау — [CONTRIBUTING.md](CONTRIBUTING.md) арқылы бастаңыз. Қауіпсіздік мәселелерінің үшін: [SECURITY.md](SECURITY.md). 코딩 агенттері үшін: [CLAUDE.md](CLAUDE.md).

## Көмек алу

- 📖 **Қолданбалар:** [docs/README.md](docs/README.md) — бар қолданбалардың сүйектігі
- 🐛 **Қате және ойға сілтеме:** [Open an issue](https://github.com/mmeirbek/moloko/issues)
- 🔒 **Қауіпсіздік:** [SECURITY.md](SECURITY.md) арқылы privat qalyngyzdy aǵyrtıngyz
- 💬 **Сөйлесу:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## Лицензия

[Apache License 2.0](LICENSE). moloko атауы және пиксель есігінің сүрөті осы жOBЗНЕң атыңыздыңызға дейінгі төлемін көрсетеді; әрбір нәрсеге дейін істiруге болмайды. Third-party notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).