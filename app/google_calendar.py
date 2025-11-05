"""Google Calendar integration."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from .config import get_settings


class GoogleCalendarClient:
    """Client to create events in Google Calendar."""

    def __init__(self) -> None:
        settings = get_settings()
        self._calendar_id = settings.google_calendar_id

    def build_credentials(self, data: Dict[str, Any]) -> Credentials:
        return Credentials.from_authorized_user_info(data)

    def create_event(self, credentials: Credentials, event_body: Dict[str, Any]) -> Dict[str, Any]:
        service = build("calendar", "v3", credentials=credentials)
        return service.events().insert(calendarId=self._calendar_id, body=event_body).execute()

    @staticmethod
    def to_event(schedule: Dict[str, Any]) -> Dict[str, Any]:
        start = schedule["start"]
        end = schedule["end"]
        timezone = schedule.get("timezone", "Asia/Tokyo")
        description = schedule.get("description") or ""
        location = schedule.get("location")
        return {
            "summary": schedule["title"],
            "description": description,
            "start": {"dateTime": start, "timeZone": timezone},
            "end": {"dateTime": end, "timeZone": timezone},
            "location": location,
        }

    @staticmethod
    def normalize_datetime(value: str) -> str:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat()
