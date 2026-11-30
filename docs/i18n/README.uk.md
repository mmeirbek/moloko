<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · **Українська** · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Це переклад; якщо він відрізняється від англійського README, поточним є англійська версія.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — піксельна корова на лузі" width="120" />

# moloko

**Ваш власний спільник з AI та AI-офіс — на власному комп'ютері.**

Він пам'ятає вас, розмовляє з вами як друг, ментор чи вчитель, пише першим, коли це важливо, та керує командою агентів AI, які виконують реальну роботу на передньому плані.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[Встановлення](#встановлення) · [Можливості](#можливості) · [Як це працює](#як-це-пracує) · [Документація](docs/README.md) · [Дорожня карта](docs/roadmap.md)

</div>

---

## Що таке moloko

moloko працює на вашому пристрої — домашній сервер, старий ноутбук або VPS. Ваші чати, пам'ять та файли залишаються у вашій власні базі даних. Немає хмари moloko. Немає облікового запису у нас.

| | |
|---|---|
| 🏠 | **Ваш.** Працює на вашому обладнанні. Дані у вашій PostgreSQL. |
| 🧠 | **Пам'ятає.** Вивчає з ваших повідомлень, веде профіль, нагадує про попередні чати. |
| 🤝 | **Спільник.** Друг, ментор, вчитель, тренер, рецензент коду — перевіряє вас. |
| 🛠️ | **Робить.** Оркестратор розділяє завдання між агентами AI з реальними інструментами — ваша схвала для ризикованого. |
| 💸 | **Прозоро.** Вбудовані ціни, кешування запитів, місячний ліміт витрат. |

## Можливості

| | Можливість | Короче |
|---|---|---|
| 💬 | **Чат** | Будь-яка модель, яку ви підключите: Anthropic, OpenAI, безкоштовні платформи (Gemini, Groq, OpenRouter…), Codex з вашим входом в ChatGPT. Файли, зображення, голосовий ввід. |
| 🧠 | **Пам'ять** | Вивчає факти з ваших повідомлень, зберігає їх з датами ("було… тепер…"), кожну зміну можна скасувати. |
| 🪪 | **Профіль** | П’ять коротких приміток про вас (хто ви, цілі, проєкти, навички, як вам зручно отримувати допомогу), які бачить кожен чат і кожен агент. |
| 🎭 | **Ролі** | Друг, ментор, вчитель, тренер, рецензент коду або власна — обирається для кожного чату, кожна має свій голос. |
| 📨 | **Пише першим** | Незатрептий перевірка, коли щось важливо, ранковий дайджест, тиші години, денний ліміт. У додатку, як_push notification_ або в Telegram. |
| 🔊 | **Голос** | Задайте питання голосом, чуйте відповідь. Локальне розпізнавання мови; озвучення локально, через вашого провайдера або на вашому пристрої. |
| 🎓 | **Вчитель** | Зауважує, чому ви навчаєтеся або в чому помиляєтеся, створює картки для перегляду та повертає їх у потрібний час (повторення з інтервалами). |
| 🤖 | **Агенти** | Оркестратор планує, передає частини вашим агентам, об’єднує результати. Для коду: спочатку специфікація, ваша схвала, потім робота. |
| 🧩 | **У вашому редакторі** | Сервер MCP для Claude Code, opencode, Cline, Cursor: ваша пам’ять, пошук та «передати це moloko» прямо в редакторі. |
| 🐄 | **Піксельний офіс** | Кожен персонаж — реальний агент, рухається відповідно до свого стану. |
| 🔒 | **Безпека** | Агенти діють через перевірку прав та схвалення, в ізольованих контейнерах; ключі зашифровані; все fiksuється у аудиторському журналі. |

👉 Детальний огляд усіх можливостей: **[docs/features.md](docs/features.md)**.

## Як це працює

```mermaid
flowchart LR
    you(["📱 💻 Ви — телефон, ноутбук,<br/>IDE, Telegram"])
    subgraph server ["🏠 Ваш сервер (Docker Compose)"]
        web["Веб-додаток<br/>Next.js"]
        api["Бекенд<br/>FastAPI"]
        worker["Робітник<br/>агенти · розклади · перевірки"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Пісочниця<br/>ізольовані контейнери"]
        speech["Голос<br/>Whisper · Kokoro"]
    end
    models(["☁️ Провайдери AI<br/>ваші ключі"])

    you -- "приватна мережа (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "лише те, що ви надіслали" --> models
    worker --> models
```

