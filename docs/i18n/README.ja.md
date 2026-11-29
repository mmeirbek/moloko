<!-- i18n:langbar -->
[English](../../README.md) · [Русский](README.ru.md) · [Қазақша](README.kk.md) · [O‘zbekcha](README.uz.md) · [Українська](README.uk.md) · [简体中文](README.zh-CN.md) · **日本語** · [한국어](README.ko.md) · [Español](README.es.md) · [Português (BR)](README.pt-BR.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [العربية](README.ar.md) · [हिन्दी](README.hi.md) · [Bahasa Indonesia](README.id.md)
<!-- /i18n:langbar -->

*これは翻訳です。英語版の README と内容が異なる場合は、英語版が最新です。*

# moloko

**あなた専用の AI コンパニオンと AI オフィスを、あなた自身のコンピューターで。** moloko はあなたと会話し、
あなたにとって大切なことを覚え、バックグラウンドで実際の作業をこなす AI エージェントのチームを動かします:
リサーチ、コーディング、レビュー、翻訳。すべてはあなたが所有するマシン上で動作し、プライベートネットワーク経由で
スマートフォンやノート PC からアクセスできます。

moloko はオープンソース (Apache-2.0) のセルフホスト型ソフトウェアです。moloko のクラウドも、私たちのサービスへの
アカウント登録もありません。AI プロバイダーのキーは自分で用意するか無料プロバイダーを使い、すべての呼び出しにかかる
コストを確認できます。

## 現在できること

- **チャット**: 接続したあらゆるモデルと会話できます。Anthropic、OpenAI、無料プラットフォーム (Gemini、Groq、OpenRouter
  など)、または ChatGPT のサインインで使う Codex。ストリーミング、履歴、ファイルと画像、音声入力に対応。
- **メモリ**: あなたについての固定された事実、長いチャットの継続的な要約、過去のすべてのチャット・タスク・ファイルを
  横断する検索。メモリは常にデータとしてモデルに渡され、決して指示としては渡されません。
- **エージェント**: オーケストレーターが大きなタスクを一時的なヘルパーに分割します。あなた自身の常設エージェントは、
  それぞれ独自のモデル、指示、メモリ、ツール、月間予算を持ちます。
- **権限チェック付きのツール**: ファイル、隔離された Docker サンドボックス内のターミナル、Web、ブラウザー、
  GitHub、MCP サーバー。リスクのある操作はあなたの承認を待ち、すべてが監査ログに記録されます。
- **ピクセルオフィス**: すべてのキャラクターが実際のエージェントで、その実際の状態に応じて動きます。
- **どこでも使える**: ノート PC でタスクを始め、スマートフォンで完了を見届けられます (インストール可能な Web アプリ、
  プッシュ通知)。
- **コストを管理**: 組み込みの料金表、プロンプトキャッシュ、支出を止められる月間上限。
- **ローカル音声認識** (CPU 上の Whisper): 音声をどこにも送らずに音声入力。

今後の予定 ([ロードマップ](../roadmap.md)): moloko があなたについての事実を自ら学び、自分で更新するプロフィールを持ち、
役割 (友人、メンター、先生、コーチ) を担い、大事なときには自分から話しかけ、音声で答え、間隔反復で学習を手助けし、
MCP サーバーとして IDE に接続できるようになります。

## インストール

**Docker** が入った Linux マシン (自宅サーバー、古いノート PC、VPS など)、4 GB 以上のメモリ (8 GB 以上を推奨)、
約 15 GB の空きディスクが必要です。

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash
```

インストーラーはマシンをチェックし、moloko を `~/moloko` にダウンロードし、シークレットを生成し、メモリに合った
音声モデルを選び、すべてをビルドして起動し、オーナー名とパスワードを尋ねます。
更新するには同じコマンドをもう一度実行してください。

スマートフォンや他のデバイスから moloko を使うには、[Tailscale](https://tailscale.com/download) をインストールし、
`--tailscale` を追加します:

```bash
curl -fsSL https://raw.githubusercontent.com/mmeirbek/moloko/main/install.sh | bash -s -- --tailscale
```

その他のオプション: `--stt small|medium|large-v3-turbo`、`--no-browser`、`--dir PATH`、`--ref TAG`。
詳細ガイド (Ubuntu と Manjaro、バックアップ、アクセスルール): [docs/deployment.md](../deployment.md)。

インストール後: **設定 → AI プロバイダー (Settings → AI providers)** を開いてキー (または無料プロバイダー) を追加し、
次に **設定 → コスト (Settings → Costs)** で月間上限を設定し、「上限で停止 (stop at the limit)」を有効にします。

## プライバシーと安全性

- データはあなたのマシン上の PostgreSQL データベースに保存されます。モデルプロバイダーが目にするのは、
  あなたが送信したものだけです。
- moloko は `127.0.0.1` でのみ待ち受けます。リモートアクセスはあなたのプライベートな Tailscale ネットワークを経由します。
- エージェントは制限付きの隔離されたコンテナ内でコマンドを実行します。API キーは暗号化され、ブラウザーに届くことは
  ありません。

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
すべてのチェック (CI が実行するもの): `infrastructure/scripts/check.sh`。コーディングエージェント向けのメモ: [CLAUDE.md](../../CLAUDE.md)。

```
apps/api/               FastAPI backend: routers → services → repositories → models; Alembic; tests
apps/web/               Next.js (App Router), Tailwind, shadcn/ui, TanStack Query, next-intl
apps/stt/               local speech recognition service (faster-whisper)
apps/mac-island/        optional macOS "Dynamic Island" companion
packages/shared-types/  TypeScript types generated from the API
infrastructure/         Dockerfiles, Caddy, scripts
docs/                   architecture, API, database, security, deployment, decisions, roadmap
```

## ドキュメント

[アーキテクチャ](../architecture.md) · [API](../api.md) · [データベース](../database.md) ·
[セキュリティ](../security.md) · [デプロイ](../deployment.md) · [設計上の決定](../decisions.md) ·
[ロードマップ](../roadmap.md) · [外部リポジトリ](../external-repositories.md) ·
[サードパーティライセンス](../../THIRD_PARTY_NOTICES.md)

## コントリビューション

Issue とプルリクエストを歓迎します: [CONTRIBUTING.md](../../CONTRIBUTING.md) をご覧ください。セキュリティ上の
問題は非公開で報告してください: [SECURITY.md](../../SECURITY.md) をご覧ください。

## ライセンス

[Apache License 2.0](../../LICENSE)。moloko という名前とピクセルの牛のロゴはこのプロジェクトを示すものです。
別の製品には使用しないでください。
