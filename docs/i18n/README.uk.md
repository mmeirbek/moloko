<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · **Українська** · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Це переклад; якщо він відрізняється від англійського README, чинною є англійська версія.*

# moloko

**Ваш власний ШІ-компаньйон і ШІ-офіс на вашому власному комп'ютері.** moloko спілкується з вами,
пам'ятає те, що для вас важливо, і керує командою ШІ-агентів, які у фоні виконують справжню роботу:
дослідження, код, рев'ю, переклади. Усе працює на машині, що належить вам; ви підключаєтеся до неї з
телефона й ноутбука через свою приватну мережу.

moloko — проєкт із відкритим кодом (Apache-2.0), який ви розгортаєте самі: жодної хмари moloko і
жодного облікового запису в нас. Ви використовуєте власні ключі ШІ-провайдерів або безкоштовних
провайдерів і бачите, скільки коштує кожен виклик.

## Що вміє вже зараз

- **Чат** із будь-якою підключеною моделлю: Anthropic, OpenAI, безкоштовні платформи (Gemini, Groq,
  OpenRouter та інші) або Codex із входом через ваш акаунт ChatGPT. Потокове виведення, історія, файли
  й зображення, голосове введення.
- **Пам'ять**: закріплені факти про вас, поточний підсумок довгих чатів і пошук по всіх минулих чатах,
  задачах і файлах. Пам'ять завжди передається моделям як дані, а не як інструкції.
- **Агенти**: Оркестратор розподіляє велику задачу між тимчасовими помічниками; ваші постійні агенти
  мають власну модель, інструкції, пам'ять, інструменти й місячний бюджет.
- **Інструменти з перевіркою дозволів**: файли, термінал в ізольованій пісочниці Docker, веб, браузер,
  GitHub і MCP-сервери. Ризиковані дії чекають на ваше схвалення; усе записується в журнал аудиту.
- **Піксельний офіс**: кожен персонаж — справжній агент і рухається відповідно до свого реального
  стану.
- **Працює всюди**: почніть задачу на ноутбуці й подивіться, як вона завершиться, на телефоні
  (вебзастосунок, який можна встановити, push-сповіщення).
- **Витрати під контролем**: вбудовані ціни, кешування промптів, місячний ліміт, який може зупинити
  витрати.
- **Локальне розпізнавання мовлення** (Whisper на вашому CPU): голосове введення без надсилання аудіо
  будь-куди.

Далі в планах ([дорожня карта](../roadmap.md)): moloko сам дізнаватиметься факти про вас, вестиме
профіль, який підтримує самостійно, братиме на себе ролі (друг, наставник, учитель, коуч), писатиме
першим, коли це важливо, відповідатиме голосом, допомагатиме вчитися з інтервальними повтореннями й
підключатиметься до вашої IDE як MCP-сервер.

## Встановлення

Знадобиться Linux-машина (домашній сервер, старий ноутбук або VPS) із **Docker**, від 4 ГБ пам'яті
(рекомендовано 8 ГБ і більше) та приблизно 15 ГБ вільного місця на диску.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Інсталятор перевіряє вашу машину, завантажує moloko в `~/moloko`, генерує секрети, добирає модель
розпізнавання мовлення під обсяг вашої пам'яті, збирає й запускає все, а потім запитує ім'я та пароль
власника. Щоб оновитися, запустіть ту саму команду ще раз.

Щоб користуватися moloko з телефона та інших пристроїв, встановіть
[Tailscale](https://tailscale.com/download) і додайте `--tailscale`:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

Інші параметри: `--stt small|medium|large-v3-turbo`, `--no-browser`, `--dir PATH`, `--ref TAG`.
Докладний посібник (Ubuntu і Manjaro, резервні копії, правила доступу):
[docs/deployment.md](../deployment.md).

Після встановлення відкрийте **Налаштування → ШІ-провайдери** (**Settings → AI providers**) і додайте
ключ (або безкоштовного провайдера), потім **Налаштування → Витрати** (**Settings → Costs**) і задайте
місячний ліміт з опцією «зупинитися на ліміті» ("stop at the limit").

## Приватність і безпека

- Ваші дані залишаються у вашій базі PostgreSQL на вашій машині. Провайдери моделей бачать лише те, що
  ви їм надсилаєте.
- moloko слухає лише `127.0.0.1`. Віддалений доступ іде через вашу приватну мережу Tailscale.
- Агенти виконують команди в ізольованих контейнерах з обмеженнями; API-ключі зберігаються
  зашифрованими й ніколи не потрапляють у браузер.

## Розробка

Знадобляться Docker, Node.js 22 і [uv](https://docs.astral.sh/uv/).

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

Застосунок відкривається на http://localhost:3000, документація API — на http://localhost:8000/api/docs.
Усі перевірки (те саме, що запускає CI): `infrastructure/scripts/check.sh`. Нотатки для ШІ-агентів, які
пишуть код: [CLAUDE.md](../../CLAUDE.md).

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## Документація

[Архітектура](../architecture.md) · [API](../api.md) · [База даних](../database.md) ·
[Безпека](../security.md) · [Розгортання](../deployment.md) · [Рішення](../decisions.md) ·
[Дорожня карта](../roadmap.md) · [Зовнішні репозиторії](../external-repositories.md) ·
[Сторонні ліцензії](../../THIRD_PARTY_NOTICES.md)

## Участь у розробці

Issues і pull requests вітаються: див. [CONTRIBUTING.md](../../CONTRIBUTING.md). Про проблеми безпеки
повідомляйте приватно: див. [SECURITY.md](../../SECURITY.md).

## Ліцензія

[Apache License 2.0](../../LICENSE). Назва moloko та логотип із піксельною коровою ідентифікують цей
проєкт; будь ласка, не використовуйте їх для іншого продукту.
