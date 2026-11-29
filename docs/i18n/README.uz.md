<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · **O‘zbekcha** · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Bu tarjima; agar u inglizcha README’dan farq qilsa, inglizcha versiya amaldagi hisoblanadi.*

# moloko

**O‘z kompyuteringizdagi shaxsiy AI hamrohingiz va AI ofisingiz.** moloko siz bilan suhbatlashadi,
siz uchun muhim narsalarni eslab qoladi va fon rejimida haqiqiy ishlarni bajaradigan AI agentlar
jamoasini boshqaradi: tadqiqot, kod, ko‘rib chiqish (review), tarjimalar. Hammasi o‘zingizga tegishli
mashinada ishlaydi; unga telefon va noutbukdan shaxsiy tarmog‘ingiz orqali ulanasiz.

moloko ochiq manbali (Apache-2.0) va o‘zingiz joylashtiradigan loyiha: moloko bulut xizmati ham, bizda
hisob ham yo‘q. O‘z AI provayder kalitlaringizdan yoki bepul provayderlardan foydalanasiz va har bir
chaqiruv qancha turishini ko‘rib turasiz.

## Hozir nimalar qila oladi

- Ulangan istalgan model bilan **chat**: Anthropic, OpenAI, bepul platformalar (Gemini, Groq,
  OpenRouter va boshqalar) yoki ChatGPT hisobingiz orqali kiriladigan Codex. Oqimli javob, tarix,
  fayllar va rasmlar, ovozli kiritish.
- **Xotira**: siz haqingizdagi mahkamlangan faktlar, uzun chatlarning joriy xulosasi hamda barcha
  oldingi chatlar, vazifalar va fayllar bo‘yicha qidiruv. Xotira modellarga doim ko‘rsatma sifatida
  emas, ma’lumot sifatida uzatiladi.
- **Agentlar**: Orkestrator katta vazifani vaqtinchalik yordamchilar o‘rtasida taqsimlaydi; doimiy
  agentlaringizning o‘z modeli, ko‘rsatmalari, xotirasi, vositalari va oylik byudjeti bor.
- **Ruxsatlarni tekshiradigan vositalar**: fayllar, izolyatsiyalangan Docker sandboxidagi terminal,
  veb, brauzer, GitHub va MCP serverlari. Xavfli amallar sizning tasdig‘ingizni kutadi; hammasi audit
  jurnaliga yoziladi.
- **Pikselli ofis**: har bir personaj haqiqiy agent bo‘lib, o‘zining real holatiga mos harakatlanadi.
- **Hamma joyda ishlaydi**: vazifani noutbukda boshlang va uning tugashini telefonda kuzating
  (o‘rnatiladigan veb-ilova, push-bildirishnomalar).
- **Xarajatlar nazoratda**: o‘rnatilgan narxlar, promptlarni keshlash, sarflashni to‘xtata oladigan
  oylik limit.
- **Nutqni mahalliy aniqlash** (CPU’ingizdagi Whisper): audioni hech qayerga yubormasdan ovozli
  kiritish.

Keyingi rejalar ([yo‘l xaritasi](../roadmap.md)): moloko siz haqingizdagi faktlarni o‘zi o‘rganadi,
o‘zi yuritadigan profil saqlaydi, rollarni (do‘st, murabbiy, o‘qituvchi, kouch) bajaradi, muhim
paytda birinchi bo‘lib yozadi, ovoz bilan javob beradi, intervalli takrorlash orqali o‘rganishga
yordam beradi va IDE’ingizga MCP server sifatida ulanadi.

## O‘rnatish

Sizga **Docker** o‘rnatilgan, kamida 4 GB xotirali (8 GB va undan ko‘p tavsiya etiladi) va diskda
taxminan 15 GB bo‘sh joyi bor Linux mashinasi (uy serveri, eski noutbuk yoki VPS) kerak.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

O‘rnatuvchi mashinangizni tekshiradi, moloko’ni `~/moloko` ga yuklab oladi, maxfiy kalitlarni
yaratadi, xotirangizga mos nutqni aniqlash modelini tanlaydi, hammasini yig‘ib ishga tushiradi va
egasining ismi hamda parolini so‘raydi. Yangilash uchun xuddi shu buyruqni qayta ishga tushiring.

moloko’dan telefon va boshqa qurilmalardan foydalanish uchun
[Tailscale](https://tailscale.com/download) ni o‘rnating va `--tailscale` qo‘shing:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

Boshqa parametrlar: `--stt small|medium|large-v3-turbo`, `--no-browser`, `--dir PATH`, `--ref TAG`.
Batafsil qo‘llanma (Ubuntu va Manjaro, zaxira nusxalar, kirish qoidalari):
[docs/deployment.md](../deployment.md).

O‘rnatgandan so‘ng **Sozlamalar → AI provayderlar** (**Settings → AI providers**) bo‘limini oching va
kalit (yoki bepul provayder) qo‘shing, keyin **Sozlamalar → Xarajatlar** (**Settings → Costs**)
bo‘limida «limitga yetganda to‘xtatish» ("stop at the limit") bilan oylik limit belgilang.

## Maxfiylik va xavfsizlik

- Ma’lumotlaringiz mashinangizdagi o‘z PostgreSQL bazangizda qoladi. Model provayderlari faqat siz
  ularga yuborgan narsani ko‘radi.
- moloko faqat `127.0.0.1` manzilini tinglaydi. Masofaviy kirish shaxsiy Tailscale tarmog‘ingiz orqali
  amalga oshadi.
- Agentlar buyruqlarni cheklovlari bo‘lgan izolyatsiyalangan konteynerlarda bajaradi; API kalitlari
  shifrlangan holda saqlanadi va hech qachon brauzerga yetib bormaydi.

## Ishlab chiqish

Sizga Docker, Node.js 22 va [uv](https://docs.astral.sh/uv/) kerak.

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

Ilova http://localhost:3000 da, API hujjatlari http://localhost:8000/api/docs da ochiladi.
Barcha tekshiruvlar (CI ishga tushiradigan): `infrastructure/scripts/check.sh`. Kod yozuvchi AI
agentlar uchun eslatmalar: [CLAUDE.md](../../CLAUDE.md).

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## Hujjatlar

[Arxitektura](../architecture.md) · [API](../api.md) · [Ma’lumotlar bazasi](../database.md) ·
[Xavfsizlik](../security.md) · [Joylashtirish](../deployment.md) · [Qarorlar](../decisions.md) ·
[Yo‘l xaritasi](../roadmap.md) · [Tashqi repozitoriylar](../external-repositories.md) ·
[Uchinchi tomon litsenziyalari](../../THIRD_PARTY_NOTICES.md)

## Hissa qo‘shish

Issue va pull request’lar mamnuniyat bilan qabul qilinadi: [CONTRIBUTING.md](../../CONTRIBUTING.md)
ga qarang. Xavfsizlik muammolari haqida maxfiy xabar bering: [SECURITY.md](../../SECURITY.md) ga
qarang.

## Litsenziya

[Apache License 2.0](../../LICENSE). moloko nomi va pikselli sigir logotipi ushbu loyihani
bildiradi; iltimos, ulardan boshqa mahsulot uchun foydalanmang.
