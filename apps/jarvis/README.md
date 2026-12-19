# Jarvis

moloko's voice on your laptop. Say «Джарвис, …» and it answers out loud; it greets you in the
morning with the day's plan, sends you to bed when you sit in YouTube late at night and reminds
you to take a break. It has a small floating window with a face, today's diary and a map of what
moloko remembers about you.

Everything that hears and speaks runs on the laptop: GigaAM for speech recognition, MOSS-TTS-Nano
for the voice. Conversation goes to Claude Haiku, or to a model in Ollama when you set
`JARVIS_BRAIN=local` (see below). Hard questions and work on the desktop
(«открой chess.com и начни партию 1+1») go to Claude Code with your Claude subscription, which
controls the desktop through [computer-use-linux](https://github.com/agent-sh/computer-use-linux).

## What it understands without a model

| Say | It does |
|---|---|
| «Джарвис, открой гитхаб / chess.com / lichess.org» | opens the site |
| «Джарвис, включи видео про шахматы», «включи спокойную музыку» | opens the first YouTube video |
| «Джарвис, поставь будильник на 7 утра», «напомни выпить воды через 40 минут» | sets an alarm |
| «Джарвис, сколько времени?» | tells the time |
| «Джарвис, стоп» | stops talking |
| «Джарвис» … (pause) … «как дела?» | the name alone opens it; the next phrase is the command |

Anything else goes to the local model, which may hand it to Claude.

## Install

Needs Linux with PipeWire and Hyprland (other Wayland compositors: the desktop part may need
work), [uv](https://docs.astral.sh/uv/), Ollama with `qwen3.5:4b`, Node (for computer-use-linux),
Claude Code signed in, and `ydotool`.

1. Put the reference voice at `~/.local/share/moloko-jarvis/voice/jarvis.wav` (10 s of the voice
   Jarvis should speak with; ours was designed once with Qwen3-TTS VoiceDesign).
2. `apps/jarvis/install.sh` — downloads the models (pinned), installs computer-use-linux into
   `~/.local/share/moloko-jarvis/cul`, turns on desktop accessibility and starts two user services:
   `moloko-jarvis-voice` (speech on 127.0.0.1:8791) and `moloko-jarvis`.
3. For the plan and the memory map: moloko → Integrations → IDE → new token, then put it into
   `~/.config/moloko-jarvis/env` as `MOLOKO_TOKEN=mlk_…` and
   `systemctl --user restart moloko-jarvis`.
4. Restart Firefox once after the install: apps expose what is on screen to Jarvis only when they
   start with accessibility on.

Instant commands: time, alarms and reminders, «открой …», YouTube, «громче / тише», «выключи звук», «пауза / продолжи / следующее», «что у меня сегодня». Anything else goes to Claude (your subscription), so keep Claude Code signed in; without it Jarvis falls back to the slow local model.

Jarvis answers only your voice. Say «Джарвис, запомни мой голос» and then four phrases to record
it (or again, to re-record); «Джарвис, забудь мой голос» makes it answer anyone. You can cut it
off while it speaks: «Джарвис, стоп».

The voice keeps up with speech only in the *balanced* or *performance* power profile; in
*power-saver* it is 3–4 times slower.

Settings (all optional) go into `~/.config/moloko-jarvis/env`: `JARVIS_DAY_VOLUME` (0.70),
`JARVIS_NIGHT_VOLUME` (0.45), `JARVIS_NIGHT_FROM` (23), `JARVIS_NIGHT_TO` (7),
`JARVIS_MORNING_FROM` (6), `JARVIS_LOCAL_MODEL` (qwen3.5:4b), `JARVIS_VOICE` (path to the voice),
`JARVIS_VOICE_MATCH` (0.45, how close a voice must be to yours), `JARVIS_CHAT_MODEL` (haiku),
`JARVIS_CITY` (for the weather), `JARVIS_BRAIN` (`claude`, or `local` for the Ollama model first),
`JARVIS_OLLAMA_URL` (http://127.0.0.1:11434).

### A model on another computer

Ollama can run on a stronger machine in your Tailscale network, e.g. a Mac with 16 GB and
`gemma4:12b`: `JARVIS_BRAIN=local`, `JARVIS_OLLAMA_URL=http://<its Tailscale address>:11434`,
`JARVIS_LOCAL_MODEL=gemma4:12b`. Jarvis keeps the model loaded there; when that machine sleeps
or is offline, Claude answers after a 3-second try. Open Ollama only to Tailscale, not to the
Wi-Fi: it has no password.

Logs: `journalctl --user -u moloko-jarvis -u moloko-jarvis-voice -f`.
Remove: `apps/jarvis/install.sh --remove` (your diary and models stay).

## Privacy

The microphone audio never leaves the laptop and is not saved; only phrases that start with
«Джарвис» are acted on and written to the diary. What it sees on the desktop is the focused
window's title and whether the cursor moved — no screenshots, unless you ask it to do something
on the screen; then Claude looks at the screen to do it.

## Tests

`cd apps/jarvis && uv run pytest && uv run ruff check .`

## Ollama for moloko itself

`systemd/moloko-ollama-bridge.service` forwards `172.25.0.1:11434` (moloko's `edge` Docker network
only) to Ollama on `127.0.0.1`, without root and without opening Ollama to the Wi-Fi. In moloko:
Settings → AI models → add an OpenAI-compatible provider with the address
`http://172.25.0.1:11434/v1` and the model `qwen3.5:4b`. For Ollama on another computer in
Tailscale, use its address: `http://100.x.y.z:11434/v1`. Private and Tailscale addresses count
as free.
