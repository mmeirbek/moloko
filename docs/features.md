# Features

A tour of what moloko can do, where to find each thing and what to know about it.
New here? Install first: [getting-started.md](getting-started.md).

| | |
|---|---|
| **Talk** | [Chat](#-chat) · [Roles](#-roles) · [Voice](#-voice) |
| **Know you** | [Memory](#-memory) · [Profile](#-profile) · [How to help me](#-how-to-help-me) |
| **Look after you** | [moloko writes first](#-moloko-writes-first) · [Telegram](#-telegram) · [Chess](#-chess) |
| **Work** | [Agents and tasks](#-agents-and-tasks) · [Coding tasks: spec first](#-coding-tasks-spec-first) · [Skills](#-skills) · [Schedules](#-schedules) · [Artifacts](#-artifacts) · [Pixel office](#-pixel-office) · [Videos](#-videos-tiktok--youtube-shorts) |
| **Connect** | [Desktop window](#-desktop-window) · [Phone app](#-phone-app) · [Your IDE](#-your-ide) · [Tools and integrations](#-tools-and-integrations) |
| **Stay in control** | [Costs](#-costs) · [Safety and approvals](#-safety-and-approvals) |

---

## 💬 Chat

**Where:** the sidebar → *New*, or any chat in the list.

The sidebar, top to bottom: *New*, *Search*, *Projects*, the sections (Офис агентов, Schedule,
Chess, Videos), then your chats and tasks in one list (below). At the bottom, one line: a dot
for the live connection and your name, then a gear (Settings — the only way in on a computer),
the theme switch and sign-out. The interface speaks to you as «вы».
The language is chosen in Settings → Appearance.

- The input field says *Спросить moloko*; hover it for the tip on «@Кодер …» (a task for one agent).
- Pick the model next to the input field: any model you connected (Anthropic, OpenAI, free platforms
  such as Gemini, Groq or OpenRouter, Codex with your ChatGPT sign-in, Claude Code with your
  Claude subscription).
- Attach files and pictures (drop them on the chat), or hold the microphone to speak. Every model
  that can see pictures sees them — the Anthropic and OpenAI APIs, and also **Claude Code and
  Codex on your subscriptions**: the photo goes to the model itself, you never have to put it in a
  folder. Follow-up questions still see the chat's last few pictures (`CHAT_CONTEXT_IMAGES`, 4).
  iPhone photos (HEIC) work too: they get a JPEG copy, at most 1568 px on the long side, which the
  model and the page see; the HEIC itself is kept (the content link with `?original=true`).
- **GitHub from the chat.** With GitHub connected, ask «посмотри мои репозитории», «какие PR
  открыты в moloko», «что в README sanlaq», «CI зелёный у PR #12?» — moloko reads it right in
  the chat (repositories, folders, files, issues, pull requests with their CI checks, commits),
  only in the repositories you allowed. Changing anything — «создай issue», «поправь README в
  sanlaq и сделай PR», «создай репозиторий» — goes to the agents as a task by itself, and publishing asks you first
  as usual. Not connected or the sign-in expired? The chat says so and where to fix it
  (Настройки → Интеграции → GitHub → «Войти через GitHub»). Voice mode answers at once without
  tools: it offers to look in the chat or hand the job to the agents.
- Long chats never "forget": older messages are folded into a summary, and moloko recalls relevant
  bits of your other chats, tasks and memory.
- **«Что я использовал»** under each answer: tap the line ("3 факта · профиль · 1 событие") to
  see the facts, profile, events, help rules and past chats the answer relied on. Numbers like
  [1] in the text lead to the source. Fix memory right there: *Неверно* (then type what is right),
  *Не упоминать* (moloko still knows it but does not bring it up by itself; turn it back on in
  Settings → Память и профиль), close an event, switch off a rule, or *Отменить всё* that the answer
  changed in memory.
- When a request is real work, moloko hands it to its agents by itself (`CHAT_AUTO_HANDOFF`) and
  says so under your message: «Передаю агентам: <task>» — tap it to open the task, or *Отменить*
  to stop it right there (agents' work costs money). Their work shows under the line on the same
  timeline as in a task, and their answer comes into the chat. To give work to one particular
  agent, start the message with «@Кодер …»: it works right in this chat too («Кодер работает:
  <task>»), like Claude Code — a short note before each step, every command as a small
  terminal (tap to see all its output), file edits as a red/green diff, then its answer. A long,
  multi-step message that the chat answered itself gets a *Передать агентам* button.
- **Answers like ChatGPT:** headings, lists, tables (a wide one scrolls sideways on the phone),
  code with its language and a *Копировать* button, and **charts**: when numbers help, the model
  draws a bar, line or pie chart right in the answer (hover or tap for values, *Таблица* for the
  numbers). Charts are drawn only in the web chat; Telegram and voice get plain text.
- **The panel on the right**, *Подробности* in a chat and in a task alike (the button at the right
  of the chat's header; a sheet on the phone, closed with its ✕):
  who answers in this chat (role, model), whether it teaches moloko's memory and what the latest
  answer used from it, how many messages and what they cost — and the task you handed to the
  agents from this chat (its state, approvals, changes).
- **Voice mode from a new chat:** the round sound-wave button opens voice mode right away, like
  ChatGPT; the conversation is saved as a new chat.
- **Keyboard on a computer:** ⌘K / Ctrl+K opens search, ⌘⇧O / Ctrl+Shift+O starts a new chat.
- **On the phone** (add moloko to the home screen): the tab bar steps aside while you type, the
  message box with its send button stays above the keyboard, fields never zoom the page, and
  dialogs open as sheets from the bottom.
- **The list on a computer**, like ChatGPT's: under the places, **one scrollable list** of your chats
  and tasks: what waits for you (badge *ждёт вас* / *сломалось*) and what runs (*в работе*) stay
  on top, then **Избранное** (starred), then the rest by date (*Сегодня / Вчера / 7 дней /
  30 дней / Раньше*); more loads as you scroll. A row's **⋯** menu: star, move to a project,
  delete.
- **«Работа» on the phone** (the left button of the bottom bar) is the same in a sheet: *New* and
  *Search* in its header, the places as five tiles (*Офис*, Schedule, Chess, Videos, Settings),
  *Projects*, then the same list.
- **Projects**: moloko gathers your chats into projects by itself — a chat about a project it
  already knows goes into it; when two or more chats are about the same new thing, it makes a new
  project. Open *Projects* to see them (*собрал moloko* marks its own), rename, merge, delete
  (the chats stay) or make one yourself; move a chat from its ⋯ menu or from the folder button at
  the top of the chat, next to its star. A project's name is the same as in memory.

- **On the phone** (add moloko to the home screen): the message box is one line at the bottom, like
  ChatGPT — **+** (attach files, then labelled rows: *Роль* and *Модель* with
  the full model name, and *Узнавать обо мне: вкл/выкл* in an open chat), the text, the microphone for dictation and a round sound-wave button that opens voice
  mode; once you type, that button becomes *send*. A new chat keeps the greeting in the middle; the *С чего начать* checklist shows only until your
  first chat or task (or until you close it on that device).
  The tab bar steps aside while you type and the chat shrinks to the space above the keyboard,
  fields never zoom the page, and dialogs open as sheets from the bottom.

- **No model to answer?** If a provider with models is switched off (say, Claude Code after you
  turned it off), the new chat says *Провайдер Claude Code выключен* with a button that turns it
  back on; sending a message says the same. moloko never turns a provider on by itself.

## 🎭 Roles

**Where:** the role picker next to the model picker · Settings → Agents → *Roles*.

| Role | Good for |
|---|---|
| 🐄 Friend (default) | Talking things through, honest and warm |
| 🧭 Mentor | Decisions, trade-offs, career, what to learn next |
| 🔍 Code reviewer | Direct reviews: bugs first, then design |

Write your own role in Settings (tone, values, what it never does, an example reply). New chats
start with the default role; each role has its own voice for reading aloud. moloko may suggest a
better-fitting role in one short line.

## 🔊 Voice

- **Speak:** hold the microphone in the chat. Recognition runs on your server: GigaAM v4 for
  Russian and English (a short phrase in ~0.15 s, with punctuation; common dev terms such as
  "pull request" or "Claude Code" come out in Latin), Whisper for other languages and caption
  timings. Nothing is sent anywhere unless the local model is off and you use your OpenAI
  provider instead.
- **Listen:** the 🔊 button under any answer. An answer to a spoken question is read aloud
  automatically (switch: Settings → AI, per device).
- **Voice mode (talk hands-free):** the sound-wave button next to the microphone in an open chat. Just
  talk; moloko answers aloud as soon as you finish: a phrase that sounds finished is answered
  after a short pause, an unfinished one after the pause you set. The answer starts with a short
  first sentence and its voice starts on the first words while the rest is still being written
  (about 1–1.5 s from the end of your phrase to moloko's voice with Claude Code). Speak over it to
  interrupt: it stops and listens. The screen is the orb
  on black (white in the light theme) with one row at the bottom: **+ Спросить…** to type a
  question instead (answered aloud in the same chat), the mute button for your microphone and ✕
  to end. The settings button at the top changes this device's voice mode settings on the spot. The screen stays on; a call or a locked screen pauses it (tap «Продолжить»).
  Settings → AI (this device): the button, how long a pause always ends your turn, «Отвечать
  сразу, если фраза звучит законченной», «Модель для голоса» («Самая быстрая» = Claude Code
  sonnet when you have it; your chat keeps its own model), «Говорить «Сейчас…», если ответ
  задерживается» (off), which voice, and the delay readout (end of phrase · speech · model ·
  phrase · voice). With the screen locked it does not listen, in the browser or in the mobile
  app (the app holds the microphone only while it is on screen).
- **moloko speaks first:** when voice mode opens moloko greets you with a short line — the time of
  day, what is next in today's plan or what is waiting for you («moloko начинает разговор», on).
  When moloko has finished speaking and you stay silent, it gently goes on once after 8 s — a
  question about what you discussed, a suggestion or «Что-то ещё?» («Продолжать, если я молчу»,
  seconds, «Макс. подряд» 1–2); then it waits quietly until you speak. Never while you talk or
  type, with the microphone muted, during a call or with the tab hidden. These lines are saved in
  the chat like any answer, marked «moloko начал сам».
- **The voice orb:** in voice mode a soft living ball, no face — it breathes when idle, swells
  with your voice while listening and with moloko's while it speaks, swirls while thinking. It
  shows the feeling of what moloko says as a colour: grey by default (calm), yellow joy, light blue
  fear or worry, red anger, violet sadness, orange surprise, green care; colours flow into each
  other. Settings → AI (this device): the orb on/off (off: the simple circle) and the colours on/off.
- **Which voice:** the local speech service if installed, otherwise your OpenAI provider in the
  role's voice, otherwise your device's own voice. Local service, one of: **Piper with Russian**
  (`install.sh --tts-ru`, docs/deployment.md §8g) — Russian sentences in a Russian voice,
  Latin-only sentences in an English one, a female or male voice after the role's voice (coral,
  nova… / onyx, echo…), a 1–2 sentence reply ready in about half a second on the server's CPU; or
  **Kokoro** (`install.sh --tts`; English and several other languages, no Russian).
- **Search by meaning** (the search page, moloko's memory search, agents' `knowledge_search`):
  the local embedding model **bge-m3** on the server if installed (optional service `embed`,
  docs/deployment.md §8h; free, texts never leave the server, good Russian), otherwise your
  OpenAI provider, otherwise search by words only. Settings → Голос и поиск says which one
  works: «Локальная модель (bge-m3) — бесплатно, на сервере».

## 🧠 Memory

**Where:** Settings → Память и профиль → *Memory*.

moloko learns facts about you from **your own messages** — never from web pages, files or agents'
text, so nothing can plant a "fact" about you.

```mermaid
flowchart LR
    msg["Your last few messages"] --> learn{"moloko reads them<br/>in the background"}
    learn -- "new" --> add["➕ add a fact"]
    learn -- "changed" --> upd["✏️ close the old fact,<br/>start a new one"]
    learn -- "no longer true" --> close["🗄️ close the fact"]
    learn -- "nothing lasting" --> skip["— nothing"]
```

- ✨ marks what moloko learned; *Undo* brings back what it replaced. «Из IDE» marks what your
  coding agent saved ([Your IDE](#-your-ide)); *Undo* removes it.
- 👁 *Не упоминать* keeps a fact known (moloko finds it when it searches its memory) but out of
  what it brings up by itself; the crossed eye marks such facts, and the same button turns it
  back on.
- Facts keep their dates: "Show facts that are no longer true" shows the history.
- It reads a chat every few of your messages (`MEMORY_REFLECT_EVERY_MESSAGES`), and always
  before old messages are folded into the chat's summary. If you correct it ("I already told
  you…"), it fixes the fact.
- Switch it off for everything (Settings) or for one chat (the ✨ button next to the model picker).
  What you write while it is off is never read later.
- **Events.** Besides facts, moloko notes what happens in your life: an interview on Saturday,
  a trip, a lost game — when it was, what you felt (only if you said it yourself; it never
  guesses) and how it ended. It keeps open and recent events in mind and asks how things went.
  See, edit, close or forget them under *Events* next to Memory. `MEMORY_EPISODES=false` turns
  them off.
- In the answer itself, the chat can look things up in memory and — when you state or correct
  something about yourself — remember, correct or forget a fact right away. A small note in the
  answer says what it did («Запомнил: … · Отменить»); *Undo* there reverts it. It only ever
  saves your own words from that chat, and only while learning is on (`CHAT_MEMORY_TOOLS`).

### 🌙 Memory tidy-up

**Where:** Settings → Память и профиль → *Уборка памяти*.

Once a day, when you have been quiet for a couple of hours, moloko tidies its memory with a
cheap model: it merges facts that say the same thing, closes facts whose date has passed (or
turns them into an event, so it can ask how it went), keeps the profile short, and looks for
patterns in your recent events ("плохо спит перед дедлайнами"). The journal says what it did —
«Пока вы молчали, я: объединил 3 факта, закрыл 2, предлагаю 1 вывод» — and every item has *Undo*.

- Patterns are only **proposed**: moloko's guesses never become facts, and none reaches a chat
  until you accept it. Mood and health guesses too.
- Pinned facts and locked profile blocks are never changed; merging pinned facts is only
  suggested. Nothing is deleted.
- It also suggests help rules: from 👎 reasons that repeat, and from its own first messages you
  left without an answer three times ("write first less often").
- Money: at most `MEMORY_SLEEP_MAX_CALLS` calls and `MEMORY_SLEEP_MAX_USD` dollars a run,
  within your monthly limit; a model with no known price is not used (give it a price, or set a
  priced one as `MEMORY_SLEEP_MODEL`). Off while learning is off; `MEMORY_SLEEP_ENABLED=false`
  turns it off for the server.

## 🪪 Profile

**Where:** Settings → Память и профиль → *Your profile*.

Five short notes that every chat and agent always sees: **Who I am**, **Goals**, **Current
projects**, **Skills and gaps**, **How I like to be helped**. moloko rewrites them from your facts
within an hour of a change; agents can update them too. Edit any part, **lock** what must not change, and bring
back any older version. *How I like to be helped* is made from your rules (below) unless you
write or lock it yourself.

## 👍 How to help me

**Where:** under every answer, and Settings → Память и профиль → *How to help me*.

- Tap 👍 or 👎 under an answer; a small row of reasons opens (*Too long*, *Tone*, *Pushy*…) with
  an optional "how should I answer next time?". A note like "пиши короче" becomes a rule at once.
- Say it in chat ("короче", "не дави на меня") and moloko keeps it as a rule.
- The same reason again and again (say, three 👎 *Too long* in code) → moloko **suggests** a rule
  and waits for your yes or no.
- Rules are only about form: length, format, tone, language, how pushy. No rule can make moloko
  agree with you or stay quiet about a mistake or a risk.
- Edit, switch off or delete any rule; each one shows where it came from. Once a week the
  morning digest says what moloko understood ("За неделю я понял: …").

## 📨 moloko writes first

**Where:** Settings → Notifications → *moloko writes first* (on from the start; turn it off there).

Every so often moloko looks at your profile, dated plans, finished work and what it said recently,
and decides whether a message is worth it — silence is the default. Examples: "How did the interview
go?", "The report you asked for is ready".

- **Quiet hours**, **at most N messages a day**, **don't write today**, your **time zone** (taken
  from your device until you set one).
- **Morning digest** at a time you choose: what finished, what waits for you, today's plans. It
  keeps quiet hours and "don't write today" too.
- Messages arrive in the **moloko** chat, as a notification, and in Telegram once you link it
  (switch that off with *Also send to Telegram*).

## ✈️ Telegram

**Where:** Settings → Notifications → *moloko writes first* → Telegram.

1. In Telegram, create a bot with **@BotFather** (`/newbot`) and copy its token.
2. Paste the token in moloko and press *Connect*.
3. Send the bot the `/start <code>` moloko shows you. Only that chat is served.

Write to the bot like to moloko itself — answers come back in Telegram and appear in the moloko chat.
Voice messages are understood; photos are not yet (send those in the web chat). If an answer
fails, the bot says so and your message stays in the chat. While moloko is answering in the web
chat, a Telegram message waits a few seconds for its turn.

If Settings says **another program is reading this bot**, something else (an old script, another
server) uses the same token and some of your messages go there. Stop it, or press */revoke* in
@BotFather for a new token and paste it in Settings — the chat stays linked.

## 🖥️ Desktop window

**Where:** a small app for Linux (built and tried on Manjaro KDE), with macOS and Windows builds
possible: [apps/desktop/README.md](../apps/desktop/README.md).

- **Ctrl+Alt+Space** (macOS: Cmd+Shift+Space) opens a ~420×640 window from anywhere: type a
  question, read the answer, approve what waits. *Open full* opens the chat in the browser.
- A **desktop notification** when moloko writes first or an action waits for approval; a click
  shows the window. Quiet hours are the server's.
- Tray: show/hide, always on top, start at login, hotkey, server address, quit.
- Sign in with your **password** (passkeys don't work in this window). On KDE Wayland, bind
  `moloko-desktop --toggle` as a system shortcut instead of the built-in hotkey.
- The same page works in any browser: `/quick`.

## 🎓 Learning — moved to moloko learn

Topics, review cards (FSRS), the streak, the weekly plan and the project loop moved to a separate
product, **[moloko learn](https://github.com/mmeirbek/moloko-learn)**, on 2026-12-02. The *teacher* and *coach* roles were removed on 2026-12-03.

## ♞ Chess

**Where:** the sidebar → *Chess*. Optional: the chess service must be turned on first
([deployment.md](deployment.md), section 8d).

moloko reviews the games you play on **lichess** and **chess.com**:

- Enter your usernames on the Chess page (*Accounts*). No passwords or tokens: only your public
  games are read. New games arrive on their own every 15 minutes; *Import now* starts an import
  within a minute.
- Every game is analysed by **Stockfish** on your server: accuracy, blunders, mistakes and
  inaccuracies, the Lichess way. New games are analysed within minutes; the up to 200 older games
  of the first import only at night (01–07 your time), so the laptop stays quiet in the day.
  Bullet is imported but not analysed (*Analyse again* does it by hand).
- A game page shows the board, White's chances move by move (tap the graph to jump), the moves
  with your mistakes marked, and the **key moments**: *Think first* shows the position, *Show the
  answer* the engine's better move and line.
- A short review in Russian explains the 2–3 key moments. Moves and evaluations always come from
  the engine; a model only explains them, and every move it writes is checked — sentences with
  any other move are removed (the page says so). Without a model the review is a plain template.
  One cheap model call per game, counted in Costs.
- In chat, a ```` ```fen ```` or ```` ```pgn ```` block is drawn as a board (a game can be stepped
  through).
- Agents can read your games and reviews, ask the engine about a position or game, see your
  recurring weaknesses and import new games (tools in the *Chess* group).

### The teacher

The Chess page has three more tabs, made for the phone as much as the laptop:

- **Play** — a game with the teacher watching. Levels 1–6 are Maia (≈1100 to ≈1900): the
  opponent plays like a human of that rating and makes a human's mistakes, not an engine's random
  blunders; 7 and 8 are Stockfish («Движок»). Pick a level and a colour. After each of your moves the teacher shows its verdict (best, good, inaccuracy,
  mistake, blunder — measured by the engine) and, for a mistake, says why in two or three
  sentences while the board shows your move in red, the reply you missed in orange and, one tap
  later, the better move in green. On a phone a one-line chip right under the board («?? Зевок ·
  Почему?») opens the full comment. *Hint* first points at a piece, then shows the move; *What's
  the plan?* explains the position (both work when it is your move, the page says so); *Take back*
  and *Сыграть иначе* undo your move; *Перевернуть* flips the board; a game survives a page
  reload.
- **Lessons** — step-by-step lessons on the board: tactics (fork, pin, skewer, discovered
  attack), endgame basics (mate with the queen, opposition, the rule of the square) and openings
  (principles, Scholar's mate, London, Sicilian). Lessons from **your own games** appear once
  games are analysed: positions where you went wrong (find the better move) and the openings you
  play most. Progress is saved. *Remember my weak spots* keeps a note «Шахматы: мои слабые места»
  in Memory (project «шахматы»), updated after each game with the teacher.
- **Ask** — move pieces on the board or paste a FEN or PGN and ask «что здесь делать?». The
  engine's lines show the chances (%) of the side to move.

Opening names from lichess and chess.com are shown in Russian when moloko knows them.

The teacher talks Russian. Every move it names is checked against the engine's lines — a sentence
with a made-up move is never shown — and without a model it still answers from the engine alone.
One cheap model call per comment or question, counted in Costs (`CHESS_COACH_MODEL` picks the
model). The service must be on for Play and Ask; lessons work without it.

Coming next: daily training on positions from your own games, puzzles for your weak motifs,
chess in moloko's chat and messages, and voice for the teacher.

## 🎬 Videos (TikTok / YouTube Shorts)

**Where:** the sidebar → *Videos*. Rendering is optional: the `render` service must be turned on
first ([deployment.md](deployment.md), section 8f). Without it you can still plan and write.

moloko helps make short vertical videos in your style — from an idea to a 1080×1920 MP4 you
post yourself:

- **Idea → script.** Write the idea, tap *Write with moloko* (or ask the «Видеопродюсер» agent):
  one model call writes a hook and 6–12 short scenes (5–10 s each) in Russian, using what
  moloko knows about you. Every scene can be edited, moved or removed; each has a spoken line, a short on-screen
  text and a b-roll search query.
- **Voice.** Your own recording is the default: the *Voice* tab shows the script as a
  teleprompter while you record on the phone (or upload a file). A TTS voice (your speech
  provider) is for drafts only; *No voice* makes a silent draft.
- **Motion:** every clip and photo slowly zooms in or out over its scene, so the picture keeps
  changing; cuts between scenes are hard cuts.
- **Captions** are burned in, 2–3 words a line, the word being said highlighted in yellow and
  popping slightly; the scene's big text fades in at the top. Word
  times come from the local speech recognition when it is on; otherwise words are spread over
  the voice. The spelling of your script is kept.
- **B-roll:** your own clips and photos, or Pexels / Pixabay clips when you add their free keys
  (the author is credited on the project). Without keys or clips scenes get calm gradients.
- **Render** runs on your server, one video at a time. The page shows the stages — Script →
  Voice → Captions → Footage → Edit → Ready — with the current one live (tap a stage to open its
  panel: on a phone that is the only way between Script, Voice and Video), a storyboard whose scene
  cards fill in as their footage is found, how far the edit has got in percent, and the stage
  where a failed render stopped. *Cancel* stops a render at once, even in the middle of the
  edit. The result plays in the page with the TikTok safe zone shown; *Share* opens the iPhone
  share sheet (TikTok, YouTube, Photos), *Download* saves the MP4. No music is added: add a
  sound in the TikTok app.
- **Posting is by hand.** Mark where you posted (platform and link); the plan
  shows the next 7 days.
- Kazakhstan is not in TikTok's Creator Rewards, so the same files fit **YouTube Shorts**
  (monetised in Kazakhstan) and Instagram Reels.

Coming next: view stats and a learning loop, automatic posting, music.

## 🤖 Agents and tasks

**Where:** the sidebar (your work list), *Agent Office*; a task opens like a chat.

- The **Orchestrator** decides: answer directly, or split the task into parts for your agents and
  merge the results.
- **Your agents** each have a model, instructions, memory, tools, an autonomy level and a monthly
  budget. Start from a template: researcher, programmer, reviewer, translator, **architect**,
  **debugger**.
- **Template updates.** When moloko ships a better version of a built-in template (new tools, new
  instructions), the page of every agent made from it shows «Шаблон обновился». *Посмотреть
  изменения* lists the tools the agent gets and loses and whether its instructions change.
  *Обновить* replaces the agent's tool list and instructions with the template's — your own edits
  to those two are replaced too; name, model, autonomy, per-tool rules, limits, memory, budget and
  contacts stay. *Оставить как есть* hides the notice until the template changes again. Agents
  made from your own templates are not updated.
- **A task opens as a chat** — the same header, conversation and message box: your request on the
  right, the agent's answer on the left with its work in between, drawn like Claude Code: a dot per
  step, «**Терминал** Тесты · 1 упал», and under it a small box with **IN** (the command, what it
  wrote) and **OUT** (what came out) — three lines until you tap it. When the work is done it folds
  into one line, «12 шагов · 1 мин»; tap to open. Approvals wait right there. The message box is
  the chat's own: write to the agent while it works, stop it, continue or reply after; export the
  answer as Markdown or PDF.
- **The agent's plan.** For work with several steps the agent keeps a short checklist in the task
  — «План · 2/5», each item done, in progress or ahead — and ticks it off as it goes, live, also
  on the phone and after a reload. Every agent can do it, Claude Code and Codex too (their own
  todo lists show up here). It is only the agent's view of its work: the task's state still says
  whether it is really done.
- **Change a task** before the agent starts or while it waits: *Изменить* under your request edits
  the title and the description, and — before it starts — the agent.
- **Photos for agents.** Every box where you write to an agent takes files like the chat: the
  clip, a paste (⌘V of a screenshot) or a drop — the task's box, «Написать агенту» in the office
  and on the agent's page, and the chat when it hands work to the agents or with «@Кодер …» (the
  chat's files go with the task). The files land in the task's folder (`inbox/`), your message names them, and the
  photos go to the agent's model itself — whatever model it has (Claude, OpenAI-type, Codex, Claude
  Code). iPhone photos (HEIC) are sent as JPEG. The Orchestrator sees your photos and gives each
  part the ones it needs. Agents asking each other (`agent_ask`, `agent_tell`) pass only file
  paths, and the office's «Поручить» box (a title) takes no files.
- **Agents see and show pictures.** A screenshot from the agents' browser goes to the agent's
  model as a picture, and any agent can look at a picture in its folder (a chart it drew, your
  photo) with *Посмотреть картинку* — billed like the rest of the call (only the latest few go
  with each step: `AGENT_TOOL_IMAGES`, 4). A model that cannot see pictures is told so instead.
  Codex and Claude Code open pictures in the folder with their own tools. To show you a picture,
  the agent puts it in its answer: it appears in the task's chat, tap to see it full screen.
  Only pictures from the task's folder are drawn; a picture link to a website stays a link.
- **The panel on the right** (desktop: the button in the header; phone: a sheet): the task's goal,
  state, model, tokens and cost, its turns in one line, what waits for you, plan, agents,
  workspace — no steps.
  Under *Изменения* a snapshot of the task's folder after each turn that changed files. Tap a snapshot for the list of files, tap a file for its diff. *Вернуть* puts
  the folder back to that snapshot (only while no agent works in it); the state before is kept as
  a snapshot too, so going back can be undone. Ignored files (`.gitignore`, `node_modules`,
  virtual environments) are not in snapshots and are never touched.
- A worker restart in the middle of a task does not lose it: the cut-off turn is marked
  *прерван* and the task goes on from its last saved step.
- **Coding agents on your subscriptions.** Give an agent a *Codex (ChatGPT)* or a *Claude Code*
  model and it does its task through that official CLI in its own container, right in the task's
  folder, with full access there: commands, file edits, web search. Because the agent's tool
  settings cannot limit the CLI, only an agent with «Полный доступ» can have such a model (the
  agent form says so next to the model). If the server restarts or you pause it mid-task, it
  goes on in the same session from where it stopped instead of starting the task over. Files you send to the task
  land in its `inbox/` where the agent opens them (an iPhone photo also gets a JPEG copy there,
  which the message names, since the CLIs view JPEG, not HEIC), and the photos go to the model
  itself with your message. Each step shows in the task's
  chat; writing to the task continues the same session; «Stop» ends it at once. No API key is used:
  Codex runs on your ChatGPT plan, Claude Code on your Claude Pro/Max plan, and both count tokens
  but cost nothing in moloko's budget. Connect them in Settings → AI models (Claude Code: sign in
  once on the server, then «Check» and «Connect»; the card shows signed in / expired / error and
  has «Sign out»). While you have no usable model at all, a subscription you are signed in to on
  the server is connected by itself — its models simply appear, no «Connect» needed (a provider
  or models you switched off stay off). «ИИ-модель ещё не подключена» shows only when there is
  truly no model: no subscription sign-in, no free model, no API key.
- **Private repositories in Claude Code and Codex tasks.** With GitHub connected, such an agent
  clones your repositories (private ones too) with plain `git clone https://github.com/…`, works
  on them with git as usual and pushes a branch; moloko's server adds the credentials, so the
  token never reaches the agent. Clone and fetch work for the repositories you allowed. They
  also get moloko's other GitHub tools (issues, comments, reviews, CI, merge, «GitHub API»). These
  agents have full access, so a push, a pull request («Открыть pull request») and a new
  repository («Создать репозиторий»: private unless you ask for a public one; added to your
  allowed repositories if you keep a list) go through without asking — unless you set
  «спрашивать» for «Коммит нескольких файлов» (`github_commit_files`, which covers a push) or
  for those tools in the agent's settings. Then a push waits for your approval (or «Одобрить и
  больше не спрашивать» for that repository): git tells the agent to push again later, and the
  task keeps going meanwhile.

## 📐 Coding tasks: spec first

For a task that changes code, the Orchestrator first writes a **spec**: the goal, acceptance
criteria, what is out of scope, risks.

```mermaid
sequenceDiagram
    actor You
    participant O as Orchestrator
    participant A as Agents
    You->>O: "Add a login form"
    O->>O: plan + spec (goal, acceptance criteria)
    O-->>You: The plan waits for your approval
    alt approve
        You->>O: Approve
        O->>A: parts, each with the spec
        A-->>O: results
        O-->>You: result + ✅/❌ for every criterion
    else send back
        You->>O: "Use the existing auth module"
        O->>O: plans again with your notes
    end
```

Switch the approval step in Settings → Agents → *Coding tasks: spec first* (it is skipped when you
gave all agents full access).

## 🧩 Skills

**Where:** Settings → Integrations → *Skills*.

Reusable how-tos in the [SKILL.md](https://agentskills.io) format: a name, one line on when to use
it, the steps. Agents see the list and read a skill before that kind of work. Add your own, import
one you trust, or press **Save as a skill** on a finished task — moloko drafts it, you review it.

moloko ships **built-in skills** too (marked *built-in*): twelve `video-*` how-tos in Russian on
making short videos — hooks, script structures, retention, captions and the safe zone, voice,
b-roll and stock licences, sounds, publishing, platform rules and monetization, analytics, niche
ideas. The «Видеопродюсер» agent and the script writer use them. They update with moloko until you
edit one (then it is yours); a built-in skill can be switched off but not deleted. Agents that run
on Codex or Claude Code get the enabled skills as files in their workspace (`.moloko/skills/`) when
they are allowed `skill_read`. An agent made from a template earlier gets *List skills* and *Read a
skill* when you take the template's update on its page (see Agents and tasks).

## 🖼️ Artifacts

**Where:** under the chat answer or task that made it, and in **Artifacts** in the sidebar (on the
phone: the «Работа» sheet).

Ask an agent or the chat for a page — "сделай отчёт страницей", "нарисуй график расходов",
"небольшое приложение-таймер" — and it makes an **artifact**: a report, chart, dashboard, small
interactive app (HTML), a document (Markdown) or a picture (SVG). A card appears under the answer;
tap **Open** for the full-screen view, on the phone too. Ask for a change ("сделай график синим")
and you get a new version; older ones stay — pick one in the version menu. **Archive** hides an
artifact from the list (the **Archived** tab brings it back with **Restore**).

Artifacts are only visible inside moloko to you, signed in; there are no public links. A page runs
in a locked box: it cannot reach the internet, your moloko session or anything else in moloko, so
an agent's page must be self-contained (charts drawn by its own code, no libraries from the web).
Making or changing one needs no approval — it only changes moloko's own pages — but you can block
the tools for an agent on its page. Every agent can use them, Claude Code and Codex tasks too; the
chat can when its tools are on (not in a spoken answer, and not with Codex). The size of one
version is capped by `ARTIFACT_MAX_BYTES` (1 MB by default).

## ⏰ Schedules

**Where:** *Schedule* in the sidebar, its own section (`/schedules`; the old `/office/schedules` opens it too). Three tabs:

- **Day** — your day as a timeline from wake-up to bed, in your time zone: blocks with a colour
  and icon by kind (code, chess, TikTok, sport, sleep…), free time between them with a button to
  fill it, a red *now* line. Tick a block when it is done; drag its coloured pill (or focus it and
  press ↑/↓) to move it by 15 minutes; tap it to change time, day, length, kind or note. Add one
  with a single line like `18:00 gym 1h` or a template chip. Above the timeline: your habits
  (tap to check, a ring for counted ones like water ×8, the streak with a flame), *How are you*
  (energy and mood, 1–5, the chosen one named under its icon) and the *Plan for the day*; in the evening and for past days, the *Day
  review*. What the agents will do that day shows in grey (*moloko does it*).
- **Week** — the seven days as small bars, what is done, habits; your *routines* (blocks that
  repeat on weekdays: pause, resume, delete) and archived habits (restore).
- **Agents** — tasks agents run on their own: every day at 9, every Monday, the first of the
  month… Missed runs (server off) run once when it is back.

**moloko writes first about your day.** In the morning (08:00 by default) it asks for your plan and
suggests a few blocks for your goals; in the evening (21:30) it asks how the day went. Switch them
and set the time on the *Day* tab; they follow *moloko writes first* (off, paused, quiet hours).
In any chat you can say «перенеси спортзал на 7 вечера» or tell it how the day went: moloko
changes the plan only on your own words in that message.

## 🏢 Pixel office

**Where:** *Agent Office*.

A pixel office in the style of [Pixel Agents](https://github.com/pixel-agents-hq/pixel-agents): a
work room with desks and old computers, a lounge with sofas. Every character is one of your real
agents, and each one always looks the same.

- **Working** — picks a free desk at random, sits and types, its screen is on (reviewing: reads a
  sheet of paper). It keeps that desk until it has nothing to do.
- **Needs you** (an approval or a question) — walks to *your desk*, gets in line, raises a hand,
  a «!» bubble over its head. The line is the first thing to look at.
- **Done** — confetti, then a rest on a lounge sofa with a ✓ (a red ✕ if the task failed).
- **Free** — strolls around the office. **Paused** — sits still at its desk with its screen off.

**The roster** lists your agents, who needs you first: beside the map on a computer, one row above
it on a phone (scroll it sideways).

- **Drag an agent onto the map** (on the phone: hold it for a moment, then drag) to give it work:
  a small prompt asks what to do. *Поручить* creates the task, and the agent walks to a free desk
  and starts; *Без задачи* leaves it strolling in the office.
- **Tap an agent** in the roster to open its settings.
- **+** at the end of the roster (*Новый агент*) opens the templates and agents removed earlier;
  drag one onto the map or press its button. *Свой агент* creates one from scratch.
- With no agents yet, a card above the map says so, with *Нанять агента*.

Tap a character on the map: its task, what it is doing now, approve or decline right there, open
the task, give it a new one, pause or stop. On a phone this is a sheet from the bottom (swipe down
to close); on a computer a panel over the map. Light and dark themes; on a phone the lounge sits
under the work room so characters stay big.

## 📱 Phone app

**Where:** `apps/mobile` — an app for iPhone and Android around the same web app; install steps
(in Russian) in [apps/mobile/README.md](../apps/mobile/README.md).

- First launch asks for the server address (suggests the Tailscale one); then moloko opens like
  any app, without browser bars. Only moloko's own pages stay inside; other links open in the
  system browser.
- **Share → moloko** opens a new chat with the shared text or link in the message box: on Android
  from any app's share menu, on iPhone through a Shortcut (steps in the README). The installed
  PWA on Android has the same share target.
- Microphone for voice mode; the status bar follows moloko's light or dark theme; Android's back
  button goes back through pages.
- **Settings → Appearance → Server address in the app** (shown only in the app) changes
  the address.
- **iPhone without a paid Apple account:** installed with SideStore and the owner's Apple ID,
  refreshed every 7 days; **no notifications in the app** — keep the PWA for them. Passkeys don't
  work in the app; sign in with the password.

## 🧑‍💻 Your IDE

**Where:** Settings → Integrations → *IDE and coding agents*.

1. Create a token for the computer you code on (shown once).
2. Run the `claude mcp add moloko …` command shown there (other clients: a stdio MCP server with the
   same command).
3. Optionally add the Claude Code hook: after each session moloko writes a short work-log note into
   the project's memory.

Your coding agent gets six tools: who you are, search your memory and work, remember, ask moloko,
hand a task to moloko's agents, list recent tasks. Details: [apps/mcp/README.md](../apps/mcp/README.md).

The coding agent saves to memory only when you ask it to, and only while learning is on: with
learning off, «remember» and the session note are refused. What it saved shows in Settings →
Память и профиль → *Memory* marked «Из IDE»; *Undo* or delete it there.

## 🔌 Tools and integrations

**Where:** Settings → *Integrations* (`/settings/integrations`; the old `/integrations` still opens it).

GitHub (read, pull requests with their CI checks, branch, commit, open pull requests, create repositories, issues, reviews, CI, merge), MCP servers, a sandboxed terminal (Python, Node.js,
git), a web browser for agents, file workspaces. Each tool can be switched off; risky ones ask first.

**What agents can do on GitHub.** Read repositories, files, issues, pull requests (with their
files, diff and reviews), commits, CI runs, checks and the end of a failed job's log. Without
asking you (at the «balanced» level; «supervised» asks for every change): create and update
issues (title, text, open/closed, labels, assignees), comment on issues and pull requests,
review a pull request (comment, approve, request changes), change a pull request's title or
text or close/reopen it, request reviewers, re-run CI (all of it or only the failed jobs).
Always with your approval: creating a branch commit on the default branch, committing several
files, opening a pull request, creating a repository, **merging a pull request** (the changes
land on its target branch and may start a deploy), and any change through «GitHub API»
(`github_api`: any other GitHub request — reading runs at once, POST/PUT/PATCH/DELETE wait for
you, and «больше не спрашивать» is never offered for it). Agents with «Полный доступ» (Claude
Code, Codex) do the rest without asking unless you set «спрашивать» for a tool, but a merge and
a «GitHub API» change wait for you even then (for merges, «Одобрить и больше не спрашивать»
lets that agent merge in that repository on its own). Everything stays within your allowed
repositories.
An MCP server's card says «Токен сохранён» (never the token itself), with *Заменить* and *Удалить
токен*; a server without one offers *Добавить токен*.

**GitHub sign-in.** Press «Войти через GitHub», copy the code, open github.com/login/device (on
an iPhone the link opens Safari), paste the code and approve. The card then shows «Подключено как
@login» with your avatar. moloko asks for `repo` (your repositories, private ones too, read and
write) and `workflow` (GitHub Actions files). Choose «Все мои репозитории» or list the
repositories agents may touch. Changes still ask first: choose «Одобрить и больше не спрашивать»
on a request to let that agent do that action in that repository on its own. «Выйти» makes
moloko forget the token. A token you create by hand still works («Альтернатива: токен»). The
first time, register your own OAuth App on GitHub and paste its Client ID
([deployment](deployment.md#5-инструменты-агентов-песочница-github-mcp)).

**Вход продлевается сам.** GitHub выдаёт новым OAuth-приложениям токены на 8 часов. moloko
продлевает такой вход сам, за час до конца, и каждый раз пишет вам в чат moloko: «Доступ к GitHub
продлён, действует до …». В карточке GitHub видно «Продлевается автоматически, действует до …».
Продление идёт, пока вы не нажмёте «Выйти». Если GitHub откажет (например, вы отозвали доступ или
полгода не было продлений), moloko напишет один раз и попросит войти заново в «Настройки →
Интеграции». Сообщать только об ошибках: `GITHUB_RENEWAL_NOTICES=failures`.

## 💸 Costs

**Where:** Settings → *Costs*.

Every model call is in the ledger, with its cost — built-in Claude prices and OpenAI embedding and
speech prices (others: enter the price on the model). Prompt caching cuts the cost of long agent
work. Until you set your own **monthly limit**, moloko stops paid calls at $10 a month
(`DEFAULT_MONTHLY_LIMIT_USD`); set your limit with "stop at the limit"; agents can have their own
budgets. With the limit on, a model with no known price is
refused, so nothing can slip past it.

## ⚙️ Background work

**Where:** Settings → *ИИ-модели* → *Фоновая работа*.

The things the server's `.env` sets, changed from your phone: which of your models does each
background job (chat summaries, learning facts, the nightly tidy-up, sorting chats into projects,
writing first, chess, video scripts, voice mode), the switches (the chat handing work to agents,
sorting into projects, recall, GitHub in chat, episodes, the profile, the chess teacher and
reviews), how long an approval waits (5 minutes to 7 days) and **«Разрешить платные ключи»**.
Each value says whether it is the server's or your choice; «Как на сервере» goes back to `.env`.
Paid keys can only be switched off here: when `.env` forbids them, the switch stays off.

Settings → *Система и данные* also lists what only `.env` changes: the backup hour (UTC), how long
folders of finished tasks are kept, and whether writing first and learning are allowed on the server.

## 🔒 Safety and approvals

- Agents use tools only through permission checks; sensitive actions wait for your **approval**
  (with the exact action shown), unless you grant full access.
- Several actions waiting? **«Одобрить всё»** (on *Одобрения* and in the island) approves, after one
  confirmation, every request on your screen — each once, exactly as its own *Одобрить*; ones
  answered or expired meanwhile are skipped, and you see how many were approved.
- Commands run in fresh, locked-down containers with limits; downloads only from package registries
  when allowed.
- API keys are encrypted and never reach the browser. Everything agents do is in the audit log
  (Settings → *Audit log*).
- An emergency **stop** for all agents: Settings → Agents.

More: [security.md](security.md).
