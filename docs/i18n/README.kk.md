<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · **Қазақша** · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Бұл — аударма; егер ол ағылшынша README-ден өзгеше болса, ағылшынша нұсқасы өзекті болып саналады.*

# moloko

**Өз компьютеріңіздегі жеке ЖИ-серігіңіз бен ЖИ-кеңсеңіз.** moloko сізбен сөйлеседі, сіз үшін
маңыздысын есте сақтайды және фондық режимде нақты жұмыс атқаратын ЖИ-агенттер командасын басқарады:
зерттеу, код, ревью, аударма. Барлығы өзіңізге тиесілі машинада жұмыс істейді; оған телефоннан және
ноутбуктан жеке желіңіз арқылы қосыласыз.

moloko — ашық бастапқы кодты (Apache-2.0) және өзіңіз орналастыратын жоба: moloko бұлты да, бізде
тіркелгі де жоқ. Өз ЖИ-провайдер кілттеріңізді немесе тегін провайдерлерді пайдаланасыз және әрбір
шақырудың қанша тұратынын көресіз.

## Қазір не істей алады

- Кез келген қосылған модельмен **чат**: Anthropic, OpenAI, тегін платформалар (Gemini, Groq,
  OpenRouter және т.б.) немесе ChatGPT аккаунтыңыз арқылы кіретін Codex. Ағынды шығару, тарих,
  файлдар мен суреттер, дауыспен енгізу.
- **Жады**: сіз туралы бекітілген деректер, ұзақ чаттардың ағымдағы қорытындысы және бұрынғы барлық
  чаттар, тапсырмалар мен файлдар бойынша іздеу. Жады модельдерге әрқашан нұсқау ретінде емес, дерек
  ретінде беріледі.
- **Агенттер**: Оркестратор үлкен тапсырманы уақытша көмекшілер арасында бөледі; тұрақты
  агенттеріңіздің өз моделі, нұсқаулары, жадысы, құралдары және айлық бюджеті бар.
- **Рұқсаттарды тексеретін құралдар**: файлдар, оқшауланған Docker құмсалғышындағы терминал, веб,
  браузер, GitHub және MCP серверлері. Тәуекелді әрекеттер сіздің мақұлдауыңызды күтеді; бәрі аудит
  журналына жазылады.
- **Пиксельді кеңсе**: әр кейіпкер — нақты агент және өзінің шынайы күйіне сәйкес қозғалады.
- **Барлық жерде жұмыс істейді**: тапсырманы ноутбукта бастап, оның аяқталуын телефоннан бақылаңыз
  (орнатылатын веб-қосымша, push-хабарландырулар).
- **Шығындар бақылауда**: кірістірілген бағалар, промпттарды кэштеу, шығынды тоқтата алатын айлық
  лимит.
- **Сөйлеуді жергілікті тану** (сіздің CPU-дағы Whisper): аудионы ешқайда жібермей дауыспен енгізу.

Алдағы жоспарлар ([жол картасы](../roadmap.md)): moloko сіз туралы деректерді өзі үйренеді, өзі
жүргізетін профиль ұстайды, рөлдерді (дос, тәлімгер, мұғалім, коуч) атқарады, маңызды кезде бірінші
болып жазады, дауыспен жауап береді, аралық қайталау арқылы оқуға көмектеседі және IDE-ңізге MCP
сервері ретінде қосылады.

## Орнату

Сізге **Docker** орнатылған, жады кемінде 4 ГБ (8 ГБ және одан көп ұсынылады) және дискіде шамамен
15 ГБ бос орны бар Linux машинасы (үй сервері, ескі ноутбук немесе VPS) қажет.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Орнатушы машинаңызды тексереді, moloko-ны `~/moloko` ішіне жүктейді, құпияларды генерациялайды, жады
көлеміңізге сай сөйлеуді тану моделін таңдайды, барлығын құрастырып іске қосады, содан кейін иесінің
атын және құпиясөзін сұрайды. Жаңарту үшін сол команданы қайта іске қосыңыз.

moloko-ны телефоннан және басқа құрылғылардан пайдалану үшін
[Tailscale](https://tailscale.com/download) орнатып, `--tailscale` қосыңыз:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

Басқа параметрлер: `--stt small|medium|large-v3-turbo`, `--no-browser`, `--dir PATH`, `--ref TAG`.
Толық нұсқаулық (Ubuntu және Manjaro, сақтық көшірмелер, қолжетімділік ережелері):
[docs/deployment.md](../deployment.md).

Орнатқаннан кейін **Баптаулар → ЖИ-провайдерлер** (**Settings → AI providers**) бөлімін ашып, кілт
(немесе тегін провайдер) қосыңыз, содан кейін **Баптаулар → Шығындар** (**Settings → Costs**) бөлімінде
«лимитке жеткенде тоқтату» ("stop at the limit") опциясымен айлық лимит орнатыңыз.

## Құпиялылық және қауіпсіздік

- Деректеріңіз машинаңыздағы өз PostgreSQL дерекқорыңызда қалады. Модель провайдерлері тек сіз
  жіберген нәрсені ғана көреді.
- moloko тек `127.0.0.1` мекенжайын тыңдайды. Қашықтан қол жеткізу жеке Tailscale желіңіз арқылы
  жүзеге асады.
- Агенттер командаларды шектеулері бар оқшауланған контейнерлерде орындайды; API кілттері
  шифрланған түрде сақталады және ешқашан браузерге жетпейді.

## Әзірлеу

Сізге Docker, Node.js 22 және [uv](https://docs.astral.sh/uv/) қажет.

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

Қосымша http://localhost:3000 мекенжайында, API құжаттамасы http://localhost:8000/api/docs
мекенжайында ашылады. Барлық тексерулер (CI іске қосатыны): `infrastructure/scripts/check.sh`. Код
жазатын ЖИ-агенттерге арналған жазбалар: [CLAUDE.md](../../CLAUDE.md).

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## Құжаттама

[Архитектура](../architecture.md) · [API](../api.md) · [Дерекқор](../database.md) ·
[Қауіпсіздік](../security.md) · [Орналастыру](../deployment.md) · [Шешімдер](../decisions.md) ·
[Жол картасы](../roadmap.md) · [Сыртқы репозиторийлер](../external-repositories.md) ·
[Үшінші тарап лицензиялары](../../THIRD_PARTY_NOTICES.md)

## Үлес қосу

Issues және pull requests қабылданады: [CONTRIBUTING.md](../../CONTRIBUTING.md) қараңыз. Қауіпсіздік
мәселелері туралы жеке хабарлаңыз: [SECURITY.md](../../SECURITY.md) қараңыз.

## Лицензия

[Apache License 2.0](../../LICENSE). moloko атауы мен пиксельді сиыр логотипі осы жобаны білдіреді;
оларды басқа өнім үшін пайдаланбауыңызды сұраймыз.
