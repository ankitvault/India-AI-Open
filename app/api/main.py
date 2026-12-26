from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings
from app.storage.database import initialize_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = getattr(app.state, "settings", None)
    if settings is None:
        settings = Settings.from_environment()
        app.state.settings = settings
    initialize_database(settings)
    yield


app = FastAPI(title="Dellivery NDR Rescue Pilot", lifespan=lifespan)


@app.get("/health")
def health():
    settings = app.state.settings
    initialize_database(settings)
    return {"status": "ok", "environment": settings.app_env}
