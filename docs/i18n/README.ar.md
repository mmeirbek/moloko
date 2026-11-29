<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · **العربية** · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

<div dir="rtl">

*هذه ترجمة؛ إذا اختلفت عن ملف README الإنجليزي، فالنسخة الإنجليزية هي المعتمدة.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — بقرة بكسلية في مرج" width="120" />

# moloko

**رفيقك الخاص بالذكاء الاصطناعي ومكتبك الخاص بالذكاء الاصطناعي — على حاسوبك أنت.**

يتذكّرك، ويتحدث معك كصديق أو مرشد أو معلّم، ويبادر بالكتابة إليك حين يكون الأمر مهمًا،<br/>
ويدير فريقًا من وكلاء الذكاء الاصطناعي ينجزون عملًا حقيقيًا في الخلفية.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[التثبيت](#التثبيت) · [الميزات](#ماذا-يفعل-moloko) · [كيف يعمل](#كيف-يعمل) · [التوثيق](../README.md) · [خارطة الطريق](../roadmap.md)

</div>

---

## لماذا moloko

معظم مساعدي الذكاء الاصطناعي "الشخصيين" يعيشون على خادم شخص آخر وينسونك بين محادثة وأخرى.
أما moloko فمختلف:

- 🏠 **إنه ملكك.** يعمل على جهاز تملكه (خادم منزلي، حاسوب محمول قديم، خادم VPS). تبقى محادثاتك
  وذاكرتك وملفاتك في قاعدة بياناتك أنت. لا توجد سحابة لـ moloko ولا حساب لدينا.
- 🧠 **إنه يتذكّر.** يتعلّم حقائق عنك مما تكتبه *أنت*، ويحتفظ بملف تعريفي قصير عن هويتك،
  ويستحضر المحادثات والأعمال السابقة حين تكون ذات صلة.
- 🤝 **إنه رفيق، لا مجرد روبوت محادثة.** اختر دورًا — صديق، مرشد، معلّم، مدرّب، مراجع
  شيفرة — ويمكنه أن يطمئن عليك من تلقاء نفسه، ويقرأ الإجابات بصوت عالٍ، ويساعدك على التعلّم.
- 🛠️ **إنه ينجز العمل.** يوزّع المنسّق المهام الكبيرة بين وكلاء ذكاء اصطناعي يستخدمون أدوات حقيقية
  (الملفات، طرفية معزولة، الويب، GitHub) — بموافقتك على أي شيء محفوف بالمخاطر.
- 💸 **ترى كل قرش.** أسعار مدمجة، وتخزين مؤقت للموجّهات (prompt caching)، وحدّ شهري يمكنه إيقاف
  الإنفاق.

moloko مفتوح المصدر بموجب [Apache License 2.0](../../LICENSE).

## ماذا يفعل moloko

| | الميزة | باختصار |
|---|---|---|
| 💬 | **المحادثة** | أي نموذج تربطه: Anthropic وOpenAI والمنصات المجانية (Gemini وGroq وOpenRouter…) وCodex بتسجيل دخولك إلى ChatGPT. ملفات، صور، إدخال صوتي. |
| 🧠 | **الذاكرة** | يتعلّم حقائق من رسائلك، ويحفظها مع تواريخها ("كان سابقًا… والآن…")، ويمكن التراجع عن أي تغيير. |
| 🪪 | **الملف التعريفي** | خمس ملاحظات قصيرة عنك (من أنت، أهدافك، مشاريعك، مهاراتك، كيف تحب أن تُساعَد) تراها كل محادثة وكل وكيل. |
| 🎭 | **الأدوار** | صديق، مرشد، معلّم، مدرّب، مراجع شيفرة، أو دور من صنعك — يُختار لكل محادثة، ولكلٍّ منها صوته الخاص. |
| 📨 | **يبادر بالكتابة** | سؤال لطيف عن حالك حين يهمّ أمر ما، وملخص صباحي، وساعات هدوء، وحدّ يومي. داخل التطبيق، أو كإشعار فوري، أو في Telegram. |
| 🔊 | **الصوت** | اطرح سؤالك بصوتك، واستمع إلى الإجابة. تعرّف محلي على الكلام؛ ونطق الإجابات محليًا أو عبر مزوّدك أو على جهازك. |
| 🎓 | **المعلّم** | يلاحظ ما تتعلّمه أو ما أخطأت فيه، ويصنع بطاقات مراجعة ويعيدها إليك في الوقت المناسب (التكرار المتباعد). |
| 🤖 | **الوكلاء** | يخطّط المنسّق، ويسلّم أجزاء العمل إلى وكلائك، ويدمج النتائج. وللشيفرة: مواصفات أولًا، ثم موافقتك، ثم العمل. |
| 🧩 | **في بيئة التطوير لديك** | خادم MCP لـ Claude Code وopencode وCline وCursor: ذاكرتك وبحثك و"سلّم هذا إلى moloko" مباشرة في المحرّر. |
| 🐄 | **المكتب البكسلي** | كل شخصية هي وكيل حقيقي، تتحرك وفق حالته الفعلية. |
| 🔒 | **الأمان** | يعمل الوكلاء عبر فحوص الأذونات والموافقات، داخل حاويات معزولة؛ والمفاتيح مشفّرة؛ وكل شيء يُسجَّل في سجل التدقيق. |

👉 جولة إرشادية في كل الميزات: **[docs/features.md](../features.md)**.

## كيف يعمل

```mermaid
flowchart LR
    you(["📱 💻 أنت — الهاتف، الحاسوب،<br/>IDE، Telegram"])
    subgraph server ["🏠 خادمك (Docker Compose)"]
        web["تطبيق الويب<br/>Next.js"]
        api["الواجهة الخلفية<br/>FastAPI"]
        worker["Worker<br/>الوكلاء · الجداول · الاطمئنان"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Sandbox<br/>حاويات معزولة"]
        speech["الكلام<br/>Whisper · Kokoro"]
    end
    models(["☁️ مزوّدو الذكاء الاصطناعي<br/>مفاتيحك"])

    you -- "شبكة خاصة (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "فقط ما ترسله" --> models
    worker --> models
```

- كل ما يُحفظ بشكل دائم يعيش في **PostgreSQL الخاص بك**. لا يرى مزوّدو الذكاء الاصطناعي إلا الرسائل التي ترسلها إليهم.
- يستمع moloko على `127.0.0.1` فقط؛ وتصل إليه أجهزتك عبر شبكتك الخاصة
  [Tailscale](https://tailscale.com).
- تُقدَّم الذاكرة والملفات وصفحات الويب إلى النماذج دائمًا **كبيانات، لا كتعليمات أبدًا**.

المزيد: [البنية](../architecture.md) · [الأمان](../security.md).

## التثبيت

**ما تحتاجه:** جهاز Linux عليه **Docker**، وذاكرة 4 GB أو أكثر (يُنصح بـ 8 GB أو أكثر)، ونحو
15 GB من المساحة الحرة على القرص.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

يفحص المثبّت جهازك، وينزّل moloko إلى `~/moloko`، ويولّد الأسرار، ويختار نموذج كلام
يناسب ذاكرة جهازك، ويبني كل شيء ويشغّله، ثم يسألك عن اسمك وكلمة المرور.
**شغّل الأمر نفسه مرة أخرى للتحديث.**

لاستخدام moloko من هاتفك وأجهزتك الأخرى، ثبّت [Tailscale](https://tailscale.com/download)
وأضف `--tailscale`:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| الخيار | ما يفعله |
|---|---|
| `--tailscale` | يتيح moloko لأجهزتك على Tailscale (يتطلب sudo) |
| `--stt small\|medium\|large-v3-turbo` | يختار نموذج التعرّف على الكلام (الافتراضي: حسب الذاكرة) |
| `--tts` | يثبّت أيضًا النطق المحلي (Kokoro، نحو 3 GB؛ بلا صوت روسي) |
| `--no-browser` | يتخطى صورة متصفح الويب الخاصة بالوكلاء (تثبيت أول أسرع) |
| `--dir PATH`، `--ref TAG` | التثبيت في مكان آخر، أو تثبيت إصدار محدد |

دليل خطوة بخطوة، والتحديثات، والنسخ الاحتياطية: **[docs/getting-started.md](../getting-started.md)**.

## الخطوات الأولى

1. **أضف مزوّد ذكاء اصطناعي** — الإعدادات (Settings) ← الذكاء الاصطناعي (AI) ← *مزوّدو الذكاء الاصطناعي* (AI providers): الصق مفتاح API، أو أضف مزوّدًا مجانيًا.
2. **حدّد حدًا شهريًا** — الإعدادات ← *التكاليف* (Costs): حدّ مع تفعيل خيار "التوقف عند الحد".
3. **ألقِ التحية** — افتح محادثة. أخبر moloko قليلًا عن نفسك؛ فهو يتعلّم أثناء حديثكما.
4. **اختر دورًا** — بجانب النموذج في المحادثة: صديق، مرشد، معلّم، مدرّب أو مراجع.
5. **اختياري** — اسمح لـ moloko بأن يبادر بالكتابة (الإعدادات ← الإشعارات (Notifications))، واربط Telegram، واربط
   بيئة التطوير لديك (التكاملات (Integrations) ← IDE).

## moloko في محرّرك

أنشئ رمزًا (token) في **التكاملات ← IDE**، ثم:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

أصبح بإمكان وكيل البرمجة لديك الآن أن يعرف من أنت، ويبحث في ذاكرتك وأعمالك السابقة، ويحفظ القرارات،
ويسلّم المهام الطويلة إلى وكلاء moloko. التفاصيل: [apps/mcp/README.md](../../apps/mcp/README.md).

## التوثيق

| | |
|---|---|
| 📖 [فهرس التوثيق](../README.md) | أين تجد كل شيء |
| 🚀 [البدء](../getting-started.md) | التثبيت، الخطوات الأولى، التحديثات، النسخ الاحتياطية |
| ✨ [الميزات](../features.md) | ما تفعله كل ميزة وكيف تستخدمها |
| 🏗️ [البنية](../architecture.md) | كيف تتكامل الأجزاء معًا |
| 🔒 [الأمان](../security.md) | ما الذي يحمي بياناتك وجهازك |
| 🔌 [API](../api.md) | كل نقاط النهاية |
| 🗺️ [خارطة الطريق](../roadmap.md) | ما أُنجز وما الذي يأتي لاحقًا |
| 🧭 [القرارات](../decisions.md) | لماذا الأمور على ما هي عليه |

## التطوير

تحتاج إلى Docker وNode.js 22 و[uv](https://docs.astral.sh/uv/).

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

يُفتح التطبيق على http://localhost:3000، وتوثيق API على http://localhost:8000/api/docs.
كل الفحوص (ما يشغّله CI): `infrastructure/scripts/check.sh`.

<details>
<summary><b>بنية المستودع</b></summary>

| المسار | ما فيه |
|---|---|
| `apps/api/` | الواجهة الخلفية FastAPI: الموجّهات ← الخدمات ← المستودعات ← النماذج؛ ترحيلات Alembic؛ الاختبارات |
| `apps/web/` | تطبيق Next.js (App Router)، Tailwind، shadcn/ui، TanStack Query، next-intl (en، ru) |
| `apps/stt/` | خدمة محلية للتعرّف على الكلام (faster-whisper) |
| `apps/mcp/` | خادم MCP وhook لـ Claude Code لبيئة التطوير لديك |
| `apps/mac-island/` | رفيق اختياري لنظام macOS بأسلوب "Dynamic Island" |
| `packages/shared-types/` | أنواع TypeScript مولّدة من API |
| `infrastructure/` | ملفات Dockerfile، Caddy، سكربتات (التثبيت، النشر، النسخ الاحتياطية، الفحوص) |
| `docs/` | التوثيق |

</details>

## المساهمة

نرحّب بالـ issues وطلبات السحب (pull requests) — ابدأ بـ [CONTRIBUTING.md](../../CONTRIBUTING.md). أبلغ عن
المشكلات الأمنية بشكل خاص: [SECURITY.md](../../SECURITY.md). ملاحظات لوكلاء البرمجة:
[CLAUDE.md](../../CLAUDE.md).

## الترخيص

[Apache License 2.0](../../LICENSE). يُعرّف اسم moloko وشعار البقرة البكسلية هذا المشروع؛ نرجو
عدم استخدامهما لمنتج مختلف. إشعارات الأطراف الثالثة: [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).

</div>
