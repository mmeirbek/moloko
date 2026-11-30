<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · **العربية** · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*هذه ترجمة؛ في حال اختلافها مع ملف README باللغة الإنجليزية، تكون النسخة الإنجليزية معتمدة.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — بقرة بيكسلية في حقل" width="120" />

# moloko

**رفيقك الخاص ومكتب الذكاء الاصطناعي الخاص بك — على جهازك الخاص.**

يتذكرك، يتحدث معك كصديق أو مرشد أو معلم، يكتب لك أولاً عندما يكون الأمر مهمًا، ويدير فريقًا من وكلاء الذكاء الاصطناعي الذين ينجزون أعمالًا حقيقية في الخلفية.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[التثبيت](#التثبيت) · [الميزات](#الميزات) · [كيف يعمل](#كيف-يعمل) · [التوثيق](docs/README.md) · [خريطة الطريق](docs/roadmap.md)

</div>

---

## ما هو moloko

يعمل moloko على جهاز تملكه — خادم منزلي، كمبيوتر محمول قديم أو خادم افتراضي خاص. محادثاتك وذاكرتك وملفاتك تبقى في قاعدة بياناتك الخاصة. لا توجد سحابة moloko. لا يوجد حساب لدينا.

| | |
|---|---|
| 🏠 | **ملكك.** يعمل على أجهزتك. بياناتك في PostgreSQL الخاصة بك. |
| 🧠 | **يتذكرك.** يتعلم من كتاباتك، يحتفظ بملف شخصي، يتذكر محادثاتك السابقة. |
| 🤝 | **رفيق.** صديق، مرشد، معلم، مدرب، مراجع كود — يتواصل معك. |
| 🛠️ | **ينجز.** منسق المهام يقسم المهام بين وكلاء الذكاء الاصطناعي باستخدام أدوات حقيقية — موافقتك على أي شيء محفوف بالمخاطر. |
| 💸 | **شفاف.** أسعار مدمجة، تخزين مؤقت للرسائل، حد إنفاق شهري. |

## الميزات

| | الميزة | باختصار |
|---|---|---|
| 💬 | **دردشة** | أي نموذج تربطه: Anthropic، OpenAI، منصات مجانية (Gemini، Groq، OpenRouter…)، Codex بتسجيل دخول ChatGPT الخاص بك. ملفات، صور، إدخال صوتي. |
| 🧠 | **ذاكرة** | يتعلم الحقائق من رسائلك، يخزنها مع تواريخ ("كان يستخدم… الآن…"), كل تغيير يمكن التراجع عنه. |
| 🪪 | **الملف الشخصي** | خمس ملاحظات قصيرة عنك (من أنت، الأهداف، المشاريع، المهارات، كيف تحب أن تُساعد) يراها كل دردشة وكل وكيل. |
| 🎭 | **الأدوار** | صديق، مرشد، معلم، مدرب، مراجع كود، أو دورك الخاص — يتم اختياره لكل دردشة، كل دور له صوته الخاص. |
| 📨 | **يكتب أولاً** | تذكير لطيف عندما يكون شيئًا مهمًا، ملخص صباحي، ساعات هادئة، حد يومي. في التطبيق، كإشعار دفع، أو في Telegram. |
| 🔊 | **الصوت** | اطرح سؤالك بالصوت، واستمع إلى الإجابة. التعرف على الصوت محليًا؛ إخراج الصوت محليًا، من خلال مزودك أو على جهازك. |
| 🎓 | **مدرس** | يلاحظ ما تتعلمه أو تخطئ فيه، ينشئ بطاقات مراجعة ويعيدها في الوقت المناسب (التكرار المتباعد). |
| 🤖 | **الوكلاء** | منسق المهام يخطط، يقسم المهام بين وكلائك ويجمع النتائج. بالنسبة للكود: مواصفات أولاً، موافقتك، ثم العمل. |
| 🧩 | **في محرر الكود الخاص بك** | خادم MCP لـ Claude Code، opencode، Cline، Cursor: ذاكرتك، البحث و"أرسل هذا إلى moloko" مباشرة في المحرر. |
| 🐄 | **مكتب بيكسل** | كل شخصية هي وكيل حقيقي، تتحرك وفقًا لحالتها الحقيقية. |
| 🔒 | **الأمان** | الوكلاء يتصرفون من خلال فحوصات الأذونات والموافقات، في حاويات معزولة؛ المفاتيح مشفرة؛ كل شيء مسجل في سجل التدقيق. |

👉 جولة إرشادية لكل ميزة: **[docs/features.md](docs/features.md)**.

## كيف يعمل

```mermaid
flowchart LR
    you(["📱 💻 أنت — هاتف، كمبيوتر محمول،<br/>محرر كود، Telegram"])
    subgraph server ["🏠 الخادم الخاص بك (Docker Compose)"]
        web["تطبيق ويب<br/>Next.js"]
        api["الخلفية<br/>FastAPI"]
        worker["عامل<br/>وكلاء · جداول · فحوصات"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["ح sandbox<br/>حاويات معزولة"]
        speech["الصوت<br/>Whisper · Kokoro"]
    end
    models(["☁️ موفرو الذكاء الاصطناعي<br/>مفاتيحك"])

    you -- "شبكة خاصة (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "فقط ما ترسله" --> models
    worker --> models
```

- كل ما يدوم يعيش في **قاعدة بيانات PostgreSQL الخاصة بك**. موفرو الذكاء الاصطناعي يرون فقط الرسائل التي ترسلها إليهم.
- moloko يستمع فقط على `127.0.0.1`؛ أجهزتك تصل إليه من خلال شبكتك الخاصة [Tailscale](https://tailscale.com).
- الذاكرة، الملفات وصفحات الويب تُعطى دائمًا للنماذج **كبيانات، وليس كتعليمات**.

المزيد: [البنية](docs/architecture.md) · [الأمان](docs/security.md).

## pile التقنية

| الطبقة | التقنية |
|---|---|
| الخلفية | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| قاعدة البيانات | PostgreSQL + pgvector, Valkey (متوافق مع Redis) |
| الواجهة الأمامية | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| الصوت | faster-whisper (STT), Kokoro (TTS, اختياري) |
| الوكلاء | طابور عامل ARQ، منسق المهام، حاويات معزولة |
| تكامل المحرر | خادم MCP (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| البنية التحتية | Docker Compose, Caddy, Tailscale Serve |

## التثبيت

**أنت بحاجة:** إلى جهاز Linux مع **Docker**، 4 جيجابايت من الذاكرة أو أكثر (8 جيجابايت+ موصى به) وحوالي 15 جيجابايت من مساحة القرص الحرة.

### التثبيت بأمر واحد

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

المثبت يتحقق من جهازك، يحمل moloko إلى `~/moloko`, ينشئ أسرارًا، يختار نموذج التعرف على الصوت الذي يناسب ذاكرتك، يبني ويشغل كل شيء، ويسأل عن اسمك وكلمة مرورك. **نفذ نفس الأمر مرة أخرى للتحديث.**

### التثبيت مع Tailscale (الهاتف والأجهزة الأخرى)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| الخيار | ماذا يفعل |
|---|---|
| `--tailscale` | يفتح moloko لأجهزتك في Tailscale (يحتاج sudo) |
| `--stt small\|medium\|large-v3-turbo` | اختر نموذج التعرف على الصوت (الافتراضي: حسب الذاكرة) |
| `--tts` | ثبت أيضًا إخراج الصوت المحلي (Kokoro، ~3 جيجابايت؛ لا صوت روسي) |
| `--no-browser` | تخطي صورة المتصفح للوكلاء (تثبيت أول أسرع) |
| `--yes` | بدون أسئلة؛ أنشئ حساب مالك لاحقًا بنفسك |
| `--dir PATH`، `--ref TAG` | ثبت في مكان آخر، أو نسخة معينة |

دليل خطوة بخطوة، التحديثات والنسخ الاحتياطية: **[docs/getting-started.md](docs/getting-started.md)**.

## الخطوات الأولى

1. **أضف مزود ذكاء اصطناعي** — الإعدادات → الذكاء الاصطناعي → *مزودي الذكاء الاصطناعي*: الصق مفتاح API، أو أضف مزودًا مجانيًا.
2. **حدد حدًا شهريًا** — الإعدادات → *التكاليف*: حد مع "الإيقاف عند الوصول للحد" مفعل.
3. **قل مرحبًا** — افتح دردشة. تحدث إلى moloko قليلاً عنك؛ يتعلم أثناء تحدثك.
4. **اختر دورًا** — بجانب النموذج في الدردشة: صديق، مرشد، معلم، مدرب أو مراجع كود.
5. **اختياري** — دع moloko يكتب أولاً (الإعدادات → الإشعارات)، اربط Telegram، اربط محرر الكود الخاص بك (التكاملات → محرر الكود).

## moloko في محرر الكود الخاص بك

أنشئ رمزًا مميزًا في **التكاملات → محرر الكود**، ثم:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

وكيل البرمجة الخاص بك الآن يمكنه قراءة من أنت، البحث في ذاكرتك وأعمالك السابقة، حفظ القرارات وتسليم المهام الطويلة لوكلاء moloko. التفاصيل: [apps/mcp/README.md](apps/mcp/README.md).

## التوثيق

| | |
|---|---|
| 📖 [فهرس التوثيق](docs/README.md) | أين كل شيء |
| 🚀 [البدء](docs/getting-started.md) | التثبيت، الخطوات الأولى، التحديثات، النسخ الاحتياطية |
| ✨ [الميزات](docs/features.md) | ما تفعله كل ميزة وكيفية استخدامها |
| 🏗️ [البنية](docs/architecture.md) | كيف تتناسب الأجزاء |
| 🔒 [الأمان](docs/security.md) | ما يحمي بياناتك وجهازك |
| 🔌 [واجهة برمجة التطبيقات](docs/api.md) | كل نقطة نهاية |
| 🗺️ [خريطة الطريق](docs/roadmap.md) | ما تم إنجازه وما سيأتي |
| 🧭 [القرارات](docs/decisions.md) | لماذا الأشياء كما هي |

## التطوير

أنت بحاجة إلى Docker، Node.js 22 و [uv](https://docs.astral.sh/uv/).

```bash
npm ci
infrastructure/scripts/init-env.sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
cd apps/api && cp .env.example .env   # put POSTGRES_PASSWORD from ../../.env into it
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-owner --username dev
uv run uvicorn app.main:create_app --factory --reload --port 8000
# في محطة أخرى، من جذر المستودع:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

يفتح التطبيق على http://localhost:3000، وتوثيق واجهة برمجة التطبيقات على http://localhost:8000/api/docs.
جميع الفحوصات (التي يقوم بها CI): `infrastructure/scripts/check.sh`.

<details>
<summary><b>هيكل المستودع</b></summary>

| المسار | ما فيه |
|---|---|
| `apps/api/` | واجهة خلفية FastAPI: направlers → خدمات → مستودعات → نماذج؛ ترحيلات Alembic؛ اختبارات |
| `apps/web/` | تطبيق Next.js (App Router)، Tailwind، shadcn/ui، TanStack Query، next-intl (en, ru) |
| `apps/stt/` | خدمة التعرف على الصوت المحلية (faster-whisper) |
| `apps/mcp/` | خادم MP وhook لـ Claude Code لمحرر الكود الخاص بك |
| `apps/mac-island/` | رفيق اختياري "Dynamic Island" لـ macOS |
| `packages/shared-types/` | أنواع TypeScript المُنشأة من واجهة برمجة التطبيقات |
| `infrastructure/` | Dockerfiles، Caddy، سكريبتات (التثبيت، النشر، النسخ الاحتياطية، الفحوصات) |
| `docs/` | التوثيق |

</details>

## المساهمة

المشاكل وطلبات السحب مرحب بها — ابدأ بـ [CONTRIBUTING.md](CONTRIBUTING.md). أبلغ عن مشاكل الأمان بشكل خاص: [SECURITY.md](SECURITY.md). ملاحظات لوكلاء البرمجة: [CLAUDE.md](CLAUDE.md).

## الحصول على المساعدة

- 📖 **التوثيق:** [docs/README.md](docs/README.md) — فهرس التوثيق الكامل
- 🐛 **الأخطاء والأفكار:** [افتح مشكلة](https://github.com/mmeirbek/moloko/issues)
- 🔒 **الأمان:** أبلغ بشكل خاص عبر [SECURITY.md](SECURITY.md)
- 💬 **ناقش:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## الرخصة

[Apache License 2.0](LICENSE). اسم moloko والشعار البيكسلي للحمار يحددان هذا المشروع؛ يرجى عدم استخدامهما لمنتج آخر. إشعارات terceiros: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).