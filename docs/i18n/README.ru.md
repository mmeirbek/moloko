<!-- i18n:langbar -->
[English](../../README.md) · **Русский** · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Это перевод; если он расходится с английским README, актуальна английская версия.*

# moloko

**Ваш собственный ИИ-компаньон и ИИ-офис на вашем собственном компьютере.** moloko общается с вами,
запоминает то, что для вас важно, и управляет командой ИИ-агентов, которые в фоне выполняют настоящую
работу: исследования, код, ревью, переводы. Всё работает на машине, которая принадлежит вам; вы
подключаетесь к ней с телефона и ноутбука через свою частную сеть.

moloko — проект с открытым исходным кодом (Apache-2.0), который вы размещаете у себя: никакого облака
moloko и никакой учётной записи у нас. Вы используете собственные ключи ИИ-провайдеров или бесплатных
провайдеров и видите, сколько стоит каждый вызов.

## Что умеет уже сейчас

- **Чат** с любой подключённой моделью: Anthropic, OpenAI, бесплатные платформы (Gemini, Groq,
  OpenRouter и другие) или Codex со входом через ваш аккаунт ChatGPT. Потоковый вывод, история, файлы
  и изображения, голосовой ввод.
- **Память**: закреплённые факты о вас, текущая сводка длинных чатов и поиск по всем прошлым чатам,
  задачам и файлам. Память всегда передаётся моделям как данные, а не как инструкции.
- **Агенты**: Оркестратор делит большую задачу между временными помощниками; у ваших постоянных
  агентов есть своя модель, инструкции, память, инструменты и месячный бюджет.
- **Инструменты с проверкой разрешений**: файлы, терминал в изолированной песочнице Docker, веб,
  браузер, GitHub и MCP-серверы. Рискованные действия ждут вашего одобрения; всё записывается в журнал
  аудита.
- **Пиксельный офис**: каждый персонаж — настоящий агент и двигается в соответствии со своим реальным
  состоянием.
- **Работает везде**: начните задачу на ноутбуке и посмотрите, как она завершится, на телефоне
  (устанавливаемое веб-приложение, push-уведомления).
- **Расходы под контролем**: встроенные цены, кэширование промптов, месячный лимит, который может
  остановить траты.
- **Локальное распознавание речи** (Whisper на вашем CPU): голосовой ввод без отправки аудио куда-либо.

Дальше в планах ([дорожная карта](../roadmap.md)): moloko будет сам узнавать факты о вас, вести
профиль, который поддерживает самостоятельно, брать на себя роли (друг, наставник, учитель, коуч),
писать первым, когда это важно, отвечать голосом, помогать учиться с интервальными повторениями и
подключаться к вашей IDE как MCP-сервер.

## Установка

Понадобится Linux-машина (домашний сервер, старый ноутбук или VPS) с **Docker**, от 4 ГБ памяти
(рекомендуется 8 ГБ и больше) и примерно 15 ГБ свободного места на диске.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Установщик проверяет вашу машину, скачивает moloko в `~/moloko`, генерирует секреты, подбирает модель
распознавания речи под объём вашей памяти, собирает и запускает всё, а затем спрашивает имя и пароль
владельца. Чтобы обновиться, запустите ту же команду ещё раз.

Чтобы пользоваться moloko с телефона и других устройств, установите
[Tailscale](https://tailscale.com/download) и добавьте `--tailscale`:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

Другие параметры: `--stt small|medium|large-v3-turbo`, `--no-browser`, `--dir PATH`, `--ref TAG`.
Подробное руководство (Ubuntu и Manjaro, резервные копии, правила доступа):
[docs/deployment.md](../deployment.md).

После установки откройте **Настройки → ИИ-провайдеры** (**Settings → AI providers**) и добавьте ключ
(или бесплатного провайдера), затем **Настройки → Расходы** (**Settings → Costs**) и задайте месячный
лимит с опцией «остановиться при достижении лимита» ("stop at the limit").

## Приватность и безопасность

- Ваши данные остаются в вашей базе PostgreSQL на вашей машине. Провайдеры моделей видят только то,
  что вы им отправляете.
- moloko слушает только `127.0.0.1`. Удалённый доступ идёт через вашу частную сеть Tailscale.
- Агенты выполняют команды в изолированных контейнерах с ограничениями; API-ключи хранятся в
  зашифрованном виде и никогда не попадают в браузер.

## Разработка

Понадобятся Docker, Node.js 22 и [uv](https://docs.astral.sh/uv/).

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

Приложение открывается на http://localhost:3000, документация API — на http://localhost:8000/api/docs.
Все проверки (то же, что запускает CI): `infrastructure/scripts/check.sh`. Заметки для ИИ-агентов,
пишущих код: [CLAUDE.md](../../CLAUDE.md).

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## Документация

[Архитектура](../architecture.md) · [API](../api.md) · [База данных](../database.md) ·
[Безопасность](../security.md) · [Развёртывание](../deployment.md) · [Решения](../decisions.md) ·
[Дорожная карта](../roadmap.md) · [Внешние репозитории](../external-repositories.md) ·
[Сторонние лицензии](../../THIRD_PARTY_NOTICES.md)

## Участие в разработке

Issues и pull requests приветствуются: см. [CONTRIBUTING.md](../../CONTRIBUTING.md). О проблемах
безопасности сообщайте приватно: см. [SECURITY.md](../../SECURITY.md).

## Лицензия

[Apache License 2.0](../../LICENSE). Название moloko и логотип с пиксельной коровой обозначают этот
проект; пожалуйста, не используйте их для другого продукта.