- Усе довговічне зберігається у **вашій PostgreSQL**. Провайдери AI бачать лише повідомлення, які ви надсилаєте їм.
- moloko слухає лише на `127.0.0.1`; ваші пристрої досягають його через вашу приватну мережу [Tailscale](https://tailscale.com).
- Пам’ять, файли та веб-сторінки завжди надаються моделям **як дані, а не як інструкції**.

Детальніше: [архітектура](docs/architecture.md) · [безпека](docs/security.md).

## Технологічний стек

| Рівень | Технологія |
|---|---|
| Бекенд | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| База даних | PostgreSQL + pgvector, Valkey (сумісний з Redis) |
| Фронтенд | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| Голос | faster-whisper (STT), Kokoro (TTS, опціонально) |
| Агенти | Черга робіт ARQ, Оркестратор, ізольовані контейнери |
| Інтеграція з редактором | Сервер MCP (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| Інфраструктура | Docker Compose, Caddy, Tailscale Serve |

## Встановлення

**Вам потрібно:** комп’ютер з Linux з **Docker**, 4 ГБ пам’яті або більше (8 ГБ+ рекомендовано) і принаймні 15 ГБ вільного місця на диску.

### Встановлення однією командою

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Інсталятор перевіряє ваш комп’ютер, завантажує moloko до `~/moloko`, генерує секрети, обирає модель розпізнавання мови, яка відповідає вашій пам’яті, будує та запускає усе, і питає ваше ім’я та пароль. **Запустіть ту ж команду ще раз для оновлення.**

### Встановлення з Tailscale (для телефону та інших пристроїв)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Опція | Що робить |
|---|---|
| `--tailscale` | Відкриває доступ до moloko для ваших пристроїв у Tailscale (потрібен sudo) |
| `--stt small\|medium\|large-v3-turbo` | Оберіть модель розпізнавання мови (за замовчуванням: залежно від пам’яті) |
| `--tts` | Також встановити локальне озвучення (Kokoro, ~3 ГБ; російського голоса немає) |
| `--no-browser` | Пропустити образ веб-браузера для агентів (швидше перше встановлення) |
| `--yes` | Без питань; створити обліковий запис власника пізніше самостійно |
| `--dir PATH`, `--ref TAG` | Встановити в інше місце або конкретну версію |

Поривний посібник, оновлення та резервні копії: **[docs/getting-started.md](docs/getting-started.md)**.

## Перші кроки

1. **Додайте провайдера AI** — Налаштування → AI → *Провайдери AI*: вставте ключ API або додайте безкоштовного провайдера.
2. **Встановіть місячний ліміт** — Налаштування → *Витрати*: ліміт з увімкненою опцією «зупинити при досягненні ліміту» (stop at the limit).
3. **Привіт** — відкрийте чат. Розкажіть moloko про себе трохи; він вчиться, коли ви розмовляєте.
4. **Оберіть роль** — поряд з моделлю в чаті: друг, ментор, вчитель, тренер або рецензент коду.
5. **Опціонально** — дозвольте moloko писати першим (Налаштування → Повідомлення), підключіть Telegram, підключіть ваш редактор (Інтеграції → Редактор).

## moloko у вашому редакторі

Створіть токен в **Інтеграції → Редактор**, потім:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Ваш агент для програмування тепер може прочитати, хто ви, шукати вашу пам’ять та попередню роботу, зберігати рішення та передавати довгі завдання агентам moloko. Деталі: [apps/mcp/README.md](apps/mcp/README.md).

## Документація

| | |
|---|---|
| 📖 [Індекс документації](docs/README.md) | Де все знаходиться |
| 🚀 [Початок роботи](docs/getting-started.md) | Встановлення, перші кроки, оновлення, резервні копії |
| ✨ [Можливості](docs/features.md) | Що робить кожна можливість і як ею користуватися |
| 🏗️ [Архітектура](docs/architecture.md) | Як частини підлаштовуються |
| 🔒 [Безпека](docs/security.md) | Що захищає ваші дані та вашу машину |
| 🔌 [API](docs/api.md) | Кожен кінцевий пункт |
| 🗺️ [Дорожня карта](docs/roadmap.md) | Що зроблено і що буде далі |
| 🧭 [Рішення](docs/decisions.md) | Чому речі є такими, як є |

## Розробка

Вам потрібен Docker, Node.js 22 та [uv](https://docs.astral.sh/uv/).

```bash
npm ci
infrastructure/scripts/init-env.sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
cd apps/api && cp .env.example .env   # put POSTGRES_PASSWORD from ../../.env into it
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-owner --username dev
uv run uvicorn app.main:create_app --factory --reload --port 8000
# в іншому терміналі, з кореня репозиторію:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

Додаток відкриється на http://localhost:3000, документація API — на http://localhost:8000/api/docs.
Всі перевірки (які виконує CI): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Структура репозиторію</b></summary>

| Шлях | Що там |
|---|---|
| `apps/api/` | Бекенд FastAPI: маршрути → сервіси → репозиторії → моделі; міграції Alembic; тести |
| `apps/web/` | Додаток Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Локальний сервіс розпізнавання мови (faster-whisper) |
| `apps/mcp/` | Сервер MCP та хук Claude Code для вашого редактора |
| `apps/mac-island/` | Опціональний спільник "Dynamic Island" для macOS |
| `packages/shared-types/` | Типи TypeScript, згенеровані з API |
| `infrastructure/` | Dockerfile, Caddy, скрипти (встановлення, розгортання, резервні копії, перевірки) |
| `docs/` | Документація |

</details>

## Внесок

Повідомлення та запити на злиття вітаються — почніть з [CONTRIBUTING.md](CONTRIBUTING.md). Повідомляйте про проблеми безпеки приватно: [SECURITY.md](SECURITY.md). Зауваження для агентів кодування: [CLAUDE.md](CLAUDE.md).

## Отримати допомогу

- 📖 **Документація:** [docs/README.md](docs/README.md) — повний індекс документації
- 🐛 **Помилки та ідеї:** [Створити issue](https://github.com/mmeirbek/moloko/issues)
- 🔒 **Безпека:** Повідомляйте приватно через [SECURITY.md](SECURITY.md)
- 💬 **Обговорення:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## Ліцензія

[Apache License 2.0](LICENSE). Ім’я moloko та логотип з піксельною коровою ідентифікують цей проєкт; будь ласка, не використовуйте їх для іншого продукту. Повідомлення про сторонні компоненти: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).