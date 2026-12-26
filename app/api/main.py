from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request

from app.api.conversations import router
from app.config import Settings
from app.storage.database import connect, initialize_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.settings = Settings.from_environment()
    initialize_database(app.state.settings.database)
    app.state.sessions = {}
    with httpx.Client(timeout=10) as http:
        app.state.http = http
        yield


def create_app():
    application = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan)
    if Settings.from_environment().eval_enabled:
        application.include_router(router)
    application.add_api_route("/health", health, methods=["GET"])
    return application


def health(request: Request):
    with connect(request.app.state.settings.database) as db:
        db.execute("SELECT 1 FROM shipments LIMIT 1")
    return {"status": "ok"}


app = create_app()
