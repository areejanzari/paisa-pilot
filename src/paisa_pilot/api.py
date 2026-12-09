from fastapi import Depends, FastAPI, Response, status
from sqlalchemy import Engine

from paisa_pilot.db import get_engine, database_is_up

app = FastAPI(title="Paisa Pilot")

@app.get("/health")
def health(response: Response, engine: Engine = Depends(get_engine)) -> dict[str, str]:
    if database_is_up(engine):
        return {"status": "ok", "database": "up"}
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "degraded", "database": "down"}