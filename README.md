# line-google-calendar

自然言語でテキスト入力でGoogle Calendarに予定を登録できるLINE Bot。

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

