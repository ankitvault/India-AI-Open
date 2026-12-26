import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, Response

from fastapi.middleware.cors import CORSMiddleware

from app.api.desk import poll, remind, retry_opt_outs, router as desk, schedule
from app.tms import TMS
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
        state = app.state
        state.stopping = False
        state.sync = "Starting"
        key = os.getenv("TMS_API_KEY")
        state.live = TMS(http, key, state.settings.database) if key else None
        jobs = [asyncio.create_task(schedule(state, remind, state.settings.database, 15))]
        jobs.append(asyncio.create_task(schedule(state, retry_opt_outs, state, 300)))
        if state.live:
            jobs.append(asyncio.create_task(schedule(state, poll, state, 300)))
        try:
            yield
        finally:
            state.stopping = True
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)


def create_app():
    application = FastAPI(title="Dellivery NDR Rescue", lifespan=lifespan)
    origins = os.getenv("FRONTEND_ORIGIN", "https://india-ai-open-rho.vercel.app")
    application.add_middleware(CORSMiddleware, allow_origins=origins.split(","),
                               allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])
    application.include_router(desk)
    # Serve the same client on Render when the static host is unavailable.
    web = Path(__file__).resolve().parents[2] / "web"

    @application.get("/desk", include_in_schema=False)
    def dashboard():
        return FileResponse(web / "index.html")

    @application.get("/app.js", include_in_schema=False)
    def script():
        return FileResponse(web / "app.js", media_type="text/javascript")

    @application.get("/style.css", include_in_schema=False)
    def stylesheet():
        return FileResponse(web / "style.css", media_type="text/css")

    @application.get("/config.js", include_in_schema=False)
    def config():
        return Response("window.API_URL = location.origin", media_type="text/javascript")

    if Settings.from_environment().eval_enabled:
        application.include_router(router)
    application.add_api_route("/", health, methods=["GET", "HEAD"], include_in_schema=False)
    application.add_api_route("/health", health, methods=["GET"])
    return application


def health(request: Request):
    with connect(request.app.state.settings.database) as db:
        db.execute("SELECT 1 FROM shipments LIMIT 1")
    return {"status": "ok"}


app = create_app()
