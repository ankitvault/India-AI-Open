from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from app.config import Settings
from app.storage.database import connect, initialize_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.settings = Settings.from_environment()
    initialize_database(app.state.settings.database)
    yield


app = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan)


@app.get("/health")
def health(request: Request):
    with connect(request.app.state.settings.database) as db:
        db.execute("SELECT 1 FROM shipments LIMIT 1")
    return {"status": "ok"}
