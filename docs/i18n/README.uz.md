<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · **O‘zbekcha** · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Bu tarjima; agar u inglizcha README'dan farqli bo'lsa, inglizcha variant amaliy bo'ladi.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — pixel syr ekkan mezon" width="120" />

# moloko

**O'zingizning kompyuteringizda o'zingizning yechim va ofisingiz — moloko.**

O'zingizni eslab qoladi, siz bilan do'st, ustoz yoki o'qituvchi sifatida suhbatlashadi, zarur bo'ganda birinchidan yozadi va fonda haqiqiy ishlarni bajaradigan AI agentlar guruhini boshqaradi.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[O'rnatish](#o'rnatish) · [Imkoniyatlar](#imkoniyatlar) · [Qanday ishlaydi](#qanday-ishlaydi) · [Hujjatlar](docs/README.md) · [Yo'lxarita](docs/roadmap.md)

</div>

---

## moloko nima

moloko sizning qurilmangizda ishlaydi — uy serveri, eski noutbuk yoki VPS. Suhbatlaringiz, xotirangiz va fayllaringiz o'zingizning bazangizda saqlanadi. moloko buluti mavjud emas. Hisob-emis ro'yxatidan foydalanish shart emas.

| | |
|---|---|
| 🏠 | **Sizningiz.** O'zingizning qurilmangizda ishlaydi. Ma'lumotlaringiz PostgreSQL bazangizda saqlanadi. |
| 🧠 | **Eslab qoladi.** Siz yozgan narsalardan o'rganadi, profil saqlaydi, o'tgan suhbatlarni eslatadi. |
| 🤝 | **Sohbatchi.** Do'st, o'rganuvchi, o'qituvchi, ko'ch yordami, kod tekshiruvchi — siz bilan bog'lanadi. |
| 🛠️ | **Ishlaydi.** Orquestrator katta vazifalarni AI agentlar bo'lib chiqaradi — xarajatli amallarga ruxsat kerak. |
| 💸 | **Shaffaf.** Endi narxlar, sotuvlar va oylik cheklov — sotuvni to'xtatadi. |

## Imkoniyatlar

| | Imkoniyat | Qisqacha |
|---|---|---|
| 💬 | **Suhbat** | AI-provayderlar: Anthropic, OpenAI, bepul (Gemini, Groq, OpenRouter…), Codex sizning ChatGPT hisobingiz bilan. Fayllar, rasm, ovoz bilan kirish. |
| 🧠 | **Xotira** | Xabarlaringizdan faktlarni o'rgaydi, sanalar bilan saqlaydi ("eski… endi…"), har bir o'zgarishni qaytarish mumkin. |
| 🪪 | **Profil** | Besh ta'no (kimligingiz, maqsadlaringiz, loyihalar, ko'nikmalar, qanday yordam kerak) — har bir suhbat va agentda ko'rinadi. |
| 🎭 | **Rollar** | Do'st, o'rganuvchi, o'qituvchi, ko'ch yordami, kod tekshiruvchi, yoki o'zingizning — har bir suhbat uchun tanlanadi, har birning o'zingizning ovoz bor. |
| 📨 | **Birinchidan yozadi** | Nima narsa bo'ganda — yashirin, ertangi xabar, qushmayti va vaqt cheklovi — suhbatda, push bildirishnoma yoki Telegramda. |
| 🔊 | **Ovoz** | Savolingizni aytib bering, javobni tinglang. Mahalliy ovoz tanish; ovoz chiqarish mahalliy, provayder orqali yoki qurilmangizda. |
| 🎓 | **O'qituvchi** | Nimalarni o'rganayotganingiz yoki xato qilganingizni eslab qolaydi, takrorlash kartalar yaratadi va mos vaqtga qaytaradi (intervallik takrorlash). |
| 🤖 | **Agentlar** | Orquestrator rejani tashkil etadi, agentlar yechishi bajariladi va natija birlashtiriladi. Kod uchun: avval shartnomaga xizmat qiladi, sizning ruxsat, keyin ish. |
| 🧩 | **IDE-da** | Claude Code, opencode, Cline, Cursor uchun MCP-server: xotira, qidiruv va "moloko-ga berish" — editoringizda to'g'ridan-to'g'ri. |
| 🐄 | **Piksel ofisi** | Har bir xarakter — haqiqiy agent, uning holiga muvofiq harakat qiladi. |
| 🔒 | **Xavfsizlik** | Agentlar ruxsat va tasdiqlash orqali ishlaydi, alohida konteynerlarda; kalitlar shifrlangan; barchasi audit-jurnali. |

