# Getting started

From nothing to your own moloko in about 20 minutes. For every detail (passkeys, Tailscale
access rules, off-site backups, auto-deploy), see the full
[deployment guide](deployment.md) (in Russian).

**On this page:** [What you need](#what-you-need) · [Install](#install) ·
[Open it on your devices](#open-it-on-your-devices) · [First steps](#first-steps) ·
[Updating](#updating) · [Backups](#backups) · [When something is wrong](#when-something-is-wrong) ·
[Removing moloko](#removing-moloko)

---

## What you need

| | Minimum | Recommended |
|---|---|---|
| Computer | Any Linux machine that stays on: a home server, an old laptop, a mini-PC, a VPS | 4+ CPU cores |
| Memory | 4 GB | 8–16 GB (speech recognition for video captions uses 2–4 GB) |
| Disk | 15 GB free | 30 GB+ (images, models, backups) |
| Software | Docker with Compose v2, `git`, `curl`, `openssl` | Tailscale, to reach it from your phone |
| AI | An API key from a provider, **or** a free provider | — |

<details>
<summary><b>Installing Docker</b> (if you don't have it yet)</summary>

**Ubuntu / Debian** — follow [docs.docker.com/engine/install](https://docs.docker.com/engine/install/),
then:

```bash
sudo usermod -aG docker $USER   # then log out and in
```

**Manjaro / Arch:**

```bash
sudo pacman -S --needed docker docker-compose docker-buildx git curl openssl
sudo systemctl enable --now docker
sudo usermod -aG docker $USER   # then log out and in
```

</details>

## Install

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

What happens:

1. The installer checks Docker, memory and disk.
2. It downloads moloko into `~/moloko`.
3. It writes `~/moloko/.env` with fresh secrets. **Keep a copy of this file in your password
   manager**: without it, encrypted keys and off-site backups cannot be read.
4. It picks a speech-recognition model (for video captions) that fits your memory.
5. It builds and starts everything. The first time takes 10–20 minutes.
6. It asks for your login name, your name and a password (12+ characters).

Useful options (add them after `bash -s --`):

| Option | What it does |
|---|---|
| `--tailscale` | Also open moloko to your Tailscale devices (needs sudo) |
| `--stt small\|medium\|large-v3-turbo` | Speech-recognition model for video captions: smaller is lighter, larger is more accurate |
| `--tts` | Local voice-over for videos (Kokoro, ~3 GB). English and several other languages; Russian goes to your provider (`--tts-ru` for Piper with Russian) |
| `--no-browser` | Skip the agents' web browser image (faster) |
| `--yes` | No questions; create the owner later yourself |

## Open it on your devices

- **On the server itself:** http://127.0.0.1:8080
- **On your phone and laptop:** install [Tailscale](https://tailscale.com/download) on the server and
  on your devices (same account), then run the installer again with `--tailscale`. moloko is then at
  `https://moloko.<your-tailnet>.ts.net`, reachable only from your own devices.
- **As an app on the phone:** open that address, then *Share → Add to Home Screen* (iPhone, Safari)
  or *Menu → Install app* (Android, Chrome). Notifications while moloko is closed work on iPhone only
  from the Home Screen app.

## First steps

| Step | Where | Why |
|---|---|---|
| 1. Add an AI provider | Settings → AI → *AI providers* | Paste an API key (Anthropic, OpenAI…) or add a free provider. Then *Import models* and choose a default model. |
| 2. Set a monthly limit | Settings → *Costs* | A limit with "stop at the limit" on — moloko refuses new model calls when it is reached. Until you save one, it stops at $10 a month. |
| 3. Talk | Chat | Say who you are and what you work on. moloko learns facts as you talk (Settings → Память и профиль). |
| 4. Pick a role | Next to the model picker in a chat | Friend, mentor or code reviewer. |
| 5. Check your profile | Settings → Память и профиль → *Your profile* | Five short notes about you; fix anything wrong, lock what must not change. |
| 6. Optional | Settings → Notifications | Let moloko write first, connect Telegram. |
| 7. For agents | Settings → AI models → *Claude Code* / *Codex* | moloko's two agents, Claude Code and Codex, work on your Claude or ChatGPT subscription; sign in to one or both ([deployment.md](deployment.md), sections 8c and 8d). |
| 8. Optional | Integrations → IDE | Connect Claude Code or another coding agent. |
| 9. Optional | `.env`: `COMPOSE_PROFILES=embed`, `EMBED_URL=http://embed:8300` | Free search by meaning on the server (bge-m3, ~2.5 GB RAM), no API key: [deployment.md §8h](deployment.md#8h-поиск-по-смыслу-на-сервере-bge-m3-по-желанию). |

All features, one by one: [features.md](features.md).

## Updating

Run the installer again — it updates in place and keeps your data:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

Or from the folder: `cd ~/moloko && git pull && NO_PULL=1 infrastructure/scripts/deploy.sh`.
A backup is made before every update. You can also let the server update itself after every green
commit — see *auto-deploy* in the [deployment guide](deployment.md).

## Backups

- Every day the `backup` service saves the database and the agents' work folders, checks them, and
  keeps 7 daily and 4 weekly copies. Every Sunday it test-restores the newest one.
  Status: Settings → *Backups*.
- **A backup on the same machine is not enough.** Set up encrypted off-site copies (Backblaze B2,
  Cloudflare R2, a USB disk or your own SFTP server): section 6a of the
  [deployment guide](deployment.md), then `infrastructure/scripts/offsite-init.sh`.
- A backup right now: `infrastructure/scripts/backup-now.sh`.

## When something is wrong

```bash
cd ~/moloko
docker compose ps                       # which service is unhealthy
docker compose logs --tail 100 backend  # or worker, frontend, stt …
infrastructure/scripts/deploy.sh        # rebuild and restart, with health checks
```

The app's own status page: Settings → *System*. More answers: section 10 of the
[deployment guide](deployment.md). Still stuck? [Open an issue](https://github.com/mmeirbek/moloko/issues).

## Removing moloko

```bash
cd ~/moloko && docker compose down        # stops everything, keeps your data
```

To delete the data too, also remove the Docker volumes (`docker compose down -v`) and the folder —
**this cannot be undone**; make a backup first if you might want it later.
