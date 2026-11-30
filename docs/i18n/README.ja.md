<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · **日本語** · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*これは翻訳です。英語のREADMEと異なる場合は、英語版が優先されます。*

<div align="center">

<img src="../../apps/web/public/icons/icon-192.png" alt="moloko — メドウのピクセルカウ" width="120" />

# moloko

**あなた自身のコンピュータで動作する、自分だけのAIコンパニオンとAIオフィス。**

あなたを覚え、友人、メンター、教師として会話し、重要な時に最初に書き込み、バックグラウンドで実際の作業を行うAIエージェントのチームを実行します。

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](../../LICENSE)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2ea44f)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-App_Router-000000?logo=nextdotjs&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![GitHub last commit](https://img.shields.io/github/last-commit/mmeirbek/moloko?logo=github)
![GitHub contributors](https://img.shields.io/github/contributors/mmeirbek/moloko?logo=github)

[インストール](#インストール) · [機能](#機能) · [仕組み](#仕組み) · [ドキュメント](docs/README.md) · [ロードマップ](docs/roadmap.md)

</div>

---

## molokoとは

molokoはあなたが所有するマシン（ホームサーバー、古いノートパソコン、VPS）上で動作します。チャット、メモリ、ファイルはすべてあなた自身のデータベースに保存されます。molokoクラウドはありません。アカウントもありません。

| | |
|---|---|
| 🏠 | **あなたのもの。** あなたのハードウェア上で動作。データはあなたのPostgreSQLに保存。 |
| 🧠 | **覚えます。** あなたが書いたことから学び、プロファイルを保持、過去のチャットを思い出す。 |
| 🤝 | **コンパニオン。** 友人、メンター、教師、コーチ、コードレビュアー — あなたに連絡を取る。 |
| 🛠️ | **成し遂げる。** オーケストレーターが大きなタスクをAIエージェントに分割 — リスクのある操作はあなたの承認が必要。 |
| 💸 | **透明。** 組み込み価格、プロンプトキャッシュ、月次支出制限。 |

## 機能

| | 機能 | 簡単に |
|---|---|---|
| 💬 | **チャット** | 接続した任意のモデル：Anthropic、OpenAI、無料プラットフォーム（Gemini、Groq、OpenRouter…）、ChatGPTログイン付きのCodex。ファイル、画像、音声入力。 |
| 🧠 | **メモリ** | メッセージから事実を学び、日付付きで保存（「昔は… 今は…」）、すべての変更を元に戻せます。 |
| 🪪 | **プロファイル** | あなたについての5つの短いメモ（あなたは誰か、目標、プロジェクト、スキル、どのような助けが好きか）が、すべてのチャットとエージェントで見られます。 |
| 🎭 | **ロール** | 友人、メンター、教師、コーチ、コードレビュアー、またはあなた自身のロール — チャットごとに選択、それぞれに独自の声があります。 |
| 📨 | **最初に書き込む** | 重要な時に優しくチェックイン、朝のダイジェスト、静かな時間、1日の上限。アプリ内、プッシュ通知、またはTelegramで。 |
| 🔊 | **音声** | 質問を話しかけ、答えを聞く。ローカル音声認識。音声出力はローカル、プロバイダー経由、またはデバイス上で。 |
| 🎓 | **教師** | あなたが学習中または間違えたことに気づき、復習カードを作成し、適切なタイミングで戻してきます（間隔反復）。 |
| 🤖 | **エージェント** | オーケストレーターが計画を立て、あなたのエージェントに部分を割り当て、結果をマージします。コードの場合は：仕様書を先に、あなたの承認を得てから、作業。 |
| 🧩 | **あなたのIDEで** | Claude Code、opencode、Cline、Cursor用のMCPサーバー：あなたのメモリ、検索、そして「molokoにこれを渡す」をエディターで直接。 |
| 🐄 | **ピクセルオフィス** | すべてのキャラクターは実際のエージェントであり、実際の状態に従って動きます。 |
| 🔒 | **安全性** | エージェントは権限チェックと承認を介して動作し、隔離されたコンテナ内で実行され、キーは暗号化され、すべてが監査ログに記録されます。 |

👉 すべての機能のガイドツアー： **[docs/features.md](docs/features.md)**。

## 仕組み

```mermaid
flowchart LR
    you(["📱 💻 あなた — 電話、ノートパソコン、<br/>IDE、Telegram"])
    subgraph server ["🏠 あなたのサーバー (Docker Compose)"]
        web["Webアプリ<br/>Next.js"]
        api["バックエンド<br/>FastAPI"]
        worker["ワーカー<br/>エージェント・スケジュール・チェックイン"]
        db[("PostgreSQL<br/>+ pgvector")]
        sandbox["サンドボックス<br/>隔離されたコンテナ"]
        speech["音声<br/>Whisper · Kokoro"]
    end
    models(["☁️ AIプロバイダー<br/>あなたのキー"])

    you -- "プライベートネットワーク (Tailscale)" --> web
    web --> api
    api --> db
    worker --> db
    worker --> sandbox
    api --> speech
    api -- "あなたが送信したものだけ" --> models
    worker --> models
```

- すべての永続データは **あなたのPostgreSQL** に保存されます。AIプロバイダーが見るのはあなたが送信するメッセージのみです。
- molokoは `127.0.0.1` のみをリッスンします。あなたのデバイスはプライベートな [Tailscale](https://tailscale.com) ネットワーク経由でアクセスします。
- メモリ、ファイル、ウェブページは常にモデルに **データとして、指示としてではない** 形で提供されます。

詳細は： [アーキテクチャ](docs/architecture.md) · [セキュリティ](docs/security.md)。

## テクノロジースタック

| レイヤー | テクノロジー |
|---|---|
| バックエンド | FastAPI, Python 3.12, SQLAlchemy (async), Alembic |
| データベース | PostgreSQL + pgvector, Valkey (Redis互換) |
| フロントエンド | Next.js (App Router), Tailwind CSS, shadcn/ui, TanStack Query |
| 音声 | faster-whisper (STT), Kokoro (TTS, オプション) |
| エージェント | ARQワーカーキュー, オーケストレーター, サンドボックス化されたコンテナ |
| IDE統合 | MCPサーバー (stdio + HTTP), Claude Code, opencode, Cline, Cursor |
| インフラストラクチャ | Docker Compose, Caddy, Tailscale Serve |

## インストール

**必要なもの：** **Docker** がインストールされたLinuxマシン、メモリ4GB以上（8GB以上推奨）および約15GBの空きディスク容量。

### ワンコマンドインストール

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

インストーラーはマシンをチェックし、molokoを `~/moloko` にダウンロードし、秘密鍵を生成し、メモリに合わせた音声モデルを選択し、すべてを構築して起動し、あなたの名前とパスワードを尋ねます。**同じコマンドを再実行するとアップデートされます。**

### Tailscaleを使用したインストール（電話や他のデバイス用）

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

| オプション | 機能 |
|---|---|
| `--tailscale` | Tailscaleデバイスにmolokoを開放 (sudoが必要) |
| `--stt small\|medium\|large-v3-turbo` | 音声認識モデルの選択 (デフォルト：メモリに応じて) |
| `--tts` | ローカル音声出力もインストール (Kokoro, ~3 GB; ロシア語の音声なし) |
| `--no-browser` | エージェント用ウェブブラウザイメージをスキップ (初回インストールを高速化) |
| `--yes` | 質問をスキップ。所有者アカウントは後で自分で作成 |
| `--dir PATH`, `--ref TAG` | 別の場所にインストール、または特定のバージョンを指定 |

段階的ガイド、アップデート、バックアップ： **[docs/getting-started.md](docs/getting-started.md)**。

## 最初のステップ

1. **AIプロバイダーを追加** — 設定 → AI → *AIプロバイダー*：APIキーを貼り付けるか、無料プロバイダーを追加。
2. **月次制限を設定** — 設定 → *コスト*：制限と「制限に達したら停止」をオン。
3. **こんにちは** — チャットを開く。molokoにあなたについて少し話すと、会話中に学習します。
4. **ロールを選択** — チャットのモデル横から：友人、メンター、教師、コーチ、レビュアー。
5. **オプション** — molokoに最初に書き込ませる（設定 → 通知）、Telegramを接続、IDEを接続（統合 → IDE）。

## エディターでのmoloko

**統合 → IDE** でトークンを作成し、以下を実行：

```bash
claude mcp add moloko --scope user \
  -e MOLOKO_URL=https://moloko.<your-tailnet>.ts.net -e MOLOKO_TOKEN=mlk_... \
  -- uv run --script ~/moloko/apps/mcp/moloko_mcp.py
```

あなたのコーディングエージェントは、あなたが誰かを読み、メモリと過去の作業を検索し、決定を保存し、長いタスクをmolokoのエージェントに渡すことができるようになります。詳細は： [apps/mcp/README.md](apps/mcp/README.md)。

## ドキュメント

| | |
|---|---|
| 📖 [ドキュメントインデックス](docs/README.md) | すべての場所 |
| 🚀 [はじめに](docs/getting-started.md) | インストール、最初のステップ、アップデート、バックアップ |
| ✨ [機能](docs/features.md) | 各機能の詳細と使い方 |
| 🏗️ [アーキテクチャ](docs/architecture.md) | 各部分の連携方法 |
| 🔒 [セキュリティ](docs/security.md) | データとマシンを保護する仕組み |
| 🔌 [API](docs/api.md) | すべてのエンドポイント |
| 🗺️ [ロードマップ](docs/roadmap.md) | 完了済みと今後の予定 |
| 🧭 [意思決定](docs/decisions.md) | なぜそうなっているか |

## 開発

Docker、Node.js 22、 [uv](https://docs.astral.sh/uv/) が必要です。

```bash
npm ci
infrastructure/scripts/init-env.sh
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres redis
cd apps/api && cp .env.example .env   # put POSTGRES_PASSWORD from ../../.env into it
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-owner --username dev
uv run uvicorn app.main:create_app --factory --reload --port 8000
# 別のターミナルで、リポジトリのルートから:
API_PROXY_TARGET=http://127.0.0.1:8000 npm run dev:web
```

アプリは http://localhost:3000、APIドキュメントは http://localhost:8000/api/docs に開きます。
すべてのチェック（CIが実行するもの）：`infrastructure/scripts/check.sh`。

<details>
<summary><b>リポジトリの構成</b></summary>

| パス | 内容 |
|---|---|
| `apps/api/` | FastAPIバックエンド: ルーター → サービス → リポジトリ → モデル; Alembicマイグレーション; テスト |
| `apps/web/` | Next.jsアプリ (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl (en, ru) |
| `apps/stt/` | ローカル音声認識サービス (faster-whisper) |
| `apps/mcp/` | MCPサーバーとClaude Codeフック (IDE用) |
| `apps/mac-island/` | オプションの macOS「ダイナミックアイランド」コンパニオン |
| `packages/shared-types/` | APIから生成されたTypeScript型 |
| `infrastructure/` | Dockerfile, Caddy, スクリプト (インストール, デプロイ, バックアップ, チェック) |
| `docs/` | ドキュメント |

</details>

## 貢献

問題やプルリクエストは歓迎します — [CONTRIBUTING.md](CONTRIBUTING.md) から始めてください。セキュリティ問題は [SECURITY.md](SECURITY.md) で個別に報告してください。コーディングエージェント向けのメモ: [CLAUDE.md](CLAUDE.md)。

## サポート

- 📖 **ドキュメント:** [docs/README.md](docs/README.md) — 完全なドキュメントインデックス
- 🐛 **バグとアイデア:** [問題を開く](https://github.com/mmeirbek/moloko/issues)
- 🔒 **セキュリティ:** [SECURITY.md](SECURITY.md) で個別に報告
- 💬 **議論:** [GitHub Discussions](https://github.com/mmeirbek/moloko/discussions)

## ライセンス

[Apache License 2.0](LICENSE)。moloko名とピクセルカウロゴはこのプロジェクトを識別します。別の製品には使用しないでください。第三者通知: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。