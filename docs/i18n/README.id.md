<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · **Bahasa Indonesia**
<!-- /i18n:langbar -->

*Ini adalah terjemahan; jika berbeda dengan README berbahasa Inggris, versi bahasa Inggris yang berlaku.*

# moloko

**Pendamping AI dan kantor AI milik Anda sendiri, di komputer Anda sendiri.** moloko mengobrol dengan Anda, mengingat
hal-hal yang penting bagi Anda, dan menjalankan tim agen AI yang mengerjakan pekerjaan nyata di latar belakang: riset,
kode, review, terjemahan. Semuanya berjalan di mesin milik Anda; Anda mengaksesnya dari ponsel dan laptop melalui
jaringan pribadi Anda.

moloko bersifat open source (Apache-2.0) dan di-host sendiri: tidak ada cloud moloko dan tidak ada akun di tempat kami.
Anda memakai kunci penyedia AI Anda sendiri, atau menggunakan penyedia gratis, dan Anda bisa melihat biaya setiap
panggilan.

## Yang bisa dilakukan saat ini

- **Chat** dengan model apa pun yang Anda hubungkan: Anthropic, OpenAI, platform gratis (Gemini, Groq, OpenRouter,
  dan lainnya) atau Codex dengan login ChatGPT Anda. Streaming, riwayat, file dan gambar, input suara.
- **Memori**: fakta tentang Anda yang disematkan, ringkasan berjalan dari chat yang panjang, dan pencarian di semua
  chat, tugas, dan file Anda sebelumnya. Memori selalu diberikan ke model sebagai data, tidak pernah sebagai instruksi.
- **Agen**: Orchestrator membagi tugas besar ke beberapa pembantu sementara; agen permanen Anda sendiri memiliki model,
  instruksi, memori, alat, dan anggaran bulanan masing-masing.
- **Alat dengan pemeriksaan izin**: file, terminal di sandbox Docker yang terisolasi, web, browser, GitHub, dan server
  MCP. Tindakan berisiko menunggu persetujuan Anda; semuanya tercatat di log audit.
- **Kantor piksel**: setiap karakter adalah agen sungguhan dan bergerak sesuai keadaannya yang sebenarnya.
- **Bekerja di mana saja**: mulai tugas di laptop, lihat tugas itu selesai di ponsel (aplikasi web yang bisa
  dipasang, notifikasi push).
- **Biaya terkendali**: harga bawaan, prompt caching, dan batas bulanan yang bisa menghentikan pengeluaran.
- **Pengenalan suara lokal** (Whisper di CPU Anda): input suara tanpa mengirim audio ke mana pun.

Berikutnya ([roadmap](../roadmap.md)): moloko akan mempelajari fakta tentang Anda dengan sendirinya, menyimpan profil
yang ia kelola sendiri, mengambil peran (teman, mentor, guru, pelatih), menulis lebih dulu saat hal itu penting,
menjawab dengan suara, membantu Anda belajar dengan pengulangan berjarak (spaced repetition), dan terhubung ke IDE Anda
sebagai server MCP.

## Instalasi

Anda membutuhkan mesin Linux (server rumahan, laptop lama, atau VPS) dengan **Docker**, memori 4 GB atau lebih
(disarankan 8 GB+), dan sekitar 15 GB ruang disk kosong.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Installer akan memeriksa mesin Anda, mengunduh moloko ke `~/moloko`, membuat secret, memilih model suara yang sesuai
dengan memori Anda, mem-build dan menjalankan semuanya, lalu menanyakan nama pemilik dan kata sandi Anda. Jalankan
perintah yang sama lagi untuk memperbarui.

Untuk menggunakan moloko dari ponsel dan perangkat lain, pasang [Tailscale](https://tailscale.com/download) dan
tambahkan `--tailscale`:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

Opsi lain: `--stt small|medium|large-v3-turbo`, `--no-browser`, `--dir PATH`, `--ref TAG`.
Panduan lengkap (Ubuntu dan Manjaro, cadangan, aturan akses): [docs/deployment.md](../deployment.md).

Setelah instalasi: buka **Pengaturan → Penyedia AI** (Settings → AI providers) dan tambahkan kunci (atau penyedia
gratis), lalu **Pengaturan → Biaya** (Settings → Costs) dan tetapkan batas bulanan dengan "berhenti saat mencapai
batas" ("stop at the limit").

## Privasi dan keamanan

- Data Anda tetap berada di database PostgreSQL Anda di mesin Anda. Penyedia model hanya melihat apa yang Anda kirimkan
  kepada mereka.
- moloko hanya mendengarkan di `127.0.0.1`. Akses jarak jauh melewati jaringan Tailscale pribadi Anda.
- Agen menjalankan perintah di container terisolasi dengan batasan; kunci API dienkripsi dan tidak pernah sampai ke
  browser.

## Pengembangan

Anda membutuhkan Docker, Node.js 22, dan [uv](https://docs.astral.sh/uv/).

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

Aplikasi terbuka di http://localhost:3000, dokumentasi API di http://localhost:8000/api/docs.
Semua pemeriksaan (yang dijalankan CI): `infrastructure/scripts/check.sh`. Catatan untuk agen coding:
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

## Dokumentasi

[Arsitektur](../architecture.md) · [API](../api.md) · [Database](../database.md) ·
[Keamanan](../security.md) · [Deployment](../deployment.md) · [Keputusan](../decisions.md) ·
[Roadmap](../roadmap.md) · [Repositori eksternal](../external-repositories.md) ·
[Lisensi pihak ketiga](../../THIRD_PARTY_NOTICES.md)

## Berkontribusi

Issue dan pull request sangat diterima: lihat [CONTRIBUTING.md](../../CONTRIBUTING.md). Laporkan masalah keamanan
secara pribadi: lihat [SECURITY.md](../../SECURITY.md).

## Lisensi

[Apache License 2.0](../../LICENSE). Nama moloko dan logo sapi piksel menandai proyek ini; mohon jangan gunakan
keduanya untuk produk lain.