👉 Barcha imkoniyatlar yoxiruvchi: **[docs/features.md](docs/features.md)**.

## Qanday ishlaydi

```mermaid
flowchart LR
    you(["📱 💻 Siz — telefon, noutbuk,<br/>IDE, Telegram"])
    subgraph server ["🏠 Sizning serveringiz (Docker Compose)"]
        web["Veb-ilova<br/>Next.js"]
        api["Server<br/>FastAPI"]
        worker["Ishchi<br/>agentlar · jadvallar · tekshiruvlar"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Sandbox<br/>alohida konteynerlar"]
        speech["Ovoz<br/>Whisper · Kokoro"]
    end
    models(["☁️ AI-provayderlar<br/>sizning kalitlaringiz"])

    you -- "maxfiys tarmoq (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "faqat siz yuborgan" --> models
    worker --> models
```

- Barcha doimo ma'lumotlar **sizning PostgreSQL** da saqlanadi. AI provayderlar faqat siz yuborgan xabarlarni ko'radi.
- moloko faqat `127.0.0.1` da tingaydi; qurilmalaringiz maxfiy [Tailscale](https://tailscale.com) tarmoq orqali ulanadi.
- Xotira, fayllar va web-sahifalar hoshiga models-ga ma'lumot sifatida, buyruq sifatida emas beriladi.

Qo'shimcha: [arhitektura](docs/architecture.md) · [xavfsizlik](docs/security.md).

## Texnologiya stecki

| Qavat | Texnologiya |
|---|---|
| Server | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| Ma'lumotlar bazasi | PostgreSQL + pgvector, Valkey (Redis mosligi) |
| Interfeys | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| Ovoz | faster-whisper (STT), Kokoro (TTS, ixtiyoriy) |
| Agentlar | ARQ ishchi, orkestratyor, alohida konteynerlar |
| IDE integratsiyasi | MCP-server (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| Infrastruktura | Docker Compose, Caddy, Tailscale Serve |

## O'rnatish

**Kerak:** Linux qurilmasida **Docker**, 4 GB yoki undan ko'p xotira (8 GB+ tavsiya etiladi) va taxminan 15 GB bepul joy.

### Bitta buyruq bilan o'rnatish

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

O'rnatuvchi qurilmaning tekshiradi, moloko-ni `~/moloko` ga yuklaydi, kalitlarni yaratadi, xotira faylini tanlaydi, barchasini quradi va ishga tushiradi va sizning ismingiz va parolingizni so'raydi. **Yangilash uchun bir xil buyruqni qayta ishga tushiring.**

### Tailscale bilan o'rnatish (telefon va boshqa qurilmalar uchun)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Parametr | Nima qiladi |
|---|---|
| `--tailscale` | moloko-ni Tailscale qurilmalaringizga ochadi (sudo kerak) |
| `--stt small\|medium\|large-v3-turbo` | Ovoz tanish modelini tanlang (standart: xotira bo'yicha) |
| `--tts` | Lokal ovoz chiqarishni o'rnating (Kokoro, ~3 GB; rus tili mavjud emas) |
| `--no-browser` | agentlar veb-brauzer rasmini o'tkazing (tezroq birinchi o'rnatish) |
| `--yes` | Savolso'ramaslik; egaga hisobi keyin yarating |
| `--dir PATH`, `--ref TAG` | Boshqa joyga o'rnatish yoki aniq versiya |

Bosqich-bo'sqich qo'llanma, yangilanishlar va sembo'achalar: **[docs/getting-started.md](docs/getting-started.md)**.

## Birinchi qadamlar

1. **AI-provayderni qo'shing** — Sozlamalar → AI → *AI provayderlar*: API kalitni qo'shing yoki bepul provayderni qo'shing.
2. **Oylik cheklovni o'rnating** — Sozlamalar → *Narxlar*: oylik cheklov "stop at the limit" bilan.
3. **Salom aytib chiqing** — suhbatni oching. moloko-ga o'zingiz haqingizda nimalarni aytib bering; u o'rganadi.
4. **Rolni tanlang** — model keyinchalik: do'st, o'rganuvchi, o'qituvchi, ko'ch yordami yoki kod tekshiruvchi.
5. **Ixtiyoriy** — moloko-ga birinchidan yozishga ruxsat bering (Sozlamalar → Bildirishnomalar), Telegramni ulang, IDE-ni ulang (Integratsiyalar → IDE).

## IDE-da moloko

**Integratsiyalar → IDE** dan token yarating, keyin:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Sizning kodlash agentingiz endi sizning kimligingizni o'qiysiz, xotira va o'tgan ishlaringizni qidiradi, qarorlarni saqlaydi va uzoq vazifalarni moloko agentlariga beradi. Tafsilotlar: [apps/mcp/README.md](apps/mcp/README.md).

## Hujjatlar

| | |
|---|---|
| 📖 [Hujjatlar indeksi](docs/README.md) | Nima qayerda |
| 🚀 [Boshlanish](docs/getting-started.md) | O'rnatish, birinchi qadamlar, yangilanishlar, sembo'achalar |
| ✨ [Imkoniyatlar](docs/features.md) | Har bir imkoniyat nima qiladi va qanday foydalanish |
| 🏗️ [Arxitektura](docs/architecture.md) | Qismlar qanday bir-biriga bog'langan |
| 🔒 [Xavfsizlik](docs/security.md) | Sizning ma'lumotlaringiz va qurilmangiz nima qobiliyat qiladi |
| 🔌 [API](docs/api.md) | Barcha endpointlar |
| 🗺️ [Yo'lxarita](docs/roadmap.md) | Nima bajarildi va nima kelmoqda |
| 🧭 [Harakatlar](docs/decisions.md) | Nima uchun shunday |

## Rivojlantirish

Kerak: Docker, Node.js 22 va [uv](https://docs.astral.sh/uv/).

```bash
npm ci
infrastructure/scripts/init-env.sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
cd apps/api && cp .env.example .env   # put POSTGRES_PASSWORD from ../../.env into it
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-owner --username dev
uv run uvicorn app.main:create_app --factory --reload --port 8000
# boshqa terminalda, repositoriyaning ildizida:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

Ilova http://localhost:3000 da ochiladi, API hujjati http://localhost:8000/api/docs.
Barcha tekshiruvlar: `infrastructure/scripts/check.sh`.

<details>
<summary><b>Repositoriya tuzilishi</b></summary>

| Yo'l | Nima bor |
|---|---|
| `apps/api/` | FastAPI server: routlar → xizmatlar → repositoriyalar → modellar; Alembic migratsiyalar; testlar |
| `apps/web/` | Next.js ilovasi (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Mahalliy ovoz tanish xizmati (faster-whisper) |
| `apps/mcp/` | MCP-server va Claude Code qo'shimchasi IDEingiz uchun |
| `apps/mac-island/` | Ixtiyoriy macOS "Dynamic Island" hamrohi |
| `packages/shared-types/` | API dan yaratilgan TypeScript turlari |
| `infrastructure/` | Dockerfile'lar, Caddy, skriptlar (o'rnatish, deploy, sembo'achalar, tekshiruvlar) |
| `docs/` | Hujjatlar |

</details>

## Ishtirok etish

Xabarlar va pull requestlar hush keladi — [CONTRIBUTING.md](CONTRIBUTING.md) dan boshlang. Xavfsizlik muammolariga maxfiy: [SECURITY.md](SECURITY.md). Kod agentlari uchun eslatmalar: [CLAUDE.md](CLAUDE.md).

## Yordam olish

- 📖 **Hujjatlar:** [docs/README.md](docs/README.md) — to'liq hujjatlar indeksi
- 🐛 **Xatolar va takliflar:** [Open an issue](https://github.com/mmeirbek/moloko/issues)
- 🔒 **Xavfsizlik:** Maxfiy yuboring: [SECURITY.md](SECURITY.md)
- 💬 **Muzakira:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## Litsenziya

[Apache License 2.0](LICENSE). moloko nomi va piksel syr logotipi bu loyihani belgilaydi; uni boshqa mahsulot uchun foydalanmang. Third-party notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).