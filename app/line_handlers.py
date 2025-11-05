"""Business logic for LINE webhook events."""
from __future__ import annotations

import secrets
from typing import Dict, List

from linebot import LineBotApi
from linebot.models import (
    FollowEvent,
    MessageEvent,
    TextMessage,
    TextSendMessage,
    QuickReply,
    QuickReplyButton,
    MessageAction,
)

from .google_calendar import GoogleCalendarClient
from .llm import LLMClient
from .storage import DynamoStorage, PendingSchedule


class LineEventProcessor:
    """Process LINE webhook events."""

    def __init__(
        self,
        line_bot_api: LineBotApi,
        storage: DynamoStorage,
        llm_client: LLMClient,
        calendar_client: GoogleCalendarClient,
        public_base_url: str,
    ) -> None:
        self._api = line_bot_api
        self._storage = storage
        self._llm = llm_client
        self._calendar = calendar_client
        self._public_base_url = public_base_url.rstrip("/")

    def handle_follow(self, event: FollowEvent) -> None:
        user_id = event.source.user_id
        auth_link = self._issue_auth_link(user_id)
        message = TextSendMessage(
            text=(
                "はじめまして！Googleカレンダーと連携するには以下のURLから認証してください。\n"
                f"{auth_link}"
            )
        )
        self._api.reply_message(event.reply_token, message)

    def handle_text_message(self, event: MessageEvent) -> None:
        if not isinstance(event.message, TextMessage):
            return
        user_id = event.source.user_id
        text = event.message.text.strip()
        self._storage.save_message(user_id, "user", text)

        if text == "OK":
            self._handle_ok(user_id, event.reply_token)
            return
        if text == "入力し直す":
            self._storage.clear_pending_schedule(user_id)
            self._api.reply_message(
                event.reply_token,
                TextSendMessage(text="了解です。新しい予定を送ってください。"),
            )
            return
        if text == "キャンセル":
            self._storage.clear_pending_schedule(user_id)
            self._api.reply_message(event.reply_token, TextSendMessage(text="予定の登録をキャンセルしました。"))
            return

        credentials = self._storage.get_google_credentials(user_id)
        if not credentials:
            auth_link = self._issue_auth_link(user_id)
            self._api.reply_message(
                event.reply_token,
                TextSendMessage(text=f"まずはGoogle認証を完了してください。\n{auth_link}"),
            )
            return

        self._process_schedule(user_id, text, event.reply_token)

    def _issue_auth_link(self, user_id: str) -> str:
        state = secrets.token_urlsafe(24)
        self._storage.save_auth_state(state, user_id)
        return f"{self._public_base_url}/oauth/start?state={state}"

    def _handle_ok(self, user_id: str, reply_token: str) -> None:
        pending = self._storage.get_pending_schedule(user_id)
        if not pending:
            self._api.reply_message(reply_token, TextSendMessage(text="登録待ちの予定はありません。"))
            return
        credentials_dict = self._storage.get_google_credentials(user_id)
        if not credentials_dict:
            auth_link = self._issue_auth_link(user_id)
            self._api.reply_message(
                reply_token,
                TextSendMessage(text=f"Google認証が見つかりません。再度認証してください。\n{auth_link}"),
            )
            return
        credentials = self._calendar.build_credentials(credentials_dict)
        event_body = self._calendar.to_event(pending.to_item())
        created = self._calendar.create_event(credentials, event_body)
        self._storage.clear_pending_schedule(user_id)
        self._api.reply_message(
            reply_token,
            TextSendMessage(text=f"予定を登録しました: {created.get('htmlLink', 'カレンダーを確認してください')}"),
        )
        self._storage.save_message(
            user_id,
            "assistant",
            f"予定を登録しました: {created.get('htmlLink', 'カレンダーを確認してください')}",
        )

    def _process_schedule(self, user_id: str, text: str, reply_token: str) -> None:
        history_items = self._storage.list_recent_messages(user_id)
        history: List[Dict[str, str]] = list(
            reversed(
                [
                    {"role": item.get("role", "user"), "message": item.get("message", "")}
                    for item in history_items
                ]
            )
        )
        try:
            schedule = self._llm.extract_schedule_sync(history)
        except Exception as exc:  # noqa: BLE001
            self._api.reply_message(
                reply_token,
                TextSendMessage(text="予定の解析に失敗しました。少し待ってからもう一度試してください。"),
            )
            self._storage.save_message(
                user_id,
                "assistant",
                f"LLM解析に失敗: {exc}",
            )
            return
        pending = PendingSchedule(
            title=schedule["title"],
            description=schedule.get("description", ""),
            start=schedule["start"],
            end=schedule["end"],
            timezone=schedule.get("timezone", "Asia/Tokyo"),
            location=schedule.get("location"),
            llm_raw_response=schedule,
        )
        self._storage.save_pending_schedule(user_id, pending)
        quick_reply = QuickReply(
            items=[
                QuickReplyButton(action=MessageAction(label="OK", text="OK")),
                QuickReplyButton(action=MessageAction(label="入力し直す", text="入力し直す")),
                QuickReplyButton(action=MessageAction(label="キャンセル", text="キャンセル")),
            ]
        )
        confirmation = (
            "以下の内容で登録します。問題なければOKを押してください。\n"
            f"タイトル: {pending.title}\n"
            f"開始: {pending.start}\n"
            f"終了: {pending.end}\n"
            f"場所: {pending.location or '未設定'}"
        )
        self._api.reply_message(
            reply_token,
            TextSendMessage(text=confirmation, quick_reply=quick_reply),
        )
        self._storage.save_message(user_id, "assistant", confirmation)
