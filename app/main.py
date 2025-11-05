"""FastAPI application entrypoint for the LINE Google Calendar bot."""
from __future__ import annotations

from typing import Dict

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from dotenv import load_dotenv
from google_auth_oauthlib.flow import Flow
from linebot import LineBotApi, WebhookHandler
from linebot.exceptions import InvalidSignatureError
from linebot.models import FollowEvent, MessageEvent, TextMessage, TextSendMessage
from mangum import Mangum

from .config import get_settings
from .google_calendar import GoogleCalendarClient
from .line_handlers import LineEventProcessor
from .llm import LLMClient
from .storage import DynamoStorage

load_dotenv()
settings = get_settings()
app = FastAPI(title=settings.app_name)

line_bot_api = LineBotApi(settings.line_channel_access_token)
webhook_handler = WebhookHandler(settings.line_channel_secret)
storage = DynamoStorage()
llm_client = LLMClient()
calendar_client = GoogleCalendarClient()
processor = LineEventProcessor(
    line_bot_api=line_bot_api,
    storage=storage,
    llm_client=llm_client,
    calendar_client=calendar_client,
    public_base_url=str(settings.public_base_url),
)


def _build_flow(state: str | None = None) -> Flow:
    client_config: Dict[str, Dict[str, str]] = {
        "web": {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    }
    flow = Flow.from_client_config(client_config, scopes=settings.google_scopes, state=state)
    flow.redirect_uri = str(settings.google_redirect_uri)
    return flow


@webhook_handler.add(FollowEvent)
def _(event: FollowEvent) -> None:
    processor.handle_follow(event)


@webhook_handler.add(MessageEvent, message=TextMessage)
def _(event: MessageEvent) -> None:
    processor.handle_text_message(event)


@app.get("/healthz")
async def healthz() -> Dict[str, str]:
    return {"status": "ok"}


@app.post("/callback")
async def callback(request: Request) -> JSONResponse:
    signature = request.headers.get("x-line-signature", "")
    body = (await request.body()).decode("utf-8")
    try:
        webhook_handler.handle(body, signature)
    except InvalidSignatureError as exc:
        raise HTTPException(status_code=400, detail="Invalid signature") from exc
    return JSONResponse({"status": "processed"})


@app.get("/oauth/start")
async def oauth_start(state: str) -> RedirectResponse:
    flow = _build_flow(state)
    authorization_url, _ = flow.authorization_url(
        access_type="offline",
        prompt="consent",
        include_granted_scopes="true",
    )
    return RedirectResponse(url=authorization_url)


@app.get("/oauth/callback")
async def oauth_callback(state: str, code: str) -> HTMLResponse:
    user_id = storage.consume_auth_state(state)
    if not user_id:
        raise HTTPException(status_code=400, detail="Invalid or expired state")
    flow = _build_flow(state)
    flow.fetch_token(code=code)
    credentials = flow.credentials
    storage.save_google_credentials(user_id, credentials.to_json())
    line_bot_api.push_message(user_id, TextSendMessage(text="Google認証が完了しました。予定を送ってください。"))
    return HTMLResponse(
        content="""
        <html>
            <body>
                <h1>認証が完了しました</h1>
                <p>LINEに戻って、予定を送信してください。</p>
            </body>
        </html>
        """,
        status_code=200,
    )


lambda_handler = Mangum(app)
