# Видеостудия (TikTok / YouTube Shorts) — дизайн

Issue #68. Источник: исследование 2026-12-03 (`moloko-night/research/tiktok-design.md`), здесь —
часть, по которой строится этот PR (пункты 1–4 плана). Разделы для владельца — по-русски,
технические — по-английски.

## Монетизация в двух строках

Казахстан не входит в TikTok Creator Rewards Program (8 стран: US, UK, DE, FR, JP, KR, BR, MX), а
YouTube Partner Program в KZ доступна — поэтому видео делается так, чтобы тот же файл годился для
YouTube Shorts и Reels: свой голос и сценарий по умолчанию (оригинальность), синтез только для
черновика, музыка не вшивается (звук добавляется в приложении).

### Оригинальность, ИИ, музыка — правила, которые формируют дизайн

- **Неоригинальный контент не попадает в «Рекомендации»**: официально — «unoriginal or reproduced
  content that does not have any new or creative changes»
  ([Community Guidelines](https://www.tiktok.com/community-guidelines/en/integrity-authenticity/)).
  Повторные нарушения — временное исключение аккаунта из ленты.
- **Самый рискованный формат** — массовые слайдшоу «стоковое видео + шаблонный ИИ-голос»: их чаще
  всего помечают как неоригинальные (вторичные источники:
  [socialboostdigital](https://socialboostdigital.com/blog/tiktok-creator-rewards-unoriginal-content-flag),
  [openclip](https://openclip.app/guides/tiktok-slideshow-unoriginal-content-flag)). Прямого
  запрета ИИ в правилах нет. **Решение для дизайна: по умолчанию — твой голос, твой сценарий, твои
  кадры (запись экрана, доска, телефон); стоки — только как вставки, синтез речи — для черновика.**
- **Маркировка ИИ**: реалистичные ИИ-изображения/видео/голос надо помечать переключателем
  «AI-generated»; TikTok сам ставит метку по C2PA-метаданным, и снять её нельзя
  ([TikTok Help](https://support.tiktok.com/en/using-tiktok/creating-videos/ai-generated-content),
  [Newsroom 11.2025](https://newsroom.tiktok.com/more-ways-to-spot-shape-and-understand-ai-generated-content?lang=en-GB)).
  Озвучка TTS по тексту обычно не считается «реалистичной подделкой», но это трактовка
  вторичного источника. moloko будет напоминать про переключатель, если в видео есть ИИ-кадры.
- **Музыка**: личный аккаунт может брать звуки из общей библиотеки TikTok внутри приложения;
  бизнес-аккаунт — только Commercial Music Library; чужая музыка, вшитая в файл, — риск
  заглушения/удаления ([Soundstripe](https://www.soundstripe.com/blogs/tiktok-music-licensing-rules)).
  **Решение: moloko не вшивает популярную музыку; звук добавляешь ты в приложении при публикации**
  (это ещё и помогает охвату). Опционально — тихая подложка из Pixabay Music.
- **Аккаунт оставляем личным** (не бизнес): бизнес-аккаунт лишает трендовых звуков.


## Architecture

### Constraints that drive the design

- 12 threads, 15 GB RAM (13 GB used at the time of the benchmark), no GPU. Whisper (`stt`, 6 CPUs,
  4 GB) and optional Kokoro (`tts`, 4 CPUs, 3 GB) already exist. → **One render at a time**, render
  service capped at 6 CPUs / 2 GB, renders queued, never parallel with heavy STT jobs.
- AGENTS.md: new containers/volumes need the owner's review; tools only via `ToolRunner`; status
  changes write events in the same transaction; no hard-coded keys/hosts; GPL code is never copied
  in; every new dependency gets a register row.
- iPhone 14 (390×844) is a first-class client.

### Components

```mermaid
flowchart LR
    agent["Video agent<br/>(native runtime)"] -- "tools via ToolRunner" --> api["backend<br/>videos service"]
    web["web /videos<br/>(iPhone)"] -- "REST + WS events" --> api
    api --> pg[("PostgreSQL<br/>video_* tables")]
    api -- "enqueue" --> worker["ARQ worker<br/>video pipeline job"]
    worker -- "voice" --> tts["tts (Kokoro) / provider TTS"]
    worker -- "word timestamps" --> stt["stt (Whisper)"]
    worker -- "stock download (egress)" --> stock["Pexels / Pixabay"]
    worker -- "EDL JSON" --> render["render service<br/>ffmpeg + Python, no internet"]
    worker & render & api --- media[("media volume<br/>/data/media on the data disk")]
```

**Media storage.** New named volume `media` (`MEDIA_VOLUME`, default `moloko_media`) mounted at
`/data/media` in backend, worker and render; on the new disk it is a bind-backed volume
(`driver_opts: type=none, o=bind, device=${MEDIA_DIR}`), e.g. `MEDIA_DIR=/mnt/data/moloko-media`.
Layout: `projects/<project_id>/{uploads,stock,voice,renders}/<asset_id>.<ext>`; all paths built by
`app/workspaces/paths.py`-style safe joins. Budget: a 90 s render ≈ 30 MB, a project with stock
≈ 150–400 MB → 337 GB holds ~1000 projects; a housekeeping cron deletes stock and intermediate
files of projects posted >30 days ago, keeping the final MP4 and the owner's own recordings.
Backups: final renders and owner uploads only (stock is re-downloadable) — owner decides whether
the backup service includes `media`.

**Render service (`apps/render`).** A small FastAPI service like `apps/stt`: `internal` network
only, `read_only`, `cap_drop: ALL`, no internet, no Docker socket; `cpus: ${RENDER_CPUS:-6}`,
`mem_limit: ${RENDER_MEMORY:-2g}`; image = Debian slim + distro `ffmpeg` (GPL build with libx264
and libass — run as an unmodified binary, the same position as the PyAV/FFmpeg note in
`docs/external-repositories.md`) + Noto Sans/Montserrat fonts (SIL OFL, Cyrillic). One endpoint
`POST /v1/render {edl, out_path}` → runs ffmpeg in a subprocess with a timeout, one job at a time
(semaphore), returns duration/size/ffprobe summary and the log tail. Why not the sandbox runner: it
spawns fresh untrusted-code containers and owns the Docker socket; rendering is trusted, long-lived
and needs the media volume — a sibling service is simpler and keeps the socket rule intact.

**EDL (edit decision list).** Our own small JSON, the single contract between planner and
renderer, so the renderer is a pure, unit-testable function `edl → ffmpeg argv`:

```json
{"size": [1080, 1920], "fps": 30,
 "scenes": [{"start": 0.0, "end": 3.2, "visual": {"asset": "…", "in": 1.5, "fit": "cover",
             "motion": "zoom_in"}, "overlay": {"text": "3 ошибки новичка", "pos": "top"}}],
 "voice": {"asset": "…", "gain_db": 0},
 "music": {"asset": "…", "gain_db": -20, "duck": true},
 "captions": {"style": "karaoke", "words": [{"w": "Три", "s": 0.10, "e": 0.32}]}}
```

Pipeline in ffmpeg: per scene `trim → scale (cover) → crop 1080×1920 → zoompan for stills → setpts`,
`concat`, then `ass=captions.ass` (generated from `words`: 2–3 words per line, active word in accent
colour via per-word events, outline, inside TikTok's safe zone — roughly the middle band, clear of
the bottom ~25 % and right ~12 % where the UI sits; verified with a safe-zone overlay in preview),
`loudnorm` to −14 LUFS, music `sidechaincompress` ducking under the voice, `libx264 -preset
veryfast -crf 21`, AAC 160k, `-movflags +faststart` (iOS needs it for quick playback). Poster frame
= first frame with the hook overlay (a JPEG, for the list page).

**Voice and word timing.**
- *Own voice (default):* recorded in the browser (`MediaRecorder`, iOS gives mp4/aac), uploaded as
  an asset, trimmed of silence by ffmpeg `silenceremove`.
- *TTS:* the existing `app/services/tts.py` path: Kokoro for en (and other Kokoro languages),
  the owner's OpenAI-type provider for Russian (priced, counted, respects `ALLOW_PAID_API_KEYS`).
  No local Russian voice in the base (see licences).
- *Word timestamps:* extend `apps/stt` with the OpenAI-compatible `timestamp_granularities[]=word`
  in `verbose_json` (faster-whisper's `word_timestamps=True`; ~30 lines). The script text is passed
  as `prompt` so spelling follows the script; words are then aligned back to the script text so
  captions show the author's spelling. Kokoro-FastAPI also offers `/dev/captioned_speech` with word
  timestamps ([repo](https://github.com/remsky/Kokoro-FastAPI)), but one path (Whisper) for both
  own voice and TTS is simpler.

**Job flow.** `POST /videos/projects/{id}/render` → `video_renders` row `queued` + event, ARQ job:
(1) voice ready? else TTS; (2) STT words; (3) fetch missing stock clips (worker has egress; sizes
capped, `VIDEO_STOCK_MAX_BYTES`); (4) build EDL — scene times come from the word timings of each
scene's text; (5) call render; (6) `completed` with the output asset, or `failed` with a readable
reason (never masked). Each step updates `video_renders.step` with an event, so the page shows
progress live and recovers after reload.

### Measured CPU render time

On this laptop, while the moloko stack was running: a 90 s 1080×1920 30 fps render with burned-in
ASS karaoke captions, libx264 `veryfast` CRF 21, 6 threads: **32 s wall** (34 s with a zoompan
filter). Real stock clips add decoding/scaling of several 1080p/4K inputs — estimate ×1.5–3.

| Step (60–90 s video) | Estimate |
|---|---|
| Script (LLM) | 20–60 s |
| TTS (Kokoro ~10× realtime / provider) | 10–20 s (own voice: 0) |
| Whisper word timestamps, large-v3-turbo int8, 6 threads | 30–60 s |
| Stock download (6–10 clips, SD/HD renditions) | 20–60 s |
| ffmpeg render | 45–120 s |
| **Total** | **~3–5 min** |

MoviePy renders frame by frame in Python (several times slower) and adds nothing we need;
Remotion needs headless Chromium per frame — far heavier on a CPU. ffmpeg filtergraphs directly.

### Data model (new tables, Alembic migration)

| Table | Key columns |
|---|---|
| `video_projects` | id, title, status (`idea · scripted · ready · posted · archived`), language, idea, hook, `script` (JSONB: scenes with `say`, `on_screen`, `visual_query`, `asset_id`), voice_mode (`own · tts`), planned_for (timestamptz, the calendar), notes, timestamps |
| `media_assets` | id, project_id (nullable for a shared library), kind (`voice · clip · image · music · render · poster`), source (`own · pexels · pixabay · tts · ai`), source_url, author, licence, attribution, path, sha256, bytes, duration_s, width, height |
| `video_renders` | id, project_id, status (`queued · running · completed · failed · cancelled`), step, edl (JSONB), output_asset_id, error, timings (JSONB) |
| `video_posts` | id, project_id, render_id, platform (`tiktok · youtube · instagram`), external_id, url, posted_at, method (`manual · api_inbox`), ai_label (bool) |
| `video_stats` | id, post_id, captured_at, views, likes, comments, shares, avg_watch_s, completion_rate, source (`api · screenshot · manual`) |
| `video_insights` | id, created_at, period, text (≤1 KB), evidence (JSONB) — moloko's weekly "what works" notes |

Every status change writes an event in the same transaction (invariant 4); licences and attribution
are kept per asset so a stock clip can always be traced.

### API (all under `protected`, CSRF as usual)

`/api/v1/videos/projects` (list/create), `/projects/{id}` (get/patch/delete),
`/projects/{id}/assets` (multipart upload, streamed to disk like chat files),
`/projects/{id}/render` (POST), `/renders/{id}` (get, cancel), `/media/{asset_id}` (stream with
**HTTP Range** support — Safari will not play `<video>` without it; `Content-Disposition` for
download), `/stock/search?q=&orientation=portrait` (proxy to Pexels/Pixabay, results cached 24 h as
Pixabay requires), `/projects/{id}/posts`, `/posts/{id}/stats`, `/videos/insights`.

### Agent tools (`app/tools/builtin/video.py`)

| Tool | Category | Notes |
|---|---|---|
| `video_project_save` | write | create/update a project's idea, hook, scenes, planned date |
| `stock_search` | read | Pexels/Pixabay, portrait first; returns ids, previews, licence |
| `video_render` | write | queues a render; returns the render id (async, like tasks) |
| `video_list` / `video_stats` | read | projects, posts and stats for planning and learning |
| `tiktok_upload_draft` (later) | sensitive | waits for the owner's approval; uploads to the TikTok inbox |

TTS and subtitles are pipeline steps, not tools — fewer tools, fewer ways for a model to misuse
them. A built-in agent profile **"Видеопродюсер"** gets these tools plus `web_search`/`browse` and
`knowledge_search`; no Orchestrator changes (invariant 12).

### Web (`apps/web/app/(app)/videos`, `features/videos/`)

- **`/videos`** — cards: poster, title, status, planned date; a "Неделя" toggle shows the
  calendar as a 7-day list (no calendar widget — works on a phone).
- **`/videos/[id]`** — editor-lite, three tabs on a phone (side by side on desktop):
  *Сценарий* (hook + scene cards: what to say, on-screen text, visual thumbnail with "другой" /
  "мой файл"), *Голос* (record whole or per scene, play back, or "синтез"), *Видео* (`<video
  playsinline controls poster>` at 9:16, ~60 % of the iPhone viewport height; optional safe-zone
  overlay; render progress from events; "Поделиться" via `navigator.share({files})` — iOS share
  sheet → TikTok / Save Video; "Скачать" fallback; post-link field "опубликовано: url").
- ru/en messages, every string through next-intl; E2E with the offline mock provider and a tiny
  fixture render.

### Memory and outreach

- The owner's niche, tone, words to avoid, preferred length — **profile/facts learned from the
  owner's own messages**, as today.
- Performance learnings are *not* facts about the owner (memory only learns from the owner's
  messages); they go to `video_insights` and reach the video agent's prompt through
  `app/memory/context.py`, fenced as data and size-limited.
- Outreach (`app/outreach/`) gets one new signal source: a project planned for today/tomorrow
  without a ready render, N days without a post (N from settings), new weekly insights. Weekly
  idea generation is a **scheduled task** (existing schedules) running the video agent.
- Stats screenshots of TikTok Studio sent to the chat are read by a vision model into
  `video_stats` (`source=screenshot`) after the owner confirms the numbers — the only way to get
  retention/watch time, which the public API does not expose.

### TikTok API: what a personal app can do

- **Content Posting API.** Unaudited apps: every post is private (`SELF_ONLY`), the account must
  itself be private at posting time, max 5 users per 24 h; an audit lifts this
  ([Content Sharing Guidelines](https://developers.tiktok.com/doc/content-sharing-guidelines)).
  Direct Post has strict UX rules (creator info query, manual privacy choice with no default,
  consent, no watermarks). **Upload to inbox** (`video.upload` scope) puts the video into the
  owner's TikTok inbox as a draft; the owner finishes it in the app
  ([Upload content](https://developers.tiktok.com/doc/content-posting-api-get-started-upload-content)).
  The docs do not say whether inbox upload works for an unaudited app — must be tested. Inbox
  draft is the right fit anyway: the owner adds the sound and posts in the app.
- **Display API.** `/v2/video/list/` (`video.list`) returns per-video `view_count`, `like_count`,
  `comment_count`, `share_count`, `duration`, `is_aigc`
  ([video object](https://developers.tiktok.com/doc/tiktok-api-v2-video-object));
  `user.info.stats` gives followers/likes/video count
  ([scopes](https://developers.tiktok.com/docs/en/tiktok-api-scopes)). No retention or watch time.
- **Registration** needs a TikTok developer app with Login Kit, an HTTPS redirect URI, privacy
  policy and terms URLs and an app review for the scopes (reported: days to two weeks). Whether a
  tailnet-only redirect URI is accepted is unknown. → A later PR, with the owner.
- Trends: there is no trends API for a personal app (the Research API is for academic
  researchers); the public Creative Center pages are read with the browser tool as untrusted data.

## Tools and licences

| Component | Licence | Decision |
|---|---|---|
| FFmpeg (distro build, libx264, libass) | LGPL/GPL | **USE** as an unmodified binary in our container (not linked into our code, not distributed) |
| faster-whisper | MIT | **USE** (already in `apps/stt`; add word timestamps) |
| MoviePy | MIT | not needed — slower than a direct filtergraph |
| editly | MIT (unverified) | REFERENCE (Node; ideas for EDL shape) |
| Remotion | own licence: free for individuals/≤3 people incl. commercial; companies pay ([pricing](https://www.remotion.dev/docs/license/pricing)) | not now: not OSI, needs owner approval; Chromium-heavy on CPU |
| Kokoro-82M + Kokoro-FastAPI | Apache-2.0 | **USE** (already optional) — but **no official Russian** ([deepwiki](https://deepwiki.com/hexgrad/kokoro/4-languages-and-voices)) |
| kokoro-ru (community, 3 voices sveta/masha/dima, ~10× realtime on CPU) | weights OpenRAIL, code Apache-2.0 ([HF](https://huggingface.co/zaakirio/kokoro-ru)) | candidate for local Russian; OpenRAIL is not OSI → **owner approval**; RUAccent G2P licence unchecked |
| Piper | engine now GPL-3.0 (`OHF-Voice/piper1-gpl`; old MIT repo archived 10.2025); espeak-ng GPL; per-voice licences (ru: irina, denis, dmitri, ruslan) ([HF voices](https://huggingface.co/rhasspy/piper-voices/tree/v1.0.0/ru/ru_RU)) | possible as a separate unmodified service; owner approval; each voice card must allow commercial use |
| Silero TTS | CC BY-NC 4.0 ([PyPI](https://pypi.org/project/silero)) | **AVOID** — non-commercial, the channel is commercial |
| Coqui XTTS-v2 | CPML (non-commercial) | **AVOID** |
| Supertonic 3 | OpenRAIL-M; company reportedly dissolving 2026 | AVOID |
| OpenAI TTS (owner's provider) | API terms | **USE** for Russian TTS drafts; priced in the usage ledger |
| ElevenLabs | API terms; ~$0.10–0.30 per 1k chars, sources disagree ([pricing](https://elevenlabs.io/pricing/api)) | later, optional (≈$0.13–0.40 per 90 s video; could clone the owner's voice) |
| Pexels | free, commercial use, attribution requested for the API; 200 req/h, 20k/month; no bulk copying ([help](https://help.pexels.com/hc/en-us/articles/900005852323)) | **USE**, owner's free key, optional |
| Pixabay | free commercial, no attribution; trademark caveat; API: show source, cache 24 h, no mass downloads ([licence](https://pixabay.com/service/license/), [API](https://pixabay.com/api/docs/)) | **USE**, optional; also music |
| AI video: Veo 3.1 $0.40/s (Fast $0.10, Lite $0.05), Runway Gen-4 Turbo $0.05/s, Gen-4.5 $0.12/s; Sora 2 API reportedly sunset 09.2026; Kling price not found ([invideo, 08.2026](https://invideo.io/blog/ai-video-model-pricing)) | paid APIs | later; 8 AI shots × 5 s ≈ $2–16 per video; must be labelled AI-generated; behind the budget |

New dependencies get rows in the dependency register in `docs/decisions.md`; fonts are listed with
their OFL notices.

## PR plan

**Base — buildable tonight without the owner** (on branches, not merged until the owner reviews,
because PR 1–2 add a container and a volume — AGENTS.md rule):

1. **Media storage + data model.** `media` volume with `MEDIA_DIR` bind option, settings in
   `config.py` / `.env.example` / `x-backend-env`, migration for the six tables, `videos` service
   and repositories, asset upload (streamed) and `/media/{id}` with Range, housekeeping cron. Tests.
2. **Render service.** `apps/render` (FastAPI + ffmpeg), EDL schema, `edl → argv` + ASS caption
   builder as pure functions with unit tests, an ffprobe-checked fixture render in CI (2 s clip),
   compose service with limits and no network but `internal`.
3. **Pipeline.** Word timestamps in `apps/stt` (+ tests); ARQ job with steps and events; TTS via
   the existing service; Pexels/Pixabay client (keys optional; without keys the base falls back to
   own uploads and plain colour/text cards); tools `video_project_save`, `stock_search`,
   `video_render`, `video_list`; the "Видеопродюсер" agent profile and a script-writing prompt
   (hook ≤ 8 words, 60–80 s, scenes 2–4 s of on-screen change).
4. **Web.** `/videos` list and `/videos/[id]` editor-lite with recording, preview, share/download,
   ru/en; checked on a 390×844 viewport; E2E with the mock provider.

**Later — needs the owner:**

5. **Niche and style**: niche-specific prompts, idea generation schedule, outreach signals,
   calendar nudges (after Q1, Q3).
6. **Local Russian voice** (kokoro-ru or a Piper voice) as an optional service — after licence
   approval and the owner picks a voice by ear (Q2).
7. **TikTok app**: Login Kit, `video.upload` inbox drafts (approval-gated tool), `video.list` +
   `user.info.stats` sync every 6 h into `video_stats` (Q5).
8. **Learning loop**: weekly insights from stats + screenshot import; insights into the agent's
   prompt.
9. **Paid generation**: ElevenLabs voice, AI b-roll (Veo/Runway) with automatic AI-label reminder,
   all behind `ALLOW_PAID_API_KEYS` and the monthly budget (Q6).
10. **Cross-posting**: YouTube Shorts upload via the YouTube Data API (Q4); Instagram later.
11. *Niche-specific generators* — e.g. if the niche is chess, board animations from PGN or the
    chess feature's analyses (note: python-chess and chessground are GPL — would need a
    non-GPL path or the owner's decision).


## Decisions taken while building (2026-12-03, owner asleep)

See the sprint section in `docs/decisions.md` — that is the single record; this file is the design
as it was before coding.
