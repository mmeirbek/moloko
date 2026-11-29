<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · **Türkçe** · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*Bu bir çeviridir; İngilizce README ile farklılık gösterirse güncel olan İngilizce sürümdür.*

# moloko

**Kendi bilgisayarınızda, size ait bir yapay zekâ yol arkadaşı ve yapay zekâ ofisi.** moloko sizinle sohbet eder,
sizin için önemli olanları hatırlar ve arka planda gerçek işler yapan bir yapay zekâ ajanları ekibini yönetir:
araştırma, kod, incelemeler, çeviriler. Her şey size ait bir makinede çalışır; ona telefonunuzdan ve dizüstü
bilgisayarınızdan özel ağınız üzerinden erişirsiniz.

moloko açık kaynaklıdır (Apache-2.0) ve kendi sunucunuzda barındırılır: moloko bulutu yoktur, bizde bir hesabınız da
yoktur. Kendi yapay zekâ sağlayıcı anahtarlarınızı getirirsiniz ya da ücretsiz sağlayıcıları kullanırsınız ve her
çağrının ne kadara mal olduğunu görürsünüz.

## Bugün neler yapıyor

- Bağladığınız herhangi bir modelle **sohbet**: Anthropic, OpenAI, ücretsiz platformlar (Gemini, Groq, OpenRouter
  ve daha fazlası) ya da ChatGPT oturumunuzla Codex. Akışlı yanıtlar, geçmiş, dosyalar ve resimler, sesli giriş.
- **Hafıza**: sizinle ilgili sabitlenmiş bilgiler, uzun sohbetlerin sürekli güncellenen bir özeti ve tüm geçmiş
  sohbetleriniz, görevleriniz ve dosyalarınız üzerinde arama. Hafıza modellere her zaman talimat olarak değil, veri
  olarak aktarılır.
- **Ajanlar**: bir Orkestratör büyük bir görevi geçici yardımcılar arasında paylaştırır; kalıcı ajanlarınızın kendi
  modeli, talimatları, hafızası, araçları ve aylık bütçesi vardır.
- **İzin denetimli araçlar**: dosyalar, yalıtılmış bir Docker sanal alanında terminal, web, tarayıcı, GitHub ve MCP
  sunucuları. Riskli işlemler onayınızı bekler; her şey denetim kaydına yazılır.
- **Piksel ofis**: her karakter gerçek bir ajandır ve gerçek durumuna göre hareket eder.
- **Her yerde çalışır**: bir görevi dizüstünde başlatın, telefonda bitişini izleyin (yüklenebilir web uygulaması,
  anlık bildirimler).
- **Kontrol altında maliyetler**: yerleşik fiyatlar, istem önbellekleme, harcamayı durdurabilen aylık bir limit.
- **Yerel konuşma tanıma** (CPU'nuzda Whisper): sesi hiçbir yere göndermeden sesli giriş.

Sırada ne var ([yol haritası](../roadmap.md)): moloko sizinle ilgili bilgileri kendi kendine öğrenir, kendi
güncellediği bir profil tutar, roller üstlenir (arkadaş, mentor, öğretmen, koç), önemli olduğunda ilk mesajı kendisi
yazar, sesle yanıt verir, aralıklı tekrar ile öğrenmenize yardımcı olur ve bir MCP sunucusu olarak IDE'nize bağlanır.

## Kurulum

**Docker** yüklü, en az 4 GB belleğe (8 GB+ önerilir) ve yaklaşık 15 GB boş diske sahip bir Linux makinesine (ev
sunucusu, eski bir dizüstü ya da bir VPS) ihtiyacınız var.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Kurulum betiği makinenizi kontrol eder, moloko'yu `~/moloko` dizinine indirir, gizli anahtarları üretir, belleğinize
uygun bir konuşma modeli seçer, her şeyi derleyip başlatır ve sahip adınızı ve parolanızı sorar. Güncellemek için
aynı komutu yeniden çalıştırın.

moloko'yu telefonunuzdan ve diğer cihazlardan kullanmak için [Tailscale](https://tailscale.com/download) kurun ve
`--tailscale` ekleyin:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

Diğer seçenekler: `--stt small|medium|large-v3-turbo`, `--no-browser`, `--dir PATH`, `--ref TAG`.
Ayrıntılı kılavuz (Ubuntu ve Manjaro, yedekler, erişim kuralları): [docs/deployment.md](../deployment.md).

Kurulumdan sonra: **Ayarlar → Yapay zekâ sağlayıcıları** (Settings → AI providers) bölümünü açıp bir anahtar (ya da
ücretsiz bir sağlayıcı) ekleyin, ardından **Ayarlar → Maliyetler** (Settings → Costs) bölümünde "limitte durdur"
("stop at the limit") seçeneğiyle aylık bir limit belirleyin.

## Gizlilik ve güvenlik

- Verileriniz makinenizdeki PostgreSQL veritabanınızda kalır. Model sağlayıcıları yalnızca onlara gönderdiğinizi
  görür.
- moloko yalnızca `127.0.0.1` adresini dinler. Uzaktan erişim özel Tailscale ağınız üzerinden gerçekleşir.
- Ajanlar komutları sınırları olan yalıtılmış konteynerlerde çalıştırır; API anahtarları şifrelenir ve asla
  tarayıcıya ulaşmaz.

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
Tüm kontroller (CI'ın çalıştırdıkları): `infrastructure/scripts/check.sh`. Kodlama ajanları için notlar:
[CLAUDE.md](../../CLAUDE.md).

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## Belgeler

[Mimari](../architecture.md) · [API](../api.md) · [Veritabanı](../database.md) ·
[Güvenlik](../security.md) · [Dağıtım](../deployment.md) · [Kararlar](../decisions.md) ·
[Yol haritası](../roadmap.md) · [Harici depolar](../external-repositories.md) ·
[Üçüncü taraf lisansları](../../THIRD_PARTY_NOTICES.md)

## Katkıda bulunma

Issue'lar ve pull request'ler memnuniyetle karşılanır: bkz. [CONTRIBUTING.md](../../CONTRIBUTING.md). Güvenlik
sorunlarını gizli olarak bildirin: bkz. [SECURITY.md](../../SECURITY.md).

## Lisans

[Apache License 2.0](../../LICENSE). moloko adı ve piksel inek logosu bu projeyi tanımlar; lütfen bunları farklı
bir ürün için kullanmayın.
