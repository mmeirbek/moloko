<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · **日本語** · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*これは翻訳版です。英語版の README と内容が異なる場合は、英語版が最新です。*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — 草原にいるピクセルの牛" width="120" />

# moloko

**あなただけの AI コンパニオンと AI オフィスを、あなた自身のコンピューターで。**

あなたのことを覚えていて、友人・メンター・先生として話しかけ、大事なときには自分から連絡してくれます。<br/>
さらに、裏側で本当の仕事をこなす AI エージェントのチームを動かします。

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

[インストール](#インストール) · [機能](#moloko-でできること) · [しくみ](#しくみ) · [ドキュメント](../README.md) · [ロードマップ](../roadmap.md)

</div>

---

## moloko を選ぶ理由

「パーソナル」をうたう AI アシスタントの多くは、誰か別の人のサーバーで動いていて、チャットが変わるたびにあなたのことを忘れてしまいます。
moloko は違います。

- 🏠 **あなたのものです。** 自宅サーバー、古いノートパソコン、VPS など、あなたが持っているマシンで動きます。チャット、
  記憶、ファイルはすべてあなた自身のデータベースに残ります。moloko のクラウドはなく、私たちのアカウントも必要ありません。
- 🧠 **覚えています。** *あなた*が書いたことからあなたについての事実を学び、あなたがどんな人かを短いプロフィールにまとめ、
  関係があるときには過去のチャットや作業を思い出します。
- 🤝 **ただのチャットボットではなく、相棒です。** 友人、メンター、先生、コーチ、コードレビュアーといった役割を選べば、
  自分から様子をうかがってくれたり、答えを読み上げてくれたり、学習を手伝ってくれたりします。
- 🛠️ **仕事を片づけます。** オーケストレーターが大きなタスクを AI エージェントに分担させ、エージェントは本物のツール
  （ファイル、サンドボックス化されたターミナル、Web、GitHub）を使います。リスクのある操作にはあなたの承認が必要です。
- 💸 **1 円単位まで見えます。** 料金表の内蔵、プロンプトキャッシュ、そして支出を止められる月間上限を備えています。

moloko は [Apache License 2.0](../../LICENSE) のもとで公開されているオープンソースです。

## moloko でできること

| | 機能 | ひとことで |
|---|---|---|
| 💬 | **チャット** | 接続したどんなモデルでも：Anthropic、OpenAI、無料プラットフォーム（Gemini、Groq、OpenRouter…）、ChatGPT のサインインで使う Codex。ファイル、画像、音声入力にも対応。 |
| 🧠 | **記憶** | メッセージから事実を学び、日付とともに保存します（「以前は…、今は…」）。どの変更も元に戻せます。 |
| 🪪 | **プロフィール** | あなたについての 5 つの短いメモ（どんな人か、目標、プロジェクト、スキル、どんな手助けが好きか）。すべてのチャットとエージェントが参照します。 |
| 🎭 | **役割** | 友人、メンター、先生、コーチ、コードレビュアー、またはオリジナル。チャットごとに選べて、それぞれ独自の声を持ちます。 |
| 📨 | **自分から連絡** | 大事なときのさりげない声かけ、朝のダイジェスト、おやすみ時間、1 日の上限。アプリ内、プッシュ通知、または Telegram で届きます。 |
| 🔊 | **音声** | 声で質問して、答えを耳で聞けます。音声認識はローカルで動作。読み上げはローカル、プロバイダー経由、または端末上で行えます。 |
| 🎓 | **先生** | あなたが学んでいることや間違えたことに気づき、復習カードを作って、ちょうどよいタイミングで出してくれます（間隔反復）。 |
| 🤖 | **エージェント** | オーケストレーターが計画を立て、各部分をエージェントに渡し、結果をまとめます。コードの場合は、まず仕様、次にあなたの承認、それから作業です。 |
| 🧩 | **IDE の中で** | Claude Code、opencode、Cline、Cursor 向けの MCP サーバー。あなたの記憶、検索、「これを moloko に任せる」がエディターの中で使えます。 |
| 🐄 | **ピクセルオフィス** | 登場するキャラクターはすべて本物のエージェントで、実際の状態に合わせて動きます。 |
| 🔒 | **安全性** | エージェントは権限チェックと承認を経て、隔離されたコンテナ内で動きます。キーは暗号化され、すべてが監査ログに記録されます。 |

👉 すべての機能を案内するツアーはこちら：**[docs/features.md](../features.md)**

## しくみ

```mermaid
flowchart LR
    you(["📱 💻 あなた — スマホ、ノートPC、<br/>IDE、Telegram"])
    subgraph server ["🏠 あなたのサーバー (Docker Compose)"]
        web["Web アプリ<br/>Next.js"]
        api["バックエンド<br/>FastAPI"]
        worker["ワーカー<br/>エージェント · スケジュール · 声かけ"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["サンドボックス<br/>隔離されたコンテナ"]
        speech["音声<br/>Whisper · Kokoro"]
    end
    models(["☁️ AI プロバイダー<br/>あなたのキー"])

    you -- "プライベートネットワーク (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "あなたが送ったものだけ" --> models
    worker --> models
```

- 残しておくべきデータはすべて **あなたの PostgreSQL** にあります。AI プロバイダーが見るのは、あなたが送ったメッセージだけです。
- moloko は `127.0.0.1` でのみ待ち受けます。あなたのデバイスは、プライベートな
  [Tailscale](https://tailscale.com) ネットワークを通じてアクセスします。
- 記憶、ファイル、Web ページは、常に**指示としてではなくデータとして**モデルに渡されます。

詳しくは：[アーキテクチャ](../architecture.md) · [セキュリティ](../security.md)

## インストール

**必要なもの：** **Docker** が入った Linux マシン、4 GB 以上のメモリ（8 GB 以上を推奨）、そして
約 15 GB の空きディスク容量。

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

インストーラーはマシンをチェックし、moloko を `~/moloko` にダウンロードし、シークレットを生成し、メモリに合った音声
モデルを選び、すべてをビルドして起動し、最後にあなたの名前とパスワードを尋ねます。
**アップデートするときは、同じコマンドをもう一度実行するだけです。**

スマホやほかのデバイスから moloko を使うには、[Tailscale](https://tailscale.com/download) をインストールして
`--tailscale` を付けます。

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| オプション | 内容 |
|---|---|
| `--tailscale` | moloko をあなたの Tailscale デバイスに公開します（sudo が必要） |
| `--stt small\|medium\|large-v3-turbo` | 音声認識モデルを選びます（デフォルト：メモリ量に応じて） |
| `--tts` | ローカルの読み上げ機能もインストールします（Kokoro、約 3 GB。ロシア語の声はありません） |
| `--no-browser` | エージェント用 Web ブラウザーのイメージを省きます（初回インストールが速くなります） |
| `--dir PATH`, `--ref TAG` | 別の場所に、または特定のバージョンをインストールします |

手順を追ったガイド、アップデート、バックアップ：**[docs/getting-started.md](../getting-started.md)**

## はじめの一歩

1. **AI プロバイダーを追加する** — 設定 → AI → *AI プロバイダー*（Settings → AI → AI providers）：API キーを貼り付けるか、無料のプロバイダーを追加します。
2. **月間上限を設定する** — 設定 → *コスト*（Settings → Costs）：上限を決めて「上限で停止」をオンにします。
3. **あいさつする** — チャットを開きましょう。moloko に少し自己紹介をしてみてください。話すほどあなたのことを学びます。
4. **役割を選ぶ** — チャットのモデルの横で：友人、メンター、先生、コーチ、レビュアーから選べます。
5. **お好みで** — moloko から連絡してもらう（設定 → 通知（Settings → Notifications））、Telegram をつなぐ、
   IDE をつなぐ（連携 → IDE（Integrations → IDE））。

## エディターで使う moloko

**連携 → IDE** でトークンを作成してから、次を実行します。

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

これでコーディングエージェントが、あなたがどんな人かを読み取り、記憶や過去の作業を検索し、決定事項を保存し、
長いタスクを moloko のエージェントに任せられるようになります。詳しくは：[apps/mcp/README.md](../../apps/mcp/README.md)

## ドキュメント

| | |
|---|---|
| 📖 [ドキュメント目次](../README.md) | どこに何があるか |
| 🚀 [はじめに](../getting-started.md) | インストール、はじめの一歩、アップデート、バックアップ |
| ✨ [機能](../features.md) | 各機能でできることと使い方 |
| 🏗️ [アーキテクチャ](../architecture.md) | 各部品がどう組み合わさっているか |
| 🔒 [セキュリティ](../security.md) | あなたのデータとマシンを守るもの |
| 🔌 [API](../api.md) | すべてのエンドポイント |
| 🗺️ [ロードマップ](../roadmap.md) | できていることと、これからのこと |
| 🧭 [設計判断](../decisions.md) | なぜこうなっているのか |

## 開発

Docker、Node.js 22、[uv](https://docs.astral.sh/uv/) が必要です。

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

アプリは http://localhost:3000 で、API ドキュメントは http://localhost:8000/api/docs で開きます。
すべてのチェック（CI で実行される内容）：`infrastructure/scripts/check.sh`

<details>
<summary><b>リポジトリの構成</b></summary>

| パス | 中身 |
|---|---|
| `apps/api/` | FastAPI バックエンド：ルーター → サービス → リポジトリ → モデル、Alembic マイグレーション、テスト |
| `apps/web/` | Next.js アプリ（App Router）、Tailwind、shadcn/ui、TanStack Query、next-intl（en、ru） |
| `apps/stt/` | ローカル音声認識サービス（faster-whisper） |
| `apps/mcp/` | IDE 向けの MCP サーバーと Claude Code フック |
| `apps/mac-island/` | オプションの macOS「Dynamic Island」コンパニオン |
| `packages/shared-types/` | API から生成された TypeScript の型 |
| `infrastructure/` | Dockerfile、Caddy、スクリプト（インストール、デプロイ、バックアップ、チェック） |
| `docs/` | ドキュメント |

</details>

## コントリビュート

Issue やプルリクエストは大歓迎です。まずは [CONTRIBUTING.md](../../CONTRIBUTING.md) をご覧ください。
セキュリティの問題は非公開で報告してください：[SECURITY.md](../../SECURITY.md)。コーディングエージェント向けのメモ：
[CLAUDE.md](../../CLAUDE.md)

## ライセンス

[Apache License 2.0](../../LICENSE)。moloko という名前とピクセルの牛のロゴはこのプロジェクトを示すものです。
別の製品には使わないでください。サードパーティに関する表記：[THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md)
