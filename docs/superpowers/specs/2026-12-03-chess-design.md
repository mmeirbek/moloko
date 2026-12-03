# Шахматы в moloko — дизайн (PR 1: база)

Статус: дизайн 2026-12-03 (исследование ночью без владельца), урезан до того, что относится к первому
PR (#66). Части 2–5 (тренировка FSRS, задачи Lichess, память и «пишет первым», дебюты и игра против
движка) здесь только перечислены; их дизайн — в истории этого файла и в issue, когда до них дойдёт.

Главный принцип: **ходы и оценки — только от движка, объяснения — от модели, и только по линиям
движка.** Языковые модели в шахматах выдумывают ходы; здесь им не дают это делать.

## Что сделано в PR 1 иначе, чем в исходном дизайне

- **Правила шахмат и движок — только в сервисе `chess`;** бэкенд хранит PGN/FEN строками. Но
  классификация ошибок (Win%, пороги, точность, фаза, теги) — в бэкенде на Python, а не в сервисе:
  сервис отвечает «оценка позиции» и «разбор PGN с фактами», а решения и их тесты живут в одном месте.
- **Анализ — одна cron-задача воркера раз в минуту** (`chess_tick`), а не отдельная ARQ-функция с
  `max_jobs 1`: у ARQ нет лимита на одну функцию. Задача берёт блокировку в Valkey, импортирует
  то, что пора, и разбирает одну партию за тик. Партия, застрявшая в `running` после перезапуска
  воркера, возвращается в очередь.
- **Ночной бэкфилл:** при первом импорте берутся до `CHESS_BACKFILL_GAMES` последних партий с
  низким приоритетом; их разбирают только в `CHESS_NIGHT_HOURS` (по часовому поясу владельца из
  «Расходов»). Новые партии и «Разобрать заново» — сразу.
- **Ники — на странице «Шахматы»** (карточка «Аккаунты»), а не в новом разделе настроек.
- **Инструменты агентов и доска в чате** перенесены из PR 4 в PR 1 (просьба владельца на эту ночь).
  Блок `<chess>` в промпте чата и «пишет первым» остаются в PR 4.

## Данные и лицензии

