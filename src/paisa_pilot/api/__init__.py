"""The JSON API the dashboard talks to."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI

from paisa_pilot.api import (
    bills,
    chat,
    health,
    insights,
    ious,
    loans,
    memory,
    meta,
    payees,
    preferences,
    transactions,
    uploads,
)
from paisa_pilot.config import get_mode
from paisa_pilot.tracing import flush_tracer

Mode = Literal["real", "demo"]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield

    flush_tracer()


def create_app(mode: Mode | None = None) -> FastAPI:
    app = FastAPI(title="Paisa Pilot", lifespan=lifespan)
    app.state.mode = mode or get_mode()
    app.add_middleware(uploads.UploadSizeLimit)
    app.include_router(health.router)
    app.include_router(preferences.router)
    app.include_router(uploads.router)
    app.include_router(insights.router)
    app.include_router(payees.router)
    app.include_router(loans.router)
    app.include_router(ious.router)
    app.include_router(transactions.router)
    app.include_router(meta.router)
    app.include_router(bills.router)
    app.include_router(chat.router)
    app.include_router(memory.router)
    return app


app = create_app()
