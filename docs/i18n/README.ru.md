<!-- i18n:langbar -->
[English](../../README.md) · **Русский** · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Это перевод; если он расходится с английским README, актуальна английская версия.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — пиксельная корова на лугу" width="120" />

# moloko

**Ваш собственный ИИ-компаньон и ИИ-офис — на вашем собственном компьютере.**

Он помнит вас, общается с вами как друг, наставник или учитель, пишет первым, когда это важно,
и руководит командой ИИ-агентов, которые в фоне делают настоящую работу.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[Установка](#установка) · [Возможности](#возможности) · [Как это работает](#как-это-работает) · [Документация](../README.md) · [Дорожная карта](../roadmap.md)

</div>

---

## Что такое moloko

moloko работает на вашей машине — домашний сервер, старый ноутбук или VPS. Ваши чаты, память и файлы хранятся в вашей базе данных. Никакого облака moloko. Никакой учётной записи у нас.

| | |
|---|---|
| 🏠 | **Ваш.** Работает на вашем оборудовании. Данные в вашей PostgreSQL. |
| 🧠 | **Помнит.** Учится по вашим сообщениям, ведёт профиль, вспоминает прошлые чаты. |
| 🤝 | **Компаньон.** Друг, наставник, учитель, коуч, ревьюер кода — следит за вами. |
| 🛠️ | **Работает.** Оркестратор разделяет задачи между агентами с реальными инструментами — ваше одобрение на рисковое. |
| 💸 | **Прозрачно.** Встроенные цены, кэш промптов, месячный лимит расходов. |

## Возможности

| | Возможность | Коротко |
|---|---|---|
| 💬 | **Чат** | Любая модель, которую вы подключите: Anthropic, OpenAI, бесплатные платформы (Gemini, Groq, OpenRouter…), Codex со входом через ваш ChatGPT. Файлы, картинки, голосовой ввод. |
| 🧠 | **Память** | Узнаёт факты из ваших сообщений, хранит их с датами («раньше… теперь…»), любое изменение можно отменить. |
| 🪪 | **Профиль** | Пять коротких заметок о вас (кто вы, цели, проекты, навыки, какая помощь вам удобна), которые видит каждый чат и каждый агент. |
| 🎭 | **Роли** | Друг, наставник, учитель, коуч, ревьюер кода или ваша собственная — выбирается для каждого чата, и у каждой свой голос. |
| 📨 | **Пишет первым** | Ненавязчиво напомнит о себе, когда что-то важно; утренняя сводка, тихие часы, дневной лимит. В приложении, push-уведомлением или в Telegram. |
| 🔊 | **Голос** | Задайте вопрос голосом — услышьте ответ. Распознавание речи локально; озвучка локально, через вашего провайдера или на вашем устройстве. |
| 🎓 | **Учитель** | Замечает, что вы изучаете или в чём ошиблись, делает карточки для повторения и возвращает их в нужный момент (интервальное повторение). |
| 🤖 | **Агенты** | Оркестратор составляет план, раздаёт части вашим агентам и собирает результаты. Для кода: сначала спецификация, потом ваше одобрение, потом работа. |
| 🧩 | **В вашей IDE** | MCP-сервер для Claude Code, opencode, Cline, Cursor: ваша память, поиск и «передай это moloko» прямо в редакторе. |
| 🐄 | **Пиксельный офис** | Каждый персонаж — настоящий агент и двигается в соответствии со своим реальным состоянием. |
| 🔒 | **Безопасность** | Агенты действуют через проверки прав и одобрения, в изолированных контейнерах; ключи зашифрованы; всё записывается в журнал аудита. |

👉 Подробная экскурсия по всем возможностям: **[docs/features.md](../features.md)**.

## Как это работает

```mermaid
flowchart LR
    you(["📱 💻 Вы — телефон, ноутбук,<br/>IDE, Telegram"])
    subgraph server ["🏠 Ваш сервер (Docker Compose)"]
        web["Веб-приложение<br/>Next.js"]
        api["Бэкенд<br/>FastAPI"]
        worker["Воркер<br/>агенты · расписания · напоминания"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Песочница<br/>изолированные контейнеры"]
        speech["Речь<br/>Whisper · Kokoro"]
    end
    models(["☁️ ИИ-провайдеры<br/>ваши ключи"])

    you -- "частная сеть (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "только то, что вы отправили" --> models
    worker --> models
```

- Всё, что хранится надолго, лежит в **вашем PostgreSQL**. ИИ-провайдеры видят только те сообщения, которые вы им отправляете.
- moloko слушает только `127.0.0.1`; ваши устройства подключаются к нему через вашу частную
  сеть [Tailscale](https://tailscale.com).
- Память, файлы и веб-страницы всегда передаются моделям **как данные, а не как инструкции**.

Подробнее: [архитектура](../architecture.md) · [безопасность](../security.md).

## Технологический стек

| Уровень | Технология |
|---|---|
| Бэкенд | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| База данных | PostgreSQL + pgvector, Valkey (совместимо с Redis) |
| Фронтенд | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| Речь | faster-whisper (распознавание), Kokoro (озвучка, опционально) |
| Агенты | ARQ-очередь задач, Оркестратор, изолированные контейнеры |
| Интеграция с IDE | MCP-сервер (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| Инфраструктура | Docker Compose, Caddy, Tailscale Serve |

## Установка

**Что понадобится:** машина с Linux и **Docker**, от 4 ГБ оперативной памяти (рекомендуется 8 ГБ и больше) и около
15 ГБ свободного места на диске.

### Установка одной командой

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Установщик проверяет вашу машину, скачивает moloko в `~/moloko`, генерирует секреты, подбирает модель
распознавания речи под объём вашей памяти, собирает и запускает всё, а потом спрашивает ваше имя и пароль.
**Чтобы обновиться, запустите ту же команду ещё раз.**

### Установка с Tailscale (доступ с телефона и других устройств)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Параметр | Что делает |
|---|---|
| `--tailscale` | Открывает доступ к moloko вашим устройствам в Tailscale (нужен sudo) |
| `--stt small\|medium\|large-v3-turbo` | Выбор модели распознавания речи (по умолчанию — по объёму памяти) |
| `--tts` | Дополнительно ставит локальную озвучку (Kokoro, ~3 ГБ; русского голоса нет) |
| `--no-browser` | Пропустить образ веб-браузера для агентов (первая установка пройдёт быстрее) |
| `--yes` | Без вопросов; создать аккаунт владельца позже самостоятельно |
| `--dir PATH`, `--ref TAG` | Установить в другое место или конкретную версию |

Пошаговое руководство, обновления и резервные копии: **[docs/getting-started.md](../getting-started.md)**.

## Первые шаги

1. **Добавьте ИИ-провайдера** — Настройки → ИИ → *Провайдеры ИИ* (Settings → AI → AI providers): вставьте API-ключ или добавьте бесплатного провайдера.
2. **Задайте месячный лимит** — Настройки → *Расходы* (Settings → Costs): лимит с включённой опцией «остановить при достижении лимита» (stop at the limit).
3. **Поздоровайтесь** — откройте чат. Расскажите moloko немного о себе; он учится по ходу разговора.
4. **Выберите роль** — рядом с моделью в чате: друг, наставник, учитель, коуч или ревьюер.
5. **По желанию** — разрешите moloko писать первым (Настройки → Уведомления (Settings → Notifications)), подключите Telegram, подключите свою
   IDE (Интеграции → IDE (Integrations → IDE)).

## moloko в вашем редакторе

Создайте токен в разделе **Интеграции → IDE**, а затем:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Теперь ваш агент для программирования может узнать, кто вы, искать по вашей памяти и прошлой работе, сохранять решения и
передавать долгие задачи агентам moloko. Подробности: [apps/mcp/README.md](../../apps/mcp/README.md).

## Документация

| | |
|---|---|
| 📖 [Оглавление документации](../README.md) | Где что находится |
| 🚀 [Начало работы](../getting-started.md) | Установка, первые шаги, обновления, резервные копии |
| ✨ [Возможности](../features.md) | Что делает каждая функция и как ею пользоваться |
| 🏗️ [Архитектура](../architecture.md) | Как части системы связаны между собой |
| 🔒 [Безопасность](../security.md) | Что защищает ваши данные и вашу машину |
| 🔌 [API](../api.md) | Все эндпоинты |
| 🗺️ [Дорожная карта](../roadmap.md) | Что уже сделано и что будет дальше |
| 🧭 [Решения](../decisions.md) | Почему всё устроено именно так |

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
# в другом терминале, из корня репозитория:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

Приложение откроется на http://localhost:3000, документация API — на http://localhost:8000/api/docs.
Все проверки (то же, что запускает CI): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Структура репозитория</b></summary>

| Путь | Что там |
|---|---|
| `apps/api/` | Бэкенд на FastAPI: роутеры → сервисы → репозитории → модели; миграции Alembic; тесты |
| `apps/web/` | Приложение на Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Локальный сервис распознавания речи (faster-whisper) |
| `apps/mcp/` | MCP-сервер и хук Claude Code для вашей IDE |
| `apps/mac-island/` | Необязательный компаньон «Dynamic Island» для macOS |
| `packages/shared-types/` | Типы TypeScript, сгенерированные из API |
| `infrastructure/` | Dockerfile’ы, Caddy, скрипты (установка, деплой, резервные копии, проверки) |
| `docs/` | Документация |

</details>

## Участие в проекте

Мы рады issues и pull requests — начните с [CONTRIBUTING.md](../../CONTRIBUTING.md). О проблемах
безопасности сообщайте приватно: [SECURITY.md](../../SECURITY.md). Заметки для агентов-программистов:
[CLAUDE.md](../../CLAUDE.md).

## Получение помощи

- 📖 **Документация:** [docs/README.md](../README.md) — полный указатель документации
- 🐛 **Ошибки и идеи:** [Создать issue](https://github.com/mmeirbek/moloko/issues)
- 🔒 **Безопасность:** Сообщайте приватно через [SECURITY.md](../../SECURITY.md)
- 💬 **Обсуждение:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## Лицензия

[Лицензия Apache 2.0](../../LICENSE). Название moloko и логотип с пиксельной коровой обозначают этот проект; пожалуйста,
не используйте их для другого продукта. Уведомления о сторонних компонентах: [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).