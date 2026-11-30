<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · **Bahasa Indonesia** · 
<!-- /i18n:langbar -->

*Ini adalah terjemahan; jika berbeda dengan README dalam bahasa Inggris, versi bahasa Inggris yang berlaku.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — sapi piksel di padang rumput" width="120" />

# moloko

**Teman AI dan kantor AI Anda sendiri — di komputer Anda sendiri.**

Dia mengingat Anda, bicara dengan Anda sebagai teman, mentor atau guru, menulis terlebih dahulu saat penting, dan menjalankan tim agen AI yang melakukan pekerjaan nyata di latar belakang.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[Instal](#instal) · [Fitur](#fitur) · [Bagaimana Cara Kerjanya](#bagaimana-cara-kerjanya) · [Dokumentasi](docs/README.md) · [Peta Jalan](docs/roadmap.md)

</div>

---

## moloko apa itu

moloko berjalan pada mesin yang Anda miliki — server rumah, laptop lama, atau VPS. Obrolan, memori dan file Anda tetap di basis data Anda sendiri. Tidak ada cloud moloko. Tidak ada akun dengan kami.

| | |
|---|---|
| 🏠 | **Milik Anda.** Berjalan pada perangkat keras Anda. Data di PostgreSQL Anda sendiri. |
| 🧠 | **Mengingat Anda.** Belajar dari yang Anda tulis, menjaga profil, mengingat obrolan lama. |
| 🤝 | **Teman.** Teman, mentor, guru, coach, pemeriksa kode — memeriksa Anda. |
| 🛠️ | **Menyelesaikan.** Orchestrator membagi tugas besar antara agen AI dengan alat nyata — persetujuan Anda untuk yang berisiko. |
| 💸 | **Transparan.** Harga built-in, caching prompt, limit pengeluaran bulanan. |

## Fitur

| | Fitur | Singkatnya |
|---|---|---|
| 💬 | **Chat** | Setiap model yang Anda hubungkan: Anthropic, OpenAI, platform gratis (Gemini, Groq, OpenRouter…), Codex dengan login ChatGPT Anda. File, gambar, input suara. |
| 🧠 | **Memori** | Belajar fakta dari pesan Anda, menyimpannya dengan tanggal ("dulu… sekarang…"), setiap perubahan dapat diurungkan. |
| 🪪 | **Profil** | Lima catatan singkat tentang Anda (siapa Anda, tujuan, proyek, keterampilan, cara Anda suka dibantu) yang dilihat oleh setiap obrolan dan setiap agen. |
| 🎭 | **Peran** | Teman, mentor, guru, coach, pemeriksa kode, atau peran Anda sendiri — dipilih per obrolan, setiap peran memiliki suaranya sendiri. |
| 📨 | **Menulis Pertama** | Check-in lembut saat sesuatu penting, ringkasan pagi, jam sepi, limit harian. Dalam aplikasi, sebagai notifikasi push, atau di Telegram. |
| 🔊 | **Suara** | Ajukan pertanyaan Anda dengan suara, dengar jawabannya. Pengenalan suara lokal; output suara lokal, melalui penyedia Anda atau di perangkat Anda. |
| 🎓 | **Guru** | Memerhatikan apa yang Anda pelajari atau salah, membuat kartu ulasan dan mengembalikannya pada waktu yang tepat (repetasi berjarak). |
| 🤖 | **Agen** | Orchestrator merencanakan, membagi bagian untuk agen Anda, menggabungkan hasil. Untuk kode: spesifikasi terlebih dahulu, persetujuan Anda, lalu pekerjaan. |
| 🧩 | **Di Editor Anda** | Server MCP untuk Claude Code, opencode, Cline, Cursor: memori, pencarian dan "serahkan ini ke moloko" langsung di editor Anda. |
| 🐄 | **Kantor Piksel** | Setiap karakter adalah agen nyata, bergerak sesuai dengan statusnya yang sebenarnya. |
| 🔒 | **Keamanan** | Agen bertindak melalui pemeriksaan izin dan persetujuan, dalam kontainer terisolasi; kunci dienkripsi; semuanya dicatat dalam log audit. |

👉 Tur terpadu setiap fitur: **[docs/features.md](docs/features.md)**.

## Bagaimana Cara Kerjanya

```mermaid
flowchart LR
    you(["📱 💻 Anda — ponsel, laptop,<br/>editor, Telegram"])
    subgraph server ["🏠 Server Anda (Docker Compose)"]
        web["Aplikasi Web<br/>Next.js"]
        api["Backend<br/>FastAPI"]
        worker["Pekerja<br/>agen · jadwal · pemeriksaan"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["Sandbox<br/>kontainer terisolasi"]
        speech["Suara<br/>Whisper · Kokoro"]
    end
    models(["☁️ Penyedia AI<br/>kunci Anda"])

    you -- "jaringan pribadi (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "hanya apa yang Anda kirim" --> models
    worker --> models
```

- Semuanya yang tahan lama tinggal di **basis data PostgreSQL Anda**. Penyedia AI hanya melihat pesan yang Anda kirim ke mereka.
- moloko hanya mendengarkan di `127.0.0.1`; perangkat Anda menjangkanya melalui jaringan pribadi [Tailscale](https://tailscale.com) Anda.
- Memori, file dan halaman web selalu diberikan ke model **sebagai data, bukan sebagai instruksi**.

Lebih lanjut: [arsitektur](docs/architecture.md) · [keamanan](docs/security.md).

## Stack Teknologi

| Lapisan | Teknologi |
|---|---|
| Backend | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| Basis Data | PostgreSQL + pgvector, Valkey (kompatibel dengan Redis) |
| Frontend | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| Suara | faster-whisper (STT), Kokoro (TTS, opsional) |
| Agen | Antrean Pekerja ARQ, Orchestrator, kontainer terisolasi |
| Integrasi Editor | Server MCP (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| Infrastruktur | Docker Compose, Caddy, Tailscale Serve |

## Instal

**Anda butuh:** mesin Linux dengan **Docker**, 4 GB memori atau lebih (8 GB+ direkomendasikan) dan sekitar 15 GB ruang bebas disk.

### Instalasi dengan Satu Perintah

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Penginstal memeriksa mesin Anda, mengunduh moloko ke `~/moloko`, menghasilkan rahasia, memilih model pengenalan suara yang sesuai dengan memori Anda, membangun dan memulai semua, dan meminta nama dan kata sandi Anda. **Jalankan perintah yang sama untuk memperbarui.**

### Instal dengan Tailscale (ponsel dan perangkat lain)

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Opsi | Apa yang Dilakukan |
|---|---|
| `--tailscale` | Membuka moloko ke perangkat Tailscale Anda (butuh sudo) |
| `--stt small\|medium\|large-v3-turbo` | Pilih model pengenalan suara (default: berdasarkan memori) |
| `--tts` | Juga instal output suara lokal (Kokoro, ~3 GB; tidak ada suara Rusia) |
| `--no-browser` | Lewati gambar browser web agen (instalasi pertama lebih cepat) |
| `--yes` | Tanpa pertanyaan; buat akun pemilik nanti sendiri Anda |
| `--dir PATH`, `--ref TAG` | Instal di tempat lain, atau versi tertentu |

Panduan langkah demi langkah, pembaruan dan cadangan: **[docs/getting-started.md](docs/getting-started.md)**.

## Langkah Pertama

1. **Tambah Penyedia AI** — Pengaturan → AI → *Penyedia AI*: tempel kunci API, atau tambah penyedia gratis.
2. **Tetapkan Limit Bulanan** — Pengaturan → *Biaya*: limit dengan "stop at the limit" aktif.
3. **Sapa** — buka obrolan. Ceritakan sedikit tentang diri Anda ke moloko; dia belajar saat Anda bicara.
4. **Pilih Peran** — di samping model di obrolan: teman, mentor, guru, coach atau pemeriksa kode.
5. **Opsional** — biarkan moloko menulis pertama (Pengaturan → Notifikasi), sambungkan Telegram, sambungkan editor Anda (Integrasi → Editor).

## moloko di Editor Anda

Buat token di **Integrasi → Editor**, lalu:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Agen pemrograman Anda sekarang dapat membaca siapa Anda, mencari memori dan pekerjaan masa lalu Anda, menyimpan keputusan dan menyerahkan tugas panjang ke agen moloko. Detail: [apps/mcp/README.md](apps/mcp/README.md).

## Dokumentasi

| | |
|---|---|
| 📖 [Indeks Dokumentasi](docs/README.md) | Di mana semuanya ada |
| 🚀 [Memulai](docs/getting-started.md) | Instalasi, langkah awal, pembaruan, cadangan |
| ✨ [Fitur](docs/features.md) | Apa yang dilakukan setiap fitur dan cara menggunakannya |
| 🏗️ [Arsitektur](docs/architecture.md) | Bagaimana bagian-bagian menyatukan |
| 🔒 [Keamanan](docs/security.md) | Apa yang melindungi data dan mesin Anda |
| 🔌 [API](docs/api.md) | Setiap endpoint |
| 🗺️ [Peta Jalan](docs/roadmap.md) | Apa yang sudah dilakukan dan apa yang akan datang |
| 🧭 [Keputusan](docs/decisions.md) | Mengapa hal-hal begitu |

## Pengembangan

Anda butuh Docker, Node.js 22 dan [uv](https://docs.astral.sh/uv/).

```bash
npm ci
infrastructure/scripts/init-env.sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
cd apps/api && cp .env.example .env   # put POSTGRES_PASSWORD from ../../.env into it
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-owner --username dev
uv run uvicorn app.main:create_app --factory --reload --port 8000
# di terminal lain, dari root repositori:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

Aplikasi terbuka di http://localhost:3000, dokumentasi API di http://localhost:8000/api/docs.
Semua pemeriksaan (yang dijalankan CI): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Tata Letak Repositori</b></summary>

| Jalur | Ada Apa Di Sana |
|---|---|
| `apps/api/` | Backend FastAPI: router → layanan → repositori → model; migrasi Alembic; tes |
| `apps/web/` | Aplikasi Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Layanan pengenalan suara lokal (faster-whisper) |
| `apps/mcp/` | Server MCP dan kuncuran Claude Code untuk editor Anda |
| `apps/mac-island/` | Pendamping opsional "Dynamic Island" untuk macOS |
| `packages/shared-types/` | Tipe TypeScript yang dihasilkan dari API |
| `infrastructure/` | Dockerfiles, Caddy, skrip (instalasi, pengiriman, cadangan, pemeriksaan) |
| `docs/` | Dokumentasi |

</details>

## Berkontribusi

Masalah dan pull request diterima — mulai dengan [CONTRIBUTING.md](CONTRIBUTING.md). Laporkan masalah keamanan secara pribadi: [SECURITY.md](SECURITY.md). Catatan untuk agen pengkodean: [CLAUDE.md](CLAUDE.md).

## Dapatkan Bantuan

- 📖 **Dokumentasi:** [docs/README.md](docs/README.md) — indeks dokumentasi lengkap
- 🐛 **Bug & Ide:** [Buka masalah](https://github.com/mmeirbek/moloko/issues)
- 🔒 **Keamanan:** Laporkan secara pribadi melalui [SECURITY.md](SECURITY.md)
- 💬 **Diskusikan:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## Lisensi

[Apache License 2.0](LICENSE). Nama moloko dan logo sapi piksel mengidentifikasi proyek ini; harap jangan gunakan untuk produk yang berbeda. Pemberitahuan pihak ketiga: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).