"""LLM client for schedule extraction."""
from __future__ import annotations

import asyncio
import json
from typing import Dict, List

import httpx

from .config import get_settings

_SYSTEM_PROMPT = """あなたはGoogleカレンダーに登録する予定情報を抽出するアシスタントです。\n"""

_USER_INSTRUCTION = """以下の会話履歴から、Googleカレンダーに登録する予定をJSONで出力してください。\n\n"""

_OUTPUT_FORMAT = {
    "title": "予定のタイトル",
    "description": "詳細",
    "start": "開始時刻（ISO 8601。タイムゾーン付き）",
    "end": "終了時刻（ISO 8601。タイムゾーン付き）",
    "timezone": "タイムゾーン（例: Asia/Tokyo）",
    "location": "場所（不明ならnull）",
}


class LLMClient:
    """Simple REST client to call the configured LLM endpoint."""

    def __init__(self) -> None:
        settings = get_settings()
        self._api_base = str(settings.llm_api_base)
        self._api_key = settings.llm_api_key
        self._model = settings.llm_model
        self._headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def build_prompt(self, messages: List[Dict[str, str]]) -> Dict[str, List[Dict[str, str]]]:
        chat_messages = [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {
                "role": "user",
                "content": _USER_INSTRUCTION
                + "会話履歴:\n"
                + "\n".join(f"{m['role']}: {m['message']}" for m in messages)
                + "\n\n出力はJSONのみ。スキーマ:" + json.dumps(_OUTPUT_FORMAT, ensure_ascii=False),
            },
        ]
        return {"model": self._model, "messages": chat_messages}

    async def extract_schedule(self, messages: List[Dict[str, str]]) -> Dict[str, str]:
        payload = self.build_prompt(messages)
        async with httpx.AsyncClient(base_url=self._api_base, headers=self._headers, timeout=30.0) as client:
            response = await client.post("/v1/chat/completions", json=payload)
            response.raise_for_status()
            data = response.json()
        content = data["choices"][0]["message"]["content"].strip()
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"LLM returned non-JSON response: {content}") from exc

    def extract_schedule_sync(self, messages: List[Dict[str, str]]) -> Dict[str, str]:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            future = asyncio.run_coroutine_threadsafe(self.extract_schedule(messages), loop)
            return future.result()
        return asyncio.run(self.extract_schedule(messages))
