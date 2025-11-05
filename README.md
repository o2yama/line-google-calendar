# line-google-calendar

自然言語でテキスト入力でGoogle Calendarに予定を登録できるLINE Bot。

## 全体アーキテクチャ

- **アプリケーション**: FastAPI + LINE Messaging API SDK をAWS Lambdaで動作させる。
- **LLM**: 任意のOpenAI互換API（`LLM_API_BASE`と`LLM_API_KEY`で設定）。
- **データストア**: DynamoDB（Google認証情報、チャット履歴、OAuth stateを保存）。
- **Google連携**: OAuth2でユーザー毎に認証し、Google Calendar APIで予定登録。
- **インフラ**: AWS CDK（Python）でLambda / API Gateway / DynamoDBを構築。
- **デプロイ**: GitHub Actionsの`workflow_dispatch`からCDKを実行。

## セットアップ

### 1. 依存関係のインストール

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. 環境変数

`.env.example`をコピーして`.env`を作成し、各種キーを設定する。

```bash
cp .env.example .env
```

本番環境では`.env`に直接値を書かず、`ssm://parameter-name`の形式でSSM Parameter Store（SecureString）を参照する。Lambda起動時に自動で解決される。

必須項目:

- LINE Messaging API（チャネルシークレット、アクセストークン）
- Google OAuth クライアントID/シークレット
- Google Calendar ID（`primary`でも可）
- LLM API base / key / model
- DynamoDBテーブル名（CDKで自動作成される場合は`LineGoogleCalendar-<stage>`のスタック出力を確認）
- `PUBLIC_BASE_URL`（ローカル開発のみ。デプロイ後はCDKが自動で設定）

### 3. ローカル実行

ローカルでテストする場合はAWSリソースに接続できるようにAWS認証情報を設定し、以下で起動する。

```bash
uvicorn app.main:app --reload --port 8000
```

`/callback`にLINEのWebhookを設定し、`/oauth/start` / `/oauth/callback`が公開URLから到達できる必要がある。ローカルの場合はngrokなどのトンネルを利用する。

## 動作フロー

1. LINEで友達追加（FollowEvent）時にGoogle認証リンクを送信。
2. `/oauth/start` -> Google OAuth 画面 -> `/oauth/callback`で認証情報をDynamoDBに保存し、完了メッセージをLINEにPush。
3. ユーザーがテキストを送信するとLLMで予定情報を抽出し、候補をQuickReplyで提示。
4. ユーザーが「OK」を選択するとGoogle Calendarに予定登録。

## AWS CDKでのデプロイ

### 1. 事前準備

- AWSアカウント / IAMユーザー（CDKでCloudFormationを操作できる権限）
- `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`
- LINE / Google / LLM の認証情報をGitHub Secretsに登録

### 2. GitHub Actionsによるデプロイ

1. GitHubの`Settings > Secrets and variables > Actions`に以下を登録:
   - `AWS_ACCESS_KEY_ID`
   - `AWS_SECRET_ACCESS_KEY`
   - `LINE_CHANNEL_SECRET`
   - `LINE_CHANNEL_ACCESS_TOKEN`
   - `GOOGLE_CLIENT_ID`
   - `GOOGLE_CLIENT_SECRET`
   - `GOOGLE_CALENDAR_ID`
   - `LLM_API_BASE`
   - `LLM_API_KEY`
   - `LLM_MODEL`（任意。未設定ならワークフローで空文字のまま）
2. GitHubのActionsタブで`Deploy`ワークフローを選び、`Run workflow`から`stage`を指定して実行。
3. デプロイ完了後、出力された`ApiEndpoint`をLINEのWebhook URLに設定し、`/oauth/callback`をGoogle OAuthのリダイレクトURLとして登録する。

### 3. ローカルからのCDK実行

```bash
cd infra
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cdk bootstrap
cdk deploy LineGoogleCalendar-dev
```

`.env`に設定した値がLambda環境変数として渡される。

## テスト / モニタリング

- `/healthz`で簡易なヘルスチェックが可能。
- LambdaログはCloudWatch Logsに保存される（保持期間30日）。
- DynamoDBにチャット履歴と認証情報が保存されるため、個人情報の扱いに注意する。

## 注意事項

- Google OAuth の承認画面はプロジェクトでスコープを申請しておく。
- LLMのレスポンスがJSON形式でない場合は自動的にエラーメッセージを返信する。
- 認証リンクは15分で無効になる（`AUTH_SESSION_TTL`で調整可能）。

## 技術仕様
インフラはLambda, APIGateway, DynamoDBで構成。デプロイはCDK（Python）。
GitHub Actionsのdispatchでデプロイ。
FastAPIとline-bot-sdk。
必要なキーとか認証情報は.envにまとめる。本番ではSSMに登録。

## アプリ仕様
Googleの認証情報とチャット履歴をDynamoに保存。友達登録時にGoogle認証させて、Dynamoにlineのuser_idと紐づけて登録。

ユーザーは他人から送られてきたスケジュールや会話履歴を送信。
↓
Lambda内でLLM APIで内容を精査。Google Calendarに登録するスケジュール内容を生成して返信。
↓
ユーザーは「OK」「入力し直す」「キャンセル」の選択肢から選んでクリック。
↓
OKならDynamoの認証情報を使って、カレンダーにスケジュール登録。過去の予定も未来の予定も全て登録できてOK。

