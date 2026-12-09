from typing import Annotated

from fastapi import Depends, FastAPI, Response, status
from sqlalchemy import Engine

from paisa_pilot.db import database_is_up, get_engine

app = FastAPI(title="Paisa Pilot")

EngineDep = Annotated[Engine, Depends(get_engine)]


@app.get("/health")
def health(response: Response, engine: EngineDep) -> dict[str, str]:
    if database_is_up(engine):
        return {"status": "ok", "database": "up"}
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "degraded", "database": "down"}
