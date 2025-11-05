"""DynamoDB storage helpers for the LINE Google Calendar bot."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import boto3
from boto3.dynamodb.conditions import Key

from .config import get_settings


@dataclass
class PendingSchedule:
    """Represents a pending schedule awaiting user confirmation."""

    title: str
    description: str
    start: str
    end: str
    timezone: str
    location: Optional[str]
    llm_raw_response: Dict[str, Any]

    def to_item(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "description": self.description,
            "start": self.start,
            "end": self.end,
            "timezone": self.timezone,
            "location": self.location,
            "llm_raw_response": self.llm_raw_response,
        }

    @classmethod
    def from_item(cls, item: Dict[str, Any]) -> "PendingSchedule":
        return cls(
            title=item["title"],
            description=item.get("description", ""),
            start=item["start"],
            end=item["end"],
            timezone=item.get("timezone", "Asia/Tokyo"),
            location=item.get("location"),
            llm_raw_response=item.get("llm_raw_response", {}),
        )


def _now_ts() -> int:
    return int(time.time())


def _utc_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


class DynamoStorage:
    """Wrapper around DynamoDB table access."""

    def __init__(self) -> None:
        settings = get_settings()
        self._table = boto3.resource("dynamodb", region_name=settings.dynamodb_region).Table(
            settings.dynamodb_table_name
        )
        self._auth_ttl = settings.auth_session_ttl_seconds

    @staticmethod
    def _user_pk(user_id: str) -> str:
        return f"USER#{user_id}"

    def save_message(self, user_id: str, role: str, message: str) -> None:
        ts = datetime.now(timezone.utc)
        self._table.put_item(
            Item={
                "pk": self._user_pk(user_id),
                "sk": f"CHAT#{_utc_iso(ts)}",
                "role": role,
                "message": message,
                "created_at": ts.isoformat(),
            }
        )

    def save_google_credentials(self, user_id: str, credentials_json: str) -> None:
        self._table.put_item(
            Item={
                "pk": self._user_pk(user_id),
                "sk": "PROFILE",
                "credentials": json.loads(credentials_json),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    def get_google_credentials(self, user_id: str) -> Optional[Dict[str, Any]]:
        resp = self._table.get_item(Key={"pk": self._user_pk(user_id), "sk": "PROFILE"})
        item = resp.get("Item")
        if item:
            return item.get("credentials")
        return None

    def save_pending_schedule(self, user_id: str, schedule: PendingSchedule) -> None:
        self._table.put_item(
            Item={
                "pk": self._user_pk(user_id),
                "sk": "PENDING",
                "schedule": schedule.to_item(),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    def get_pending_schedule(self, user_id: str) -> Optional[PendingSchedule]:
        resp = self._table.get_item(Key={"pk": self._user_pk(user_id), "sk": "PENDING"})
        item = resp.get("Item")
        if item:
            return PendingSchedule.from_item(item["schedule"])
        return None

    def clear_pending_schedule(self, user_id: str) -> None:
        self._table.delete_item(Key={"pk": self._user_pk(user_id), "sk": "PENDING"})

    def save_auth_state(self, state: str, user_id: str) -> None:
        self._table.put_item(
            Item={
                "pk": "STATE",
                "sk": state,
                "user_id": user_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "expires_at": _now_ts() + self._auth_ttl,
            }
        )

    def consume_auth_state(self, state: str) -> Optional[str]:
        resp = self._table.get_item(Key={"pk": "STATE", "sk": state})
        item = resp.get("Item")
        if not item:
            return None
        self._table.delete_item(Key={"pk": "STATE", "sk": state})
        if item.get("expires_at", 0) < _now_ts():
            return None
        return item.get("user_id")

    def list_recent_messages(self, user_id: str, limit: int = 20) -> list[Dict[str, Any]]:
        resp = self._table.query(
            KeyConditionExpression=Key("pk").eq(self._user_pk(user_id))
            & Key("sk").begins_with("CHAT#"),
            ScanIndexForward=False,
            Limit=limit,
        )
        return resp.get("Items", [])
