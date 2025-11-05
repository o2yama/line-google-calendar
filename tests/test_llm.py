import sys
from types import SimpleNamespace

import pytest


class _DummySSMClient:
    def get_parameter(self, Name: str, WithDecryption: bool = True):  # noqa: N802
        return {"Parameter": {"Value": f"resolved:{Name}"}}


class _DummyBoto3Module(SimpleNamespace):
    def client(self, service_name: str, region_name: str | None = None):  # type: ignore[override]
        if service_name != "ssm":
            raise ValueError(service_name)
        return _DummySSMClient()


sys.modules.setdefault("boto3", _DummyBoto3Module())


class _DummyResponse:
    def __init__(self):
        self._json = {"choices": [{"message": {"content": "{}"}}]}

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, object]:
        return self._json


class _DummyAsyncClient:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):  # noqa: ANN001
        return None

    async def post(self, *args, **kwargs):
        return _DummyResponse()


sys.modules.setdefault("httpx", SimpleNamespace(AsyncClient=_DummyAsyncClient))

from app.config import get_settings
from app.llm import LLMClient


@pytest.fixture(autouse=True)
def configure_env(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://example.com")
    monkeypatch.setenv("LINE_CHANNEL_SECRET", "dummy")
    monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "dummy")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "dummy")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "dummy")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "https://example.com/oauth/callback")
    monkeypatch.setenv("GOOGLE_CALENDAR_ID", "primary")
    monkeypatch.setenv("LLM_API_BASE", "https://example-llm.com")
    monkeypatch.setenv("LLM_API_KEY", "dummy")
    monkeypatch.setenv("LLM_MODEL", "unit-test-model")
    monkeypatch.setenv("DYNAMODB_TABLE_NAME", "test-table")
    monkeypatch.setenv("AWS_REGION", "ap-northeast-1")
    monkeypatch.setenv("AUTH_SESSION_TTL", "900")
    monkeypatch.setenv("DEPLOYMENT_STAGE", "test")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_prompt_contains_messages():
    client = LLMClient()
    payload = client.build_prompt([
        {"role": "user", "message": "明日の午前10時にミーティング"},
        {"role": "assistant", "message": "了解しました"},
    ])
    messages = payload["messages"]
    assert messages[0]["role"] == "system"
    assert "明日の午前10時" in messages[1]["content"]
    assert "スキーマ" in messages[1]["content"]
