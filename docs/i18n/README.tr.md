<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · **Türkçe** · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Bu bir çeviridir; İngilizce README ile farklılık gösterirse geçerli olan İngilizce sürümdür.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — çayırda bir piksel inek" width="120" />

# moloko

**Kendi yapay zekâ arkadaşın ve yapay zekâ ofisin — kendi bilgisayarında.**

Seni hatırlar, seninle bir arkadaş, mentor ya da öğretmen gibi konuşur, önemli olduğunda ilk mesajı o atar<br/>
ve arka planda gerçek işler yapan bir yapay zekâ ajanı ekibini yönetir.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[Kurulum](#kurulum) · [Özellikler](#moloko-neler-yapar) · [Nasıl çalışır](#nasıl-çalışır) · [Belgeler](../README.md) · [Yol haritası](../roadmap.md)

</div>

---

## Neden moloko

"Kişisel" yapay zekâ asistanlarının çoğu başkasının sunucusunda yaşar ve sohbetler arasında seni unutur.
moloko farklıdır:

- 🏠 **Senindir.** Sahibi olduğun bir makinede çalışır (bir ev sunucusu, eski bir dizüstü bilgisayar, bir VPS). Sohbetlerin,
  hafızan ve dosyaların kendi veritabanında kalır. moloko bulutu yoktur, bizde bir hesabın da yoktur.
- 🧠 **Hatırlar.** *Senin* yazdıklarından senin hakkında bilgiler öğrenir, kim olduğuna dair kısa bir profil tutar
  ve geçmiş sohbetleri ve işleri gerektiğinde hatırlar.
- 🤝 **Sadece bir sohbet botu değil, bir yol arkadaşıdır.** Bir rol seç — arkadaş, mentor, öğretmen, koç, kod
  inceleyici — kendiliğinden hâlini hatırını sorabilir, yanıtları sesli okuyabilir ve öğrenmene yardım edebilir.
- 🛠️ **İş çıkarır.** Bir Orkestratör büyük görevleri gerçek araçlar kullanan yapay zekâ ajanları arasında paylaştırır
  (dosyalar, yalıtılmış bir terminal, web, GitHub) — riskli her şey için senin onayınla.
- 💸 **Her kuruşu görürsün.** Yerleşik fiyatlar, istem önbelleği (prompt caching) ve harcamayı durdurabilen aylık
  bir limit.

moloko, [Apache License 2.0](../../LICENSE) altında açık kaynaktır.

## moloko neler yapar

| | Özellik | Kısaca |
|---|---|---|
| 💬 | **Sohbet** | Bağladığın her model: Anthropic, OpenAI, ücretsiz platformlar (Gemini, Groq, OpenRouter…), ChatGPT girişinle Codex. Dosyalar, resimler, sesli giriş. |
| 🧠 | **Hafıza** | Mesajlarından bilgiler öğrenir, bunları tarihleriyle saklar ("eskiden… şimdi…"), her değişiklik geri alınabilir. |
| 🪪 | **Profil** | Senin hakkında, her sohbetin ve ajanın gördüğü beş kısa not (kim olduğun, hedeflerin, projelerin, becerilerin, nasıl yardım almayı sevdiğin). |
| 🎭 | **Roller** | Arkadaş, mentor, öğretmen, koç, kod inceleyici ya da kendi rolün — her sohbet için ayrı seçilir, her birinin kendi sesi vardır. |
| 📨 | **İlk mesajı o atar** | Önemli bir şey olduğunda nazik bir hatır sorma, sabah özeti, sessiz saatler, günlük sınır. Uygulamada, anlık bildirim olarak ya da Telegram'da. |
| 🔊 | **Ses** | Sorunu sesli sor, yanıtı dinle. Yerel konuşma tanıma; sesli yanıt yerelde, sağlayıcın üzerinden ya da cihazında. |
| 🎓 | **Öğretmen** | Neyi öğrendiğini ya da neyi yanlış yaptığını fark eder, tekrar kartları hazırlar ve bunları doğru zamanda yeniden karşına çıkarır (aralıklı tekrar). |
| 🤖 | **Ajanlar** | Bir Orkestratör plan yapar, parçaları ajanlarına dağıtır, sonuçları birleştirir. Kod için: önce bir şartname, sonra senin onayın, ardından iş. |
| 🧩 | **IDE'nde** | Claude Code, opencode, Cline, Cursor için bir MCP sunucusu: hafızan, araman ve "bunu moloko'ya ver" doğrudan editörde. |
| 🐄 | **Piksel ofis** | Her karakter gerçek bir ajandır ve gerçek durumuna göre hareket eder. |
| 🔒 | **Güvenlik** | Ajanlar izin kontrolleri ve onaylar üzerinden, yalıtılmış konteynerlerde çalışır; anahtarlar şifrelenir; her şey denetim kaydına yazılır. |

👉 Tüm özelliklerin rehberli turu: **[docs/features.md](../features.md)**.

## Nasıl çalışır

```mermaid
flowchart LR
    you(["📱 💻 Sen — telefon, dizüstü,<br/>IDE, Telegram"])
    subgraph server ["🏠 Senin sunucun (Docker Compose)"]
        web["Web uygulaması<br/>Next.js"]
        api["Arka uç<br/>FastAPI"]
        worker["Worker<br/>ajanlar · zamanlamalar · hatır sormalar"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Sandbox<br/>yalıtılmış konteynerler"]
        speech["Ses<br/>Whisper · Kokoro"]
    end
    models(["☁️ Yapay zekâ sağlayıcıları<br/>senin anahtarların"])

    you -- "özel ağ (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "yalnızca senin gönderdiğin" --> models
    worker --> models
```

- Kalıcı olan her şey **senin PostgreSQL'inde** durur. Yapay zekâ sağlayıcıları yalnızca onlara gönderdiğin mesajları görür.
- moloko yalnızca `127.0.0.1` üzerinde dinler; cihazların ona kendi özel
  [Tailscale](https://tailscale.com) ağın üzerinden ulaşır.
- Hafıza, dosyalar ve web sayfaları modellere her zaman **talimat olarak değil, veri olarak** verilir.

Daha fazlası: [mimari](../architecture.md) · [güvenlik](../security.md).

## Kurulum

**İhtiyacın olanlar:** **Docker** yüklü bir Linux makinesi, 4 GB veya daha fazla bellek (8 GB+ önerilir) ve yaklaşık
15 GB boş disk alanı.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Kurulum aracı makineni kontrol eder, moloko'yu `~/moloko` klasörüne indirir, gizli anahtarları oluşturur, belleğine uygun
bir konuşma modeli seçer, her şeyi derleyip başlatır ve adını ve parolanı sorar.
**Güncellemek için aynı komutu yeniden çalıştır.**

moloko'yu telefonundan ve diğer cihazlarından kullanmak için [Tailscale](https://tailscale.com/download) kur
ve `--tailscale` ekle:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Seçenek | Ne yapar |
|---|---|
| `--tailscale` | moloko'yu Tailscale cihazlarına açar (sudo gerekir) |
| `--stt small\|medium\|large-v3-turbo` | Konuşma tanıma modelini seçer (varsayılan: belleğe göre) |
| `--tts` | Yerel sesli yanıtı da kurar (Kokoro, ~3 GB; Rusça ses yok) |
| `--no-browser` | Ajanların web tarayıcısı imajını atlar (ilk kurulum daha hızlı) |
| `--dir PATH`, `--ref TAG` | Başka bir yere ya da belirli bir sürümü kurar |

Adım adım kılavuz, güncellemeler ve yedekler: **[docs/getting-started.md](../getting-started.md)**.

## İlk adımlar

1. **Bir yapay zekâ sağlayıcısı ekle** — Ayarlar (Settings) → Yapay zekâ (AI) → *Yapay zekâ sağlayıcıları* (AI providers): bir API anahtarı yapıştır ya da ücretsiz bir sağlayıcı ekle.
2. **Aylık bir limit belirle** — Ayarlar → *Maliyetler* (Costs): "limitte durdur" seçeneği açık bir limit.
3. **Merhaba de** — bir sohbet aç. moloko'ya kendinden biraz bahset; konuştukça öğrenir.
4. **Bir rol seç** — sohbette modelin yanında: arkadaş, mentor, öğretmen, koç ya da inceleyici.
5. **İsteğe bağlı** — moloko'nun ilk mesajı atmasına izin ver (Ayarlar → Bildirimler (Notifications)), Telegram'ı bağla,
   IDE'ni bağla (Entegrasyonlar (Integrations) → IDE).

## Editöründe moloko

**Entegrasyonlar → IDE** bölümünde bir token oluştur, ardından:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Kodlama ajanın artık kim olduğunu okuyabilir, hafızanda ve geçmiş işlerinde arama yapabilir, kararları kaydedebilir ve
uzun görevleri moloko'nun ajanlarına devredebilir. Ayrıntılar: [apps/mcp/README.md](../../apps/mcp/README.md).

## Belgeler

| | |
|---|---|
| 📖 [Belge dizini](../README.md) | Her şeyin nerede olduğu |
| 🚀 [Başlarken](../getting-started.md) | Kurulum, ilk adımlar, güncellemeler, yedekler |
| ✨ [Özellikler](../features.md) | Her özelliğin ne yaptığı ve nasıl kullanılacağı |
| 🏗️ [Mimari](../architecture.md) | Parçaların birbirine nasıl oturduğu |
| 🔒 [Güvenlik](../security.md) | Verilerini ve makineni neyin koruduğu |
| 🔌 [API](../api.md) | Tüm uç noktalar |
| 🗺️ [Yol haritası](../roadmap.md) | Neyin bittiği ve sırada ne olduğu |
| 🧭 [Kararlar](../decisions.md) | İşlerin neden böyle olduğu |

## Geliştirme

Docker, Node.js 22 ve [uv](https://docs.astral.sh/uv/) gerekir.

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

Uygulama http://localhost:3000 adresinde, API belgeleri http://localhost:8000/api/docs adresinde açılır.
Tüm kontroller (CI'ın çalıştırdıkları): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Depo yapısı</b></summary>

| Yol | Orada ne var |
|---|---|
| `apps/api/` | FastAPI arka ucu: router'lar → servisler → repository'ler → modeller; Alembic migrasyonları; testler |
| `apps/web/` | Next.js uygulaması (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Yerel konuşma tanıma servisi (faster-whisper) |
| `apps/mcp/` | IDE'n için MCP sunucusu ve Claude Code hook'u |
| `apps/mac-island/` | İsteğe bağlı macOS "Dynamic Island" yardımcısı |
| `packages/shared-types/` | API'den üretilen TypeScript tipleri |
| `infrastructure/` | Dockerfile'lar, Caddy, betikler (kurulum, dağıtım, yedekler, kontroller) |
| `docs/` | Belgeler |

</details>

## Katkıda bulunma

Issue'lar ve pull request'ler memnuniyetle karşılanır — [CONTRIBUTING.md](../../CONTRIBUTING.md) ile başla. Güvenlik
sorunlarını gizli olarak bildir: [SECURITY.md](../../SECURITY.md). Kodlama ajanları için notlar:
[CLAUDE.md](../../CLAUDE.md).

## Lisans

[Apache License 2.0](../../LICENSE). moloko adı ve piksel inek logosu bu projeyi tanımlar; lütfen bunları
farklı bir ürün için kullanma. Üçüncü taraf bildirimleri: [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).
