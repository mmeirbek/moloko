<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · **العربية** · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

<div dir="rtl">

*هذه ترجمة؛ إذا اختلفت عن ملف README الإنجليزي، فالنسخة الإنجليزية هي المعتمدة.*

# moloko

**رفيقك الذكي ومكتبك الذكي الخاص، على حاسوبك أنت.** يتحدث moloko معك، ويتذكر ما يهمك، ويدير فريقًا من وكلاء
الذكاء الاصطناعي ينجزون عملًا حقيقيًا في الخلفية: البحث، والبرمجة، والمراجعات، والترجمة. كل شيء يعمل على جهاز
تملكه، وتصل إليه من هاتفك وحاسوبك المحمول عبر شبكتك الخاصة.

moloko مفتوح المصدر (Apache-2.0) ومستضاف ذاتيًا: لا توجد سحابة moloko ولا حساب لدينا. تستخدم مفاتيحك الخاصة لمزودي
الذكاء الاصطناعي أو مزودين مجانيين، وترى تكلفة كل استدعاء.

## ما الذي يفعله اليوم

- **الدردشة** مع أي نموذج تربطه: Anthropic، وOpenAI، والمنصات المجانية (Gemini وGroq وOpenRouter وغيرها) أو Codex
  عبر تسجيل دخولك إلى ChatGPT. بث مباشر للردود، وسجل المحادثات، والملفات والصور، والإدخال الصوتي.
- **الذاكرة**: حقائق مثبتة عنك، وملخص متجدد للمحادثات الطويلة، وبحث في جميع محادثاتك ومهامك وملفاتك السابقة. تُمرَّر
  الذاكرة إلى النماذج دائمًا كبيانات، وليس كتعليمات أبدًا.
- **الوكلاء**: يوزّع المنسق (Orchestrator) المهمة الكبيرة على مساعدين مؤقتين؛ ولوكلائك الدائمين نموذجهم وتعليماتهم
  وذاكرتهم وأدواتهم وميزانيتهم الشهرية الخاصة.
- **أدوات مع التحقق من الأذونات**: الملفات، وطرفية داخل بيئة Docker معزولة، والويب، والمتصفح، وGitHub، وخوادم MCP.
  تنتظر الإجراءات الخطرة موافقتك، ويُسجَّل كل شيء في سجل التدقيق.
- **مكتب البكسل**: كل شخصية هي وكيل حقيقي وتتحرك وفق حالته الفعلية.
- **يعمل في كل مكان**: ابدأ مهمة على الحاسوب المحمول، وتابع انتهاءها على الهاتف (تطبيق ويب قابل للتثبيت، وإشعارات
  فورية).
- **التكاليف تحت السيطرة**: أسعار مدمجة، وتخزين مؤقت للموجّهات، وحد شهري يمكنه إيقاف الإنفاق.
- **التعرف المحلي على الكلام** (Whisper على معالجك المركزي): إدخال صوتي دون إرسال الصوت إلى أي مكان.

القادم ([خارطة الطريق](../roadmap.md)): يتعلم moloko حقائق عنك من تلقاء نفسه، ويحتفظ بملف تعريفي يحدّثه بنفسه، ويؤدي
أدوارًا (صديق، مرشد، معلم، مدرب)، ويبادر بالكتابة حين يكون الأمر مهمًا، ويجيب بالصوت، ويساعدك على التعلم بالتكرار
المتباعد، ويتصل ببيئة التطوير لديك كخادم MCP.

## التثبيت

تحتاج إلى جهاز Linux (خادم منزلي أو حاسوب محمول قديم أو خادم VPS) مثبت عليه **Docker**، وذاكرة 4 جيجابايت أو أكثر
(يُنصح بـ 8 جيجابايت أو أكثر)، ونحو 15 جيجابايت من المساحة الحرة على القرص.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

يفحص المثبِّت جهازك، وينزّل moloko إلى `~/moloko`، ويولّد الأسرار، ويختار نموذج كلام يناسب ذاكرتك، ويبني كل شيء
ويشغّله، ثم يطلب اسم المالك وكلمة المرور. شغّل الأمر نفسه مرة أخرى للتحديث.

لاستخدام moloko من هاتفك وأجهزتك الأخرى، ثبّت [Tailscale](https://tailscale.com/download) وأضف `--tailscale`:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

خيارات أخرى: `--stt small|medium|large-v3-turbo`، `--no-browser`، `--dir PATH`، `--ref TAG`.
دليل مفصل (Ubuntu وManjaro، والنسخ الاحتياطي، وقواعد الوصول): [docs/deployment.md](../deployment.md).

بعد التثبيت: افتح **الإعدادات ← مزودو الذكاء الاصطناعي** (Settings → AI providers) وأضف مفتاحًا (أو مزودًا مجانيًا)،
ثم **الإعدادات ← التكاليف** (Settings → Costs) وحدد حدًا شهريًا مع خيار «التوقف عند الحد» ("stop at the limit").

## الخصوصية والأمان

- تبقى بياناتك في قاعدة بيانات PostgreSQL الخاصة بك على جهازك. لا يرى مزودو النماذج إلا ما ترسله إليهم.
- يستمع moloko على `127.0.0.1` فقط. يمر الوصول عن بُعد عبر شبكة Tailscale الخاصة بك.
- ينفّذ الوكلاء الأوامر في حاويات معزولة ذات حدود؛ ومفاتيح API مشفرة ولا تصل إلى المتصفح أبدًا.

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

يفتح التطبيق على http://localhost:3000، ووثائق API على http://localhost:8000/api/docs.
جميع الفحوصات (ما يشغّله نظام CI): `infrastructure/scripts/check.sh`. ملاحظات لوكلاء البرمجة: [CLAUDE.md](../../CLAUDE.md).

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## التوثيق

[البنية](../architecture.md) · [API](../api.md) · [قاعدة البيانات](../database.md) ·
[الأمان](../security.md) · [النشر](../deployment.md) · [القرارات](../decisions.md) ·
[خارطة الطريق](../roadmap.md) · [المستودعات الخارجية](../external-repositories.md) ·
[تراخيص الأطراف الثالثة](../../THIRD_PARTY_NOTICES.md)

## المساهمة

نرحب بالـ Issues وطلبات الدمج (Pull Requests): راجع [CONTRIBUTING.md](../../CONTRIBUTING.md). أبلغ عن المشكلات
الأمنية بشكل خاص: راجع [SECURITY.md](../../SECURITY.md).

## الترخيص

[Apache License 2.0](../../LICENSE). يميّز اسم moloko وشعار البقرة البكسلية هذا المشروع؛ يُرجى عدم استخدامهما لمنتج
مختلف.

</div>
