"""The JSON API the dashboard talks to."""

from typing import Literal

from fastapi import FastAPI

from paisa_pilot.api import bills, chat, health, insights, ious, loans, payees, preferences, uploads
from paisa_pilot.config import get_mode

Mode = Literal["real", "demo"]


def create_app(mode: Mode | None = None) -> FastAPI:
    app = FastAPI(title="Paisa Pilot")
    app.state.mode = mode or get_mode()
    app.add_middleware(uploads.UploadSizeLimit)
    app.include_router(health.router)
    app.include_router(preferences.router)
    app.include_router(uploads.router)
    app.include_router(insights.router)
    app.include_router(payees.router)
    app.include_router(loans.router)
    app.include_router(ious.router)
    app.include_router(bills.router)
    app.include_router(chat.router)
    return app


app = create_app()
