<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · **O‘zbekcha** · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Bu tarjima; agar u inglizcha README’dan farq qilsa, inglizcha versiya amaldagi hisoblanadi.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — o‘tloqdagi piksel sigir" width="120" />

# moloko

**Sizning shaxsiy sun’iy intellekt hamrohingiz va SI-ofisingiz — o‘z kompyuteringizda.**

U sizni eslab qoladi, siz bilan do‘st, ustoz yoki o‘qituvchi sifatida suhbatlashadi, muhim paytda o‘zi birinchi yozadi<br/>
va fonda haqiqiy ish bajaradigan SI-agentlar jamoasini boshqaradi.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[O‘rnatish](#ornatish) · [Imkoniyatlar](#moloko-nima-qila-oladi) · [Bu qanday ishlaydi](#bu-qanday-ishlaydi) · [Hujjatlar](../README.md) · [Yo‘l xaritasi](../roadmap.md)

</div>

---

## Nima uchun moloko

Ko‘pchilik «shaxsiy» SI-yordamchilar birovning serverida yashaydi va suhbatlar orasida sizni unutib qo‘yadi.
moloko boshqacha:

- 🏠 **U sizniki.** U o‘zingizga tegishli mashinada ishlaydi (uy serveri, eski noutbuk, VPS). Chatlaringiz,
  xotirangiz va fayllaringiz o‘z ma’lumotlar bazangizda saqlanadi. Hech qanday moloko bulutini ham, bizda hisob ham yo‘q.
- 🧠 **U eslab qoladi.** U *siz* yozgan narsalardan siz haqingizdagi faktlarni bilib oladi, kim ekaningiz haqida
  qisqa profil yuritadi va o‘rni kelganda o‘tgan chatlar va ishlarni eslaydi.
- 🤝 **U shunchaki chat-bot emas, hamroh.** Rol tanlang — do‘st, ustoz, o‘qituvchi, murabbiy, kod
  tekshiruvchisi — va u o‘zi holingizdan xabar olishi, javoblarni ovoz chiqarib o‘qishi va o‘rganishingizga yordam berishi mumkin.
- 🛠️ **U ishni bitiradi.** Orkestrator katta vazifalarni haqiqiy vositalardan foydalanadigan SI-agentlar o‘rtasida taqsimlaydi
  (fayllar, izolyatsiyalangan terminal, internet, GitHub) — xavfli har qanday ish uchun esa sizning roziligingizni so‘raydi.
- 💸 **Har bir sentni ko‘rib turasiz.** O‘rnatilgan narxlar, promptlarni keshlash va xarajatni to‘xtata oladigan oylik
  limit.

moloko — [Apache License 2.0](../../LICENSE) litsenziyasi ostidagi ochiq kodli loyiha.

## moloko nima qila oladi

| | Imkoniyat | Qisqacha |
|---|---|---|
| 💬 | **Chat** | Siz ulagan istalgan model: Anthropic, OpenAI, bepul platformalar (Gemini, Groq, OpenRouter…), ChatGPT hisobingiz orqali kiriladigan Codex. Fayllar, rasmlar, ovozli kiritish. |
| 🧠 | **Xotira** | Xabarlaringizdan faktlarni bilib oladi, ularni sanalari bilan saqlaydi («ilgari… endi…»), har qanday o‘zgarishni bekor qilish mumkin. |
| 🪪 | **Profil** | Siz haqingizda beshta qisqa qayd (kim ekaningiz, maqsadlaringiz, loyihalaringiz, ko‘nikmalaringiz, qanday yordam sizga qulay) — ularni har bir chat va har bir agent ko‘radi. |
| 🎭 | **Rollar** | Do‘st, ustoz, o‘qituvchi, murabbiy, kod tekshiruvchisi yoki o‘zingizning rolingiz — har bir chat uchun alohida tanlanadi, har birining o‘z ovozi bor. |
| 📨 | **Birinchi yozadi** | Muhim narsa bo‘lganda ohista xabar oladi; ertalabki dayjest, sokin soatlar, kunlik chegara. Ilovada, push-bildirishnoma orqali yoki Telegram’da. |
| 🔊 | **Ovoz** | Savolingizni ayting — javobini eshiting. Nutqni aniqlash mahalliy; ovozlashtirish mahalliy, provayderingiz orqali yoki qurilmangizda. |
| 🎓 | **O‘qituvchi** | Nimani o‘rganayotganingiz yoki qayerda xato qilganingizni payqaydi, takrorlash kartochkalarini tuzadi va ularni o‘z vaqtida qaytaradi (oraliqli takrorlash). |
| 🤖 | **Agentlar** | Orkestrator reja tuzadi, qismlarni agentlaringizga topshiradi va natijalarni birlashtiradi. Kod uchun: avval spetsifikatsiya, keyin sizning roziligingiz, so‘ng ish. |
| 🧩 | **IDE’ingizda** | Claude Code, opencode, Cline, Cursor uchun MCP server: xotirangiz, qidiruv va «buni moloko’ga topshir» to‘g‘ridan-to‘g‘ri muharrirda. |
| 🐄 | **Piksel ofis** | Har bir personaj — haqiqiy agent va o‘zining real holatiga qarab harakatlanadi. |
| 🔒 | **Xavfsizlik** | Agentlar ruxsat tekshiruvlari va tasdiqlar orqali, izolyatsiyalangan konteynerlarda ishlaydi; kalitlar shifrlangan; hammasi audit jurnaliga yoziladi. |

👉 Barcha imkoniyatlar bo‘ylab batafsil sayohat: **[docs/features.md](../features.md)**.

## Bu qanday ishlaydi

```mermaid
flowchart LR
    you(["📱 💻 Siz — telefon, noutbuk,<br/>IDE, Telegram"])
    subgraph server ["🏠 Sizning serveringiz (Docker Compose)"]
        web["Veb-ilova<br/>Next.js"]
        api["Bekend<br/>FastAPI"]
        worker["Vorker<br/>agentlar · jadvallar · xabar olishlar"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Qumdon<br/>izolyatsiyalangan konteynerlar"]
        speech["Nutq<br/>Whisper · Kokoro"]
    end
    models(["☁️ SI-provayderlar<br/>sizning kalitlaringiz"])

    you -- "shaxsiy tarmoq (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "faqat siz yuborgan narsa" --> models
    worker --> models
```

- Uzoq saqlanadigan hamma narsa **sizning PostgreSQL’ingizda** turadi. SI-provayderlar faqat siz yuborgan xabarlarni ko‘radi.
- moloko faqat `127.0.0.1` manzilini tinglaydi; qurilmalaringiz unga o‘zingizning shaxsiy
  [Tailscale](https://tailscale.com) tarmog‘ingiz orqali ulanadi.
- Xotira, fayllar va veb-sahifalar modellarga doimo **ko‘rsatma sifatida emas, ma’lumot sifatida** beriladi.

Batafsil: [arxitektura](../architecture.md) · [xavfsizlik](../security.md).

## O‘rnatish

**Sizga kerak:** **Docker** o‘rnatilgan Linux mashinasi, 4 GB yoki undan ko‘p operativ xotira (8 GB+ tavsiya etiladi) va taxminan
15 GB bo‘sh disk joyi.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

O‘rnatuvchi mashinangizni tekshiradi, moloko’ni `~/moloko` ga yuklab oladi, maxfiy kalitlarni yaratadi, xotirangizga mos
nutqni aniqlash modelini tanlaydi, hammasini yig‘ib ishga tushiradi va ismingiz hamda parolingizni so‘raydi.
**Yangilash uchun xuddi shu buyruqni qayta ishga tushiring.**

moloko’dan telefon va boshqa qurilmalardan foydalanish uchun [Tailscale](https://tailscale.com/download) o‘rnating
va `--tailscale` qo‘shing:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Parametr | Nima qiladi |
|---|---|
| `--tailscale` | moloko’ni Tailscale’dagi qurilmalaringiz uchun ochadi (sudo kerak) |
| `--stt small\|medium\|large-v3-turbo` | Nutqni aniqlash modelini tanlash (standart — xotira hajmiga qarab) |
| `--tts` | Mahalliy ovozlashtirishni ham o‘rnatadi (Kokoro, ~3 GB; rus tilidagi ovoz yo‘q) |
| `--no-browser` | Agentlar uchun veb-brauzer obrazini o‘tkazib yuborish (birinchi o‘rnatish tezroq bo‘ladi) |
| `--dir PATH`, `--ref TAG` | Boshqa joyga yoki aniq versiyani o‘rnatish |

Bosqichma-bosqich qo‘llanma, yangilanishlar va zaxira nusxalar: **[docs/getting-started.md](../getting-started.md)**.

## Dastlabki qadamlar

1. **SI-provayder qo‘shing** — Sozlamalar → SI → *SI-provayderlar* (Settings → AI → AI providers): API kalitini joylang yoki bepul provayder qo‘shing.
2. **Oylik limit belgilang** — Sozlamalar → *Xarajatlar* (Settings → Costs): «limitga yetganda to‘xtatish» (stop at the limit) yoqilgan limit.
3. **Salom bering** — chatni oching. moloko’ga o‘zingiz haqingizda biroz aytib bering; u suhbat davomida o‘rganib boradi.
4. **Rol tanlang** — chatdagi model yonida: do‘st, ustoz, o‘qituvchi, murabbiy yoki tekshiruvchi.
5. **Ixtiyoriy** — moloko’ga birinchi yozishga ruxsat bering (Sozlamalar → Bildirishnomalar (Settings → Notifications)), Telegram’ni ulang, o‘z
   IDE’ingizni ulang (Integratsiyalar → IDE (Integrations → IDE)).

## Muharriringizdagi moloko

**Integratsiyalar → IDE** bo‘limida token yarating, so‘ng:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Endi dasturlash agentingiz kim ekaningizni bila oladi, xotirangiz va o‘tgan ishlaringiz bo‘yicha qidira oladi, qarorlarni saqlab,
uzoq vazifalarni moloko agentlariga topshira oladi. Batafsil: [apps/mcp/README.md](../../apps/mcp/README.md).

## Hujjatlar

| | |
|---|---|
| 📖 [Hujjatlar mundarijasi](../README.md) | Nima qayerda joylashgani |
| 🚀 [Ishni boshlash](../getting-started.md) | O‘rnatish, dastlabki qadamlar, yangilanishlar, zaxira nusxalar |
| ✨ [Imkoniyatlar](../features.md) | Har bir imkoniyat nima qiladi va undan qanday foydalanish kerak |
| 🏗️ [Arxitektura](../architecture.md) | Qismlar bir-biriga qanday bog‘lanadi |
| 🔒 [Xavfsizlik](../security.md) | Ma’lumotlaringiz va mashinangizni nima himoya qiladi |
| 🔌 [API](../api.md) | Barcha endpointlar |
| 🗺️ [Yo‘l xaritasi](../roadmap.md) | Nima qilindi va keyin nima bo‘ladi |
| 🧭 [Qarorlar](../decisions.md) | Nega hammasi aynan shunday |

## Ishlab chiqish

Sizga Docker, Node.js 22 va [uv](https://docs.astral.sh/uv/) kerak bo‘ladi.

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

Ilova http://localhost:3000 manzilida, API hujjatlari esa http://localhost:8000/api/docs manzilida ochiladi.
Barcha tekshiruvlar (CI ishga tushiradigan narsa): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Repozitoriy tuzilishi</b></summary>

| Yo‘l | U yerda nima bor |
|---|---|
| `apps/api/` | FastAPI bekendi: routerlar → servislar → repozitoriylar → modellar; Alembic migratsiyalari; testlar |
| `apps/web/` | Next.js ilovasi (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Mahalliy nutqni aniqlash servisi (faster-whisper) |
| `apps/mcp/` | IDE’ingiz uchun MCP server va Claude Code hook’i |
| `apps/mac-island/` | macOS uchun ixtiyoriy «Dynamic Island» hamrohi |
| `packages/shared-types/` | API’dan generatsiya qilingan TypeScript turlari |
| `infrastructure/` | Dockerfile’lar, Caddy, skriptlar (o‘rnatish, deploy, zaxira nusxalar, tekshiruvlar) |
| `docs/` | Hujjatlar |

</details>

## Hissa qo‘shish

Issue va pull request’larni mamnuniyat bilan qabul qilamiz — [CONTRIBUTING.md](../../CONTRIBUTING.md) dan boshlang. Xavfsizlik
muammolari haqida maxfiy xabar bering: [SECURITY.md](../../SECURITY.md). Dasturlash agentlari uchun eslatmalar:
[CLAUDE.md](../../CLAUDE.md).

## Litsenziya

[Apache License 2.0](../../LICENSE). moloko nomi va piksel sigir logotipi ushbu loyihani bildiradi; iltimos,
ulardan boshqa mahsulot uchun foydalanmang. Uchinchi tomon bildirishnomalari: [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).
