<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · **Türkçe** · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Bu bir çeviridir; İngilizce README ile farklıysa İngilizce versiyon geçerlidir.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — çimenler üzerindeki piksel inek" width="120" />

# moloko

**Kendi bilgisayarınızda çalışan kendi yapay zeka arkadaşınız ve yapay zeka ofisiniz.**

Sizi hatırlar, sizinle arkadaş, rehber veya öğretmen gibi konuşur, önemli olduğunda ilk mesajı atar ve arka planda gerçek iş yapmak için bir ekip yapay zeka aracısı çalıştırır.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[Kurulum](#kurulum) · [Özellikler](#özellikler) · [Nasıl Çalışır](#nasıl-çalışır) · [Dokümanlar](docs/README.md) · [Yol Haritası](docs/roadmap.md)

</div>

---

## moloko nedir

moloko sizin sahip olduğunuz bir makinede çalışır — ev sunucusu, eski dizüstü bilgisayar veya VPS. Sohbetleriniz, hafızanız ve dosyalarınız kendi veritabanınızda kalır. moloko bulutu yok. Bize ait bir hesabınız yok.

| | |
|---|---|
| 🏠 | **Sizin.** Kendi donanımınızda çalışır. Veriler PostgreSQL veritabanınızda kalır. |
| 🧠 | **Hatırlar.** Yazdığınız şeylerden öğrenir, profil tutar, geçmiş sohbetleri hatırlar. |
| 🤝 | **Arkadaş.** Arkadaş, rehber, öğretmen, koç, kod incelemeci — sizinle ilgilenir. |
| 🛠️ | **Yapar.** Orkestratör büyük işleri gerçek araçları kullanan yapay zeka aracıları arasında böler — riskli işler için onay gereklidir. |
| 💸 | **Şeffaf.** Yerleşik fiyatlar, mesaj önbelleği, aylık harcama sınırı. |

## Özellikler

| | Özellik | Kısa açıklama |
|---|---|---|
| 💬 | **Sohbet** | Bağladığınız her model: Anthropic, OpenAI, ücretsiz platformlar (Gemini, Groq, OpenRouter…), ChatGPT girişinizle Codex. Dosyalar, resimler, ses girişi. |
| 🧠 | **Hafıza** | Mesajlarınızdan gerçekler öğrenir, tarihlerle birlikte saklar ("eskiden… şimdi…"), her değişiklik geri alınabilir. |
| 🪪 | **Profili** | Sizin hakkında beş kısa not (kim olduğunuz, hedefleriniz, projeleriniz, becerileriniz, nasıl yardım edilmesini istediğiniz) ve her sohbet ve her aracı bunları görür. |
| 🎭 | **Roller** | Arkadaş, rehber, öğretmen, koç, kod incelemeci veya kendi rolünüz — her sohbet için seçilir, her rol kendi sesine sahiptir. |
| 📨 | **İlk mesajı atar** | Bir şey önemli olduğunda yumuşak bir kontrol, sabah özeti, sessiz saatler, günlük limit. Uygulama içinde, push bildirimi olarak veya Telegram'da. |
| 🔊 | **Ses** | Sorunuzu sesli olarak sorun, yanıtı dinleyin. Yerel ses tanıma; ses çıkışı yerel olarak, sağlayıcınız üzerinden veya cihazınızda. |
| 🎓 | **Öğretmen** | Ne öğrenmeye çalıştığınızı veya nerede hata yaptığınızı fark eder, gözden geçirme kartları oluşturur ve doğru zamanda geri getirir (aralıklı tekrarlama). |
| 🤖 | **Aracılar** | Bir orkestratör plan yapar, işleri aracılarınız arasında dağıtır ve sonuçları birleştirir. Kod için: önce bir belirtim, ardından onayınız, sonra iş. |
| 🧩 | **IDE'nizde** | Claude Code, opencode, Cline, Cursor için bir MCP sunucusu: hafızanız, aramanız ve "bunu moloko'ya ver" doğrudan editörünüzde. |
| 🐄 | **Piksel Ofisi** | Her karakter gerçek bir aracıdır ve gerçek durumuna göre hareket eder. |
| 🔒 | **Güvenlik** | Aracılar izin kontrolleri ve onaylar aracılığıyla hareket eder, izole konteynerlerde çalışır; anahtarlar şifrelenir; her şey denetim günlüğüne kaydedilir. |

👉 Her özellik için rehberli tur: **[docs/features.md](docs/features.md)**.

## Nasıl Çalışır

```mermaid
flowchart LR
    you(["📱 💻 Siz — telefon, dizüstü bilgisayar,<br/>IDE, Telegram"])
    subgraph server ["🏠 Sunucunuz (Docker Compose)"]
        web["Web uygulaması<br/>Next.js"]
        api["Arka uç<br/>FastAPI"]
        worker["Çalışan<br/>aracı · zamanlamalar · kontroller"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Kotu<br/>izole konteynerler"]
        speech["Ses<br/>Whisper · Kokoro"]
    end
    models(["☁️ Yapay zeka sağlayıcıları<br/>anahtarlarınız"])

    you -- "özel ağ (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "sadece gönderdiğiniz şey" --> models
    worker --> models
```

- Tüm kalıcı veriler **PostgreSQL veritabanınızda** yaşar. Yapay zeka sağlayıcıları, size gönderdiğiniz mesajları yalnızca görür.
- moloko yalnızca `127.0.0.1` adresini dinler; cihazlarınız özel [Tailscale](https://tailscale.com) ağınız üzerinden erişir.
- Hafıza, dosyalar ve web sayfaları her zaman modellere **veri olarak, talimat olarak değil** verilir.

Daha fazla bilgi: [mimari](docs/architecture.md) · [güvenlik](docs/security.md).

## Teknoloji Yığını

| Katman | Teknoloji |
|---|---|
| Arka uç | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| Veritabanı | PostgreSQL + pgvector, Valkey (Redis uyumlu) |
| Ön uç | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| Ses | faster-whisper (STT), Kokoro (TTS, opsiyonel) |
| Aracılar | ARQ iş sırası, orkestratör, izole konteynerler |
| IDE entegrasyonu | MCP sunucusu (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| Altyapı | Docker Compose, Caddy, Tailscale Serve |

## Kurulum

**İhtiyacınız olan:** **Docker** ile bir Linux makinesi, 4 GB veya daha fazla bellek (8 GB+ önerilen) ve yaklaşık 15 GB boş disk alanı.

### Tek komutla kurulum

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Kurucu makinenizi kontrol eder, moloko'yu `~/moloko`'ya indirir, sırları oluşturur, belleğinize uygun bir ses modeli seçer, her şeyi derler ve başlatır ve sizin adınızı ve şifrenizi ister. **Aynı komutu tekrar çalıştırarak güncelleyin.**

### Tailscale ile kurulum (telefon ve diğer cihazlar için)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Seçenek | Ne işe yarar |
|---|---|
| `--tailscale` | moloko'yu Tailscale cihazlarınıza açar (sudo gerektirir) |
| `--stt small\|medium\|large-v3-turbo` | Ses tanıma modelini seçin (varsayılan: belleğe göre) |
| `--tts` | Yerel ses çıkışı da kurun (Kokoro, ~3 GB; rus sesi yok) |
| `--no-browser` | Aracı tarayıcı imajını atlayın (ilk kurulum daha hızlı) |
| `--yes` | Soru sorma; sahip hesabını daha sonra kendiniz oluşturun |
| `--dir PATH`, `--ref TAG` | Başka bir konuma kurun veya belirli bir sürüm seçin |

Adım adım rehber, güncellemeler ve yedeklemeler: **[docs/getting-started.md](docs/getting-started.md)**.

## İlk Adımlar

1. **Bir yapay zeka sağlayıcısı ekleyin** — Ayarlar → Yapay Zeka → *Yapay Zeka Sağlayıcıları*: bir API anahtarı yapıştırın veya ücretsiz bir sağlayıcı ekleyin.
2. **Aylık bir limit belirleyin** — Ayarlar → *Maliyetler*: "sınırı aştığında durdur" seçeneğiyle açık bir limit.
3. **Merhaba deyin** — bir sohbet açın. moloko'ya kendiniz hakkında biraz anlatın; sohbet ederken öğrenir.
4. **Bir rol seçin** — sohbette modelin yanında: arkadaş, rehber, öğretmen, koç veya kod incelemeci.
5. **İsteğe bağlı** — moloko'ya ilk mesaj atmasına izin verin (Ayarlar → Bildirimler), Telegram'ı bağlayın, IDE'nizi bağlayın (Entegrasyonlar → IDE).

## moloko editörünüzde

**Entegrasyonlar → IDE** bölümünde bir token oluşturun, ardından:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Kodlama aracınız artık kim olduğunuzu okuyabilir, hafızanızı ve geçmiş işlerinizi arayabilir, kararları kaydedebilir ve uzun görevleri moloko'nun aracılarına devreder. Ayrıntılar: [apps/mcp/README.md](apps/mcp/README.md).

## Dokümanlar

| | |
|---|---|
| 📖 [Doküman dizini](docs/README.md) | Neredeyse her şey |
| 🚀 [Başlangıç](docs/getting-started.md) | Kurulum, ilk adımlar, güncellemeler, yedeklemeler |
| ✨ [Özellikler](docs/features.md) | Her özelliğin ne işe yaradığını ve nasıl kullanılacağını |
| 🏗️ [Mimari](docs/architecture.md) | Parçaların nasıl uylaştığını |
| 🔒 [Güvenlik](docs/security.md) | Verilerinizi ve makinenizi koruyanları |
| 🔌 [API](docs/api.md) | Her uç nokta |
| 🗺️ [Yol haritası](docs/roadmap.md) | Yapılanlar ve gelecek planlar |
| 🧭 [Kararlar](docs/decisions.md) | Neden şeyler bu şekildedir |

## Geliştirme

Docker, Node.js 22 ve [uv](https://docs.astral.sh/uv/) gereklidir.

```bash
npm ci
infrastructure/scripts/init-env.sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
cd apps/api && cp .env.example .env   # put POSTGRES_PASSWORD from ../../.env into it
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-owner --username dev
uv run uvicorn app.main:create_app --factory --reload --port 8000
# başka bir terminalde, depodaki kök dizinden:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

Uygulama http://localhost:3000'da açılır, API dokümanı http://localhost:8000/api/docs'da.
Tüm kontroller (CI'nin çalıştırdığı): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Depo düzeni</b></summary>

| Yol | İçindekiler |
|---|---|
| `apps/api/` | FastAPI arka uç: yönlendiriciler → hizmetler → depolar → modeller; Alembic göçleri; testler |
| `apps/web/` | Next.js uygulaması (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Yerel ses tanıma hizmeti (faster-whisper) |
| `apps/mcp/` | MCP sunucusu ve Claude Code kancası IDE'niz için |
| `apps/mac-island/` | İsteğe bağlı macOS "Dynamic Island" arkadaşı |
| `packages/shared-types/` | API'den oluşturulan TypeScript tipleri |
| `infrastructure/` | Dockerfile'lar, Caddy, betikler (kurulum, dağıtım, yedeklemeler, kontroller) |
| `docs/` | Dokümanlar |

</details>

## Katkıda Bulunma

Sorunlar ve pull request'ler memnuniyetle karşılaşılır — [CONTRIBUTING.md](CONTRIBUTING.md) ile başlayın. Güvenlik sorunlarını özel olarak bildirin: [SECURITY.md](SECURITY.md). Kodlama aracıları için notlar: [CLAUDE.md](CLAUDE.md).

## Yardım Alma

- 📖 **Dokümanlar:** [docs/README.md](docs/README.md) — tam doküman dizini
- 🐛 **Hatalar ve fikirler:** [Bir sorun açın](https://github.com/mmeirbek/moloko/issues)
- 🔒 **Güvenlik:** [SECURITY.md](SECURITY.md) aracılığıyla özel olarak bildirin
- 💬 **Tartışın:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## Lisans

[Apache License 2.0](LICENSE). moloko adı ve piksel inek logosu bu projeyi tanımlar; lütfen başka bir ürün için kullanmayın. Üçüncü parti bildirimleri: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).