<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · **Bahasa Indonesia**
<!-- /i18n:langbar -->

*Ini adalah terjemahan; jika berbeda dari README bahasa Inggris, versi bahasa Inggris yang berlaku.*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — seekor sapi piksel di padang rumput" width="120" />

# moloko

**Teman AI dan kantor AI milik Anda sendiri — di komputer Anda sendiri.**

Ia mengingat Anda, berbicara dengan Anda sebagai teman, mentor, atau guru, menyapa lebih dulu saat ada hal penting,<br/>
dan menjalankan tim agen AI yang mengerjakan pekerjaan nyata di latar belakang.

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[Instalasi](#instalasi) · [Fitur](#apa-yang-dilakukan-moloko) · [Cara kerjanya](#cara-kerjanya) · [Dokumentasi](../README.md) · [Peta jalan](../roadmap.md)

</div>

---

## Mengapa moloko

Sebagian besar asisten AI "pribadi" tinggal di server milik orang lain dan melupakan Anda di antara percakapan.
moloko berbeda:

- 🏠 **Ini milik Anda.** moloko berjalan di mesin milik Anda (server rumahan, laptop lama, VPS). Percakapan,
  memori, dan file Anda tetap berada di basis data Anda sendiri. Tidak ada cloud moloko dan tidak ada akun di tempat kami.
- 🧠 **Ia mengingat.** Ia mempelajari fakta tentang Anda dari apa yang *Anda* tulis, menyimpan profil singkat tentang siapa
  Anda, dan mengingat kembali percakapan serta pekerjaan sebelumnya saat relevan.
- 🤝 **Ia adalah teman, bukan sekadar chatbot.** Pilih peran — teman, mentor, guru, pelatih, peninjau
  kode — dan ia bisa menanyakan kabar Anda atas inisiatifnya sendiri, membacakan jawaban, dan membantu Anda belajar.
- 🛠️ **Ia menyelesaikan pekerjaan.** Seorang Orkestrator membagi tugas besar ke agen-agen AI yang memakai alat sungguhan
  (file, terminal yang terisolasi, web, GitHub) — dengan persetujuan Anda untuk apa pun yang berisiko.
- 💸 **Anda melihat setiap sen.** Harga bawaan, prompt caching, dan batas bulanan yang dapat menghentikan
  pengeluaran.

moloko adalah perangkat lunak sumber terbuka di bawah [Apache License 2.0](../../LICENSE).

## Apa yang dilakukan moloko

| | Fitur | Singkatnya |
|---|---|---|
| 💬 | **Obrolan** | Model apa pun yang Anda hubungkan: Anthropic, OpenAI, platform gratis (Gemini, Groq, OpenRouter…), Codex dengan login ChatGPT Anda. File, gambar, input suara. |
| 🧠 | **Memori** | Mempelajari fakta dari pesan Anda, menyimpannya beserta tanggal ("dulu… sekarang…"), setiap perubahan bisa dibatalkan. |
| 🪪 | **Profil** | Lima catatan singkat tentang Anda (siapa Anda, tujuan, proyek, keahlian, cara Anda suka dibantu) yang dilihat oleh setiap obrolan dan agen. |
| 🎭 | **Peran** | Teman, mentor, guru, pelatih, peninjau kode, atau buatan Anda sendiri — dipilih per obrolan, masing-masing dengan suaranya sendiri. |
| 📨 | **Menyapa lebih dulu** | Sapaan lembut saat ada hal penting, ringkasan pagi, jam tenang, batas harian. Di aplikasi, sebagai notifikasi push, atau di Telegram. |
| 🔊 | **Suara** | Ucapkan pertanyaan Anda, dengarkan jawabannya. Pengenalan suara lokal; keluaran suara secara lokal, melalui penyedia Anda, atau di perangkat Anda. |
| 🎓 | **Guru** | Memperhatikan apa yang sedang Anda pelajari atau di mana Anda keliru, membuat kartu ulasan, dan menghadirkannya kembali pada waktu yang tepat (pengulangan berjarak). |
| 🤖 | **Agen** | Orkestrator membuat rencana, menyerahkan bagian-bagian ke agen Anda, lalu menggabungkan hasilnya. Untuk kode: spesifikasi dulu, persetujuan Anda, baru pengerjaan. |
| 🧩 | **Di IDE Anda** | Server MCP untuk Claude Code, opencode, Cline, Cursor: memori, pencarian, dan "serahkan ini ke moloko" langsung di editor. |
| 🐄 | **Kantor piksel** | Setiap karakter adalah agen sungguhan yang bergerak sesuai keadaan sebenarnya. |
| 🔒 | **Keamanan** | Agen bertindak melalui pemeriksaan izin dan persetujuan, di dalam kontainer terisolasi; kunci dienkripsi; semuanya tercatat di log audit. |

👉 Tur terpandu untuk setiap fitur: **[docs/features.md](../features.md)**.

## Cara kerjanya

```mermaid
flowchart LR
    you(["📱 💻 Anda — ponsel, laptop,<br/>IDE, Telegram"])
    subgraph server ["🏠 Server Anda (Docker Compose)"]
        web["Aplikasi web<br/>Next.js"]
        api["Backend<br/>FastAPI"]
        worker["Worker<br/>agen · jadwal · sapaan"]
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
    api -- "hanya yang Anda kirim" --> models
    worker --> models
```

- Semua data yang bersifat tetap tersimpan di **PostgreSQL Anda**. Penyedia AI hanya melihat pesan yang Anda kirimkan kepada mereka.
- moloko hanya mendengarkan di `127.0.0.1`; perangkat Anda menjangkaunya melalui jaringan pribadi
  [Tailscale](https://tailscale.com) Anda.
- Memori, file, dan halaman web selalu diberikan kepada model **sebagai data, tidak pernah sebagai instruksi**.

Selengkapnya: [arsitektur](../architecture.md) · [keamanan](../security.md).

## Instalasi

**Yang Anda perlukan:** mesin Linux dengan **Docker**, memori 4 GB atau lebih (disarankan 8 GB+), dan sekitar
15 GB ruang disk kosong.

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Penginstal memeriksa mesin Anda, mengunduh moloko ke `~/moloko`, membuat rahasia, memilih model suara
yang sesuai dengan memori Anda, membangun dan menjalankan semuanya, lalu menanyakan nama dan kata sandi Anda.
**Jalankan perintah yang sama lagi untuk memperbarui.**

Untuk menggunakan moloko dari ponsel dan perangkat lain, instal [Tailscale](https://tailscale.com/download)
dan tambahkan `--tailscale`:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| Opsi | Fungsinya |
|---|---|
| `--tailscale` | Membuka moloko untuk perangkat Tailscale Anda (memerlukan sudo) |
| `--stt small\|medium\|large-v3-turbo` | Memilih model pengenalan suara (bawaan: sesuai memori) |
| `--tts` | Juga memasang keluaran suara lokal (Kokoro, ~3 GB; tanpa suara bahasa Rusia) |
| `--no-browser` | Melewati image peramban web untuk agen (instalasi pertama lebih cepat) |
| `--dir PATH`, `--ref TAG` | Memasang di lokasi lain, atau versi tertentu |

Panduan langkah demi langkah, pembaruan, dan cadangan: **[docs/getting-started.md](../getting-started.md)**.

## Langkah pertama

1. **Tambahkan penyedia AI** — Pengaturan (Settings) → AI → *Penyedia AI* (AI providers): tempelkan kunci API, atau tambahkan penyedia gratis.
2. **Tetapkan batas bulanan** — Pengaturan → *Biaya* (Costs): batas dengan opsi "berhenti saat mencapai batas" aktif.
3. **Ucapkan halo** — buka obrolan. Ceritakan sedikit tentang diri Anda kepada moloko; ia belajar sambil Anda mengobrol.
4. **Pilih peran** — di sebelah model dalam obrolan: teman, mentor, guru, pelatih, atau peninjau.
5. **Opsional** — biarkan moloko menyapa lebih dulu (Pengaturan → Notifikasi (Notifications)), hubungkan Telegram, hubungkan
   IDE Anda (Integrasi (Integrations) → IDE).

## moloko di editor Anda

Buat token di **Integrasi → IDE**, lalu:

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

Agen coding Anda kini bisa membaca siapa Anda, mencari di memori dan pekerjaan sebelumnya, menyimpan keputusan, dan
menyerahkan tugas panjang ke agen-agen moloko. Detail: [apps/mcp/README.md](../../apps/mcp/README.md).

## Dokumentasi

| | |
|---|---|
| 📖 [Indeks dokumentasi](../README.md) | Letak segala sesuatu |
| 🚀 [Memulai](../getting-started.md) | Instalasi, langkah pertama, pembaruan, cadangan |
| ✨ [Fitur](../features.md) | Apa yang dilakukan setiap fitur dan cara menggunakannya |
| 🏗️ [Arsitektur](../architecture.md) | Bagaimana bagian-bagiannya saling terhubung |
| 🔒 [Keamanan](../security.md) | Apa yang melindungi data dan mesin Anda |
| 🔌 [API](../api.md) | Setiap endpoint |
| 🗺️ [Peta jalan](../roadmap.md) | Apa yang sudah selesai dan apa yang berikutnya |
| 🧭 [Keputusan](../decisions.md) | Mengapa semuanya seperti ini |

## Pengembangan

Anda memerlukan Docker, Node.js 22, dan [uv](https://docs.astral.sh/uv/).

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
Semua pemeriksaan (yang dijalankan CI): `infrastructure/scripts/check.sh`.

<details>
<summary><b>Struktur repositori</b></summary>

| Jalur | Isinya |
|---|---|
| `apps/api/` | Backend FastAPI: router → service → repository → model; migrasi Alembic; pengujian |
| `apps/web/` | Aplikasi Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | Layanan pengenalan suara lokal (faster-whisper) |
| `apps/mcp/` | Server MCP dan hook Claude Code untuk IDE Anda |
| `apps/mac-island/` | Pendamping opsional bergaya "Dynamic Island" untuk macOS |
| `packages/shared-types/` | Tipe TypeScript yang dihasilkan dari API |
| `infrastructure/` | Dockerfile, Caddy, skrip (instalasi, deploy, cadangan, pemeriksaan) |
| `docs/` | Dokumentasi |

</details>

## Berkontribusi

Issue dan pull request sangat diterima — mulailah dengan [CONTRIBUTING.md](../../CONTRIBUTING.md). Laporkan
masalah keamanan secara pribadi: [SECURITY.md](../../SECURITY.md). Catatan untuk agen coding:
[CLAUDE.md](../../CLAUDE.md).

## Lisensi

[Apache License 2.0](../../LICENSE). Nama moloko dan logo sapi piksel menandai proyek ini; mohon
jangan gunakan keduanya untuk produk lain. Pemberitahuan pihak ketiga: [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).