| Источник | Что берём | Токен | Ограничения |
|---|---|---|---|
| Lichess `GET /api/games/user/{user}` | партии (NDJSON, `since`, `evals`, `clocks`, `accuracy`, `opening`, `pgnInJson`) | не нужен; с токеном быстрее | 20 партий/с анонимно, 30 с OAuth, 60 — свои с токеном; **один запрос за раз**, на 429 ждать минуту ([спецификация](https://raw.githubusercontent.com/lichess-org/api/master/doc/specs/tags/games/api-games-user-username.yaml), [API](https://lichess.org/api)) |
| Lichess `/api/cloud-eval` | готовая оценка популярных позиций | нет | тот же «по одному» |
| Lichess Opening Explorer (`explorer.lichess.org`) | статистика дебютов, личный эксплорер | **теперь нужен аккаунт/токен** ([блог Thibault](https://lichess.org/@/thibault/blog/the-opening-explorer-now-requires-authentication/FSWh9Zg3)); в 2026 были сбои с 429 ([lila#19610](https://github.com/lichess-org/lila/issues/19610)) | только в поздней части |
| Lichess puzzle DB `lichess_db_puzzle.csv.zst` | 6,2 млн задач: FEN, Moves, Rating, Themes, OpeningTags | нет | **CC0** ([database.lichess.org](https://database.lichess.org/)) — можно хранить у себя |
| Chess.com PubAPI `/pub/player/{u}/games/archives`, `/games/{YYYY}/{MM}`, `/…/pgn` | партии по месяцам (JSON с PGN) | нет, только публичные данные | последовательные запросы без лимита, параллельные → 429; `ETag`/`If-Modified-Since`; обновление раз в 12–24 ч; просят понятный User-Agent ([PubAPI](https://www.chess.com/news/view/published-data-api), [support](https://support.chess.com/en/articles/9650547-published-data-api)) |

User-Agent: `moloko-chess/1 (self-hosted)` — без имени и почты владельца (правило приватности);
если chess.com начнёт блокировать, добавим контакт с разрешения владельца.

### Движок и библиотеки (проверено через GitHub API 2026-12-03)

| Проект | Лицензия | Активность | Решение |
|---|---|---|---|
| Stockfish (`official-stockfish/Stockfish`) | GPL-3.0 | релиз `sf_19` 2026-09-05, коммиты 2026-11-30 | **USE как отдельную программу** в своём контейнере: официальный `stockfish-linux-x86-64-universal.tar.gz`, SHA-256 закреплён в Dockerfile (как `codex`). Говорим с ним по UCI через stdin/stdout. Код Stockfish не копируем и не линкуем — это «aggregate», как git/make в sandbox и FFmpeg в PyAV (уже в `docs/decisions.md`). Образ собирается на машине владельца и не распространяется. |
| python-chess | **GPL-3.0** | активен | **AVOID.** Импорт в бэкенд под Apache-2.0 = линковка GPL-библиотеки в наш код; политика репо этого не допускает. Пермиссивной Python-альтернативы с полной легальностью/PGN не нашлось. |
| chess.js (`jhlywa/chess.js`) | BSD-2-Clause | v1.4.0, коммиты 2026-08 | **USE** — и в веб-клиенте, и в шахматном сервисе: PGN, FEN, SAN, легальность. Одна библиотека = одинаковая нотация на обеих сторонах. |
| react-chessboard (`Clariity/react-chessboard`) | MIT | v5.12.4, 2026-11-22 | **USE** — доска в вебе (React, drag и click-to-move, работает на тач-экране). |
| chessground (lichess) | GPL-3.0 | активен | AVOID (лучшая доска, но GPL в нашем фронтенде). Только идеи. |
| chessops (lichess) | GPL-3.0 | активен | AVOID. |
| chessboard.js | MIT | последний push 2024-04, jQuery | не берём: заброшен и не React. |
| stockfish.js (WASM) | GPL-3.0 | активен | не берём: GPL-код в нашем бандле; движок и так на сервере. |
| py-fsrs | MIT | 2026-11-29 | **USE** снова (уже был в реестре до выноса обучения в moloko learn) — расписание карточек. |

Итог: **в нашем коде нет ни строчки GPL.** Python-бэкенд вообще не знает правил шахмат — он хранит
PGN/FEN как строки и зовёт шахматный сервис по HTTP. Все правила — chess.js (BSD), доска —
react-chessboard (MIT), сила — Stockfish как отдельный процесс.

### LLM: где можно и где нельзя

- Модели плохо держат правила: в ChessArena у сильных моделей нелегальных ходов от ~1,6 % до
  десятков процентов у других, и чем сложнее позиция, тем хуже
  ([ChessArena](https://arxiv.org/pdf/2509.24239), [SPIN-Bench](https://arxiv.org/pdf/2503.12349),
  [LLM Chess](https://arxiv.org/pdf/2512.01992)).
- Работающий подход — **давать модели факты эксперта-движка и просить объяснить**: CCC
  (NAACL 2025) подаёт в LLM приоритетные концепты от шахматной модели и перечисляет реальные атаки,
  чтобы модель не упоминала несуществующие фигуры и ходы
  ([Kim et al.](https://aclanthology.org/2025.naacl-long.481)).
- Правила у нас:
  1. Модель **никогда** не выбирает ход и не оценивает позицию. Оценка, лучший ход, линии — от
     Stockfish.
  2. В промпт идут (как fenced DATA): FEN, сыгранный ход, лучший ход и 2–3 линии в SAN, оценки
     в «шансах на победу», материал, чьи фигуры висят, фаза, время на часах.
  3. После ответа — **проверка**: каждый SAN-токен в тексте должен быть в переданных линиях; иначе
     ход вырезается и разбор помечается. Невалидный разбор не выдаётся за валидный (инвариант 10).
  4. Разбор пишет дешёвая модель (`CHESS_REVIEW_MODEL`), один вызов на партию, в учёте расходов;
     если платные ключи выключены — бесплатная модель или разбор только из шаблона.

## Architecture

```mermaid
flowchart LR
    worker["worker<br/>chess_sync cron · chess_analyse job"] -- "HTTPS, one request at a time" --> ext["lichess.org · api.chess.com"]
    worker -- "HTTP + CHESS_SERVICE_TOKEN" --> chess["chess service<br/>Node 22 · chess.js · stockfish"]
    backend["backend<br/>/api/v1/chess/*"] -- "eval / play / validate" --> chess
    worker & backend --> pg[("postgres")]
    worker -. "1 LLM call / game" .-> gw["ModelGateway"]
    web["web /chess · board in chat"] --> backend
```

### 1. `chess` service (new compose service)

- `apps/chess/` — ~400 lines of TypeScript on `node:http` (no framework), chess.js pinned; image
  `infrastructure/docker/chess.Dockerfile`: `node:22.23.4-trixie-slim` (same base as sandbox/codex)
  + the official Stockfish release binary, SHA-256 pinned. Runs as non-root, `read_only`,
  `cap_drop: [ALL]`, the shared `*hardening`, **network `internal` only** (no internet, no Docker
  socket, no volumes). Token like `CODEX_SERVICE_TOKEN`.
- Engine pool: `CHESS_ENGINE_PROCESSES` (default 1) long-lived `stockfish` processes, each with
  `Threads=CHESS_ENGINE_THREADS` (default 3), `Hash=CHESS_ENGINE_HASH_MB` (256). A request waits for
  a free process; `ucinewgame` between games.
- Limits on this laptop (12 threads, 15 GB, of which only ~2–3 GB free with the stack running; stt
  already takes `cpus: 6`): `cpus: ${CHESS_CPUS:-3}`, `mem_limit: ${CHESS_MEMORY:-768m}`. The
  container is idle (0 % CPU) between jobs.
- Budgets (all settings): **nodes, not time**, so results are reproducible and do not depend on load:
  per ply `CHESS_NODES_PER_PLY=1_000_000` (~0.4–0.8 s on 3 threads), at each candidate mistake a
  second pass `MultiPV=3` with `CHESS_NODES_DEEP=4_000_000`. A 40-move game ≈ 1–2 min. Interactive
  `eval` for the board: `movetime` ≤ 1500 ms, `MultiPV` ≤ 3. Hard cap per request
  `CHESS_REQUEST_TIMEOUT_SECONDS=300`.
- Endpoints:
  - `POST /v1/pgn/parse {pgn}` → headers + plies `{san, uci, fen_before, clock?}`; rejects illegal PGN.
  - `POST /v1/analyse {pgn, nodes, deep_nodes, known_evals?}` → per ply `{cp|mate, best_uci,
    best_san, pv_san[]}`, then for candidate mistakes MultiPV lines + simple facts: material
    balance, pieces left en prise after the move, mate threats. Uses Lichess server evals when the
    game already has them (`known_evals`) and re-runs only the candidate mistakes.
  - `POST /v1/eval {fen, movetime_ms, multipv}`; `POST /v1/move {fen, elo}` (play;
    `UCI_LimitStrength`, `UCI_Elo`); `POST /v1/check {fen, uci, accepted_uci[]}` (training answer);
    `GET /health`.

Mistake classification follows Lichess: Win% = 50 + 50·(2/(1+e^(−0.00368208·cp)) − 1); a drop of
≥30 points = blunder, ≥20 mistake, ≥10 inaccuracy; accuracy per game is Lichess-style
([Lichess accuracy](https://lichess.org/page/accuracy),
[forum on thresholds](https://lichess.org/forum/general-chess-discussion/what-constitutes-an-inaccuracy)).
Positions where the side is already lost/won (|Win%| > 90 both before and after) are not counted.

### 2. Tables (one migration)

| Table | Key columns |
|---|---|
| `chess_accounts` | `user_id`, `site` (`lichess`/`chesscom`), `username`, `enabled`, `synced_until`, `etag`, `last_error` |
| `chess_games` | `site`, `site_game_id` (unique per user), `played_at`, `my_color`, players + ratings, `result`, `speed`, `time_control`, `eco`, `opening`, `pgn`, `analysis_status` (`queued/running/done/failed/skipped`), `evals` JSONB (per ply), `accuracy`, `blunders`, `mistakes`, `inaccuracies`, `review` (text), `review_model`, `analysed_at` |
| `chess_mistakes` | `game_id`, `ply`, `fen`, `played_san`, `best_san`, `lines` JSONB, `win_drop`, `severity`, `phase`, `tags` text[] (`hung_piece`, `missed_mate`, `missed_win_material`, `allowed_tactic`, `time_trouble`, `opening_deviation`), `note` |
| `chess_cards` | `kind` (`own`/`puzzle`), `fen`, `accepted_uci` text[], `solution_san`, `mistake_id`/`puzzle_id`, `tags`, `fsrs` JSONB, `due` (indexed), `suspended` |
| `chess_card_reviews` | `card_id`, `rating`, `answer_uci`, `ms`, `at` |
| `chess_puzzles` (part 3) | subset of the CC0 DB: `id`, `fen`, `moves`, `rating`, `themes[]`, `opening_tags[]` |

Status changes of a game write an event in the same transaction (`chess.game.updated`), so the web
list updates live (invariant 4). A training answer is accepted if it is in `accepted_uci`
(MultiPV moves within 5 Win% of the best), so there is no engine call during training.

### 3. Worker

- `chess_sync` cron, every `CHESS_SYNC_MINUTES` (15): for each enabled account, Lichess
  `since=synced_until` (NDJSON, `evals,clocks,accuracy,opening`), chess.com the current and previous
  month with `If-None-Match`. Strictly one external request at a time; 429 → stop this account
  until next run. New games → `chess_games` (`queued`) + enqueue `chess_analyse`.
- Backfill: at most `CHESS_BACKFILL_GAMES` (200) newest games, analysed only in
  `CHESS_NIGHT_HOURS` (01–07 owner's time) so the laptop is not loud in the day.
- `chess_analyse(game_id)` with (see «иначе» above: one cron tick): engine → mistakes → cards for
  blunders/mistakes of the owner (not inaccuracies) → one LLM review → `done`. Bullet games
  (`speed=bullet`) are imported but skipped by default.
- `chess_weekly` (inside existing housekeeping cron): recompute the weakness summary (below).

### 4. API (`/api/v1/chess`, in `protected`)

`GET/PUT /accounts`, `POST /sync`, `GET /games?speed&result`, `GET /games/{id}` (PGN + evals +
mistakes + review), `POST /games/{id}/reanalyse`, `POST /eval`, `POST /move`, `GET /training/today`,
`POST /cards/{id}/answer`, `GET /stats?weeks=12`, `GET /openings`. Typed in `openapi.json` →
`shared-types`. Rate-limit `/eval` and `/move` per session.

### 5. Agent tools (group `chess`, `app/tools/builtin/chess.py`)

| Tool | Category | What |
|---|---|---|
| `chess_games` | read | list/filter recent games with stats |
| `chess_game_review` | read | one game: mistakes, lines, review |
| `chess_analyse` | read | a FEN or PGN → engine evals and lines (never the model's own) |
| `chess_weaknesses` | read | the current weakness summary |
| `chess_import_games` | write | sync now (calls external sites, writes rows) |

The chat itself has no tools (see `docs/internals/memory.md`: tools break streaming), so the chat
gets chess knowledge as data (next section), and agents/tasks get the tools — e.g. "подготовь меня к
турниру: разбери мои партии чёрными против e4".

### 6. Memory and "moloko writes first"

- Facts are only learned from the owner's own words (consent rule) — **chess stats are not written
  into facts or the profile.** Instead `memory/context.py` gets one more fenced, size-limited block
  `<chess>` (≤ 800 chars): rating trend, accuracy, top 3 weakness tags, due cards, last game summary.
  It is added to chat prompts only when chess is enabled; the owner can still tell moloko things
  ("хочу к весне 1800"), which become ordinary facts.
- `outreach/engine.gather` gets the same `<chess>` block, so the heartbeat can decide to suggest a
  session ("12 карточек ждут", "вчера 3 зевка"); silence stays the default, quiet hours and the daily
  limit apply. The digest gets one line: "Шахматы: N карточек, последняя партия …".

### 7. Web

- `/chess` — overview: rating/accuracy/blunders-per-game sparklines, "Тренировка (N)" button, recent
  games with a coloured result and accuracy.
- `/chess/games/[id]` — review: board, eval graph (thin bar under the board), move list, the 2–3 key
  moments as cards with "Подумать самому → Показать ответ", the text review.
- `/chess/train` — one card at a time: board, "Ход белых/чёрных", answer by moving a piece, then
  the explanation and FSRS buttons (Снова / Трудно / Хорошо / Легко).
- `/chess/board` — free analysis and play vs Stockfish (Elo slider).
- **Board in chat:** in `features/chat/markdown.tsx`, a fenced code block with language `fen` or
  `pgn` renders `<ChessBoardBlock>` instead of code. It is not HTML, so react-markdown's escaping
  still holds; the component validates with chess.js and falls back to the code text if invalid.
  The `<chess>` prompt block tells the model it may show a position this way.
- Phone: board width `min(100vw − 32px, 480px)` (358 px on iPhone 14), move list and buttons below,
  bottom tab bar untouched, tap-to-move as well as drag. Russian and English messages (identical keys).
- Telegram: a review link + text only; the macOS island: nothing. The MCP/IDE bridge: nothing in v1.

## PRs

**PR 1 — base, can be built tonight without the owner (no username needed: tests use fixture PGNs).**
- `chess` service + Dockerfile + compose entry (behind `COMPOSE_PROFILES=chess` so the live install
  does not change until the owner turns it on) + settings in `config.py`, `.env.example`,
  `x-backend-env`.
- Migration: `chess_accounts`, `chess_games`, `chess_mistakes`.
- Lichess + chess.com importers (tested against recorded responses, not the real sites).
- `chess_analyse` job (engine, classification, mistakes; the LLM review behind a setting, mock
  provider in tests) and `chess_sync` cron (no-op while there are no accounts).
- API: accounts, games, game detail, reanalyse. Web: `/chess` list + `/chess/games/[id]` review
  with react-chessboard, phone layout. Dependency register rows (chess.js, react-chessboard,
  Stockfish binary), `docs/external-repositories.md` section, `features.md` section.
- Owner's step after merge: enter usernames in Settings → Шахматы and set `COMPOSE_PROFILES`.

**PR 2 — training.** `chess_cards`, `chess_card_reviews`, py-fsrs, `/chess/train`, `/check`.

**PR 3 — puzzles of weak motifs.** Download the CC0 puzzle DB once (separate one-shot service with
internet, like `stt-models`), keep ~200k puzzles in the owner's rating band ±400, map mistake tags
to Lichess themes (`fork`, `hangingPiece`, `mateIn2`, `endgame`…).

**PR 4 — memory and outreach.** `<chess>` block in chat prompts and outreach, digest line, agent
tools (`chess_*`), board in chat.

**PR 5 — openings and play.** Opening report (needs a Lichess token for the explorer), `/chess/board`
with play vs engine, progress charts.

## Вопросы владельцу (максимум 5, у каждого — решение по умолчанию)

1. **Ники на lichess и chess.com?** *По умолчанию:* PR 1 работает без них; ты вводишь их в
   Настройки → Шахматы, импорт начинается сам.
2. **Какие партии разбирать?** *По умолчанию:* рапид, классика и блиц; пуля импортируется, но не
   разбирается. Последние 200 партий — ночью, новые — сразу.
3. **Сколько тренироваться в день и когда напоминать?** *По умолчанию:* 15 минут (≈10 своих
   позиций + 5 задач), moloko предлагает сессию не чаще раза в день, в обычные часы «пишет первым».
4. **Дать токен lichess?** Нужен для эксплорера дебютов и ускоряет импорт. *По умолчанию:* без
   токена; отчёт по дебютам строится только из твоих партий, эксплорер — когда дашь токен (хранится
   зашифрованным, как ключи провайдеров).
5. **Разбор моделью стоит денег.** *По умолчанию:* одна дешёвая модель на партию (или бесплатная,
   если платные ключи выключены), бюджет общий месячный; без модели — короткий разбор по шаблону
   («23. Кd5? — потеря 3,1 пешки; лучше 23. h3»).

