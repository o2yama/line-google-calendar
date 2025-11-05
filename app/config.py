"""Configuration management without external dependencies."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from typing import List

import boto3


@dataclass
class Settings:
    """Application settings loaded from environment variables."""

    app_name: str = "line-google-calendar"
    deployment_stage: str = "dev"
    public_base_url: str = ""
    line_channel_secret: str = ""
    line_channel_access_token: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = ""
    google_scopes: List[str] = field(default_factory=list)
    google_calendar_id: str = "primary"
    llm_api_key: str = ""
    llm_api_base: str = ""
    llm_model: str = "gpt-4o-mini"
    dynamodb_table_name: str = ""
    dynamodb_region: str = "ap-northeast-1"
    auth_session_ttl_seconds: int = 900


def _resolve_value(key: str, default: str | None = None, *, required: bool = True) -> str:
    value = os.getenv(key, default or "")
    if not value and required:
        raise RuntimeError(f"Environment variable {key} is required")
    if value.startswith("ssm://"):
        region = os.getenv("AWS_REGION", "ap-northeast-1")
        ssm = boto3.client("ssm", region_name=region)
        parameter = ssm.get_parameter(Name=value.replace("ssm://", "", 1), WithDecryption=True)
        value = parameter["Parameter"]["Value"]
    return value


def _parse_scopes(raw: str | None) -> List[str]:
    if not raw:
        return [
            "https://www.googleapis.com/auth/calendar.events",
            "https://www.googleapis.com/auth/calendar.readonly",
            "https://www.googleapis.com/auth/userinfo.email",
        ]
    return [scope.strip() for scope in raw.split(",") if scope.strip()]


@lru_cache()
def get_settings() -> Settings:
    deployment_stage = os.getenv("DEPLOYMENT_STAGE", "dev")
    dynamodb_region = os.getenv("AWS_REGION", "ap-northeast-1")
    settings = Settings(
        deployment_stage=deployment_stage,
        public_base_url=_resolve_value("PUBLIC_BASE_URL"),
        line_channel_secret=_resolve_value("LINE_CHANNEL_SECRET"),
        line_channel_access_token=_resolve_value("LINE_CHANNEL_ACCESS_TOKEN"),
        google_client_id=_resolve_value("GOOGLE_CLIENT_ID"),
        google_client_secret=_resolve_value("GOOGLE_CLIENT_SECRET"),
        google_redirect_uri=_resolve_value("GOOGLE_REDIRECT_URI"),
        google_scopes=_parse_scopes(os.getenv("GOOGLE_SCOPES")),
        google_calendar_id=_resolve_value("GOOGLE_CALENDAR_ID"),
        llm_api_key=_resolve_value("LLM_API_KEY"),
        llm_api_base=_resolve_value("LLM_API_BASE"),
        llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
        dynamodb_table_name=_resolve_value("DYNAMODB_TABLE_NAME"),
        dynamodb_region=dynamodb_region,
        auth_session_ttl_seconds=int(os.getenv("AUTH_SESSION_TTL", "900")),
    )
    return settings
