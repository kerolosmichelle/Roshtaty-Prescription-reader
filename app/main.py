"""FastAPI app: باك اند واحد، صفحة واحدة، وقاعدة SQLite (القسم 12).

    uvicorn app.main:app --reload --port 8000

مفيش Docker ولا خدمة تانية. لو مفيش أي مفتاح، النظام بيشتغل بالـ mock providers.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import BASE_DIR, load_settings
from app.core.cache import Cache
from app.core.examples import ExampleStore
from app.core.validate import MedicineDB
from app.providers import build_providers
from app.routes import corrections, health, read

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("roshtaty")

WEB_DIR = BASE_DIR / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = load_settings()
    app.state.settings = settings

    providers = build_providers(settings)
    app.state.providers = providers
    if not providers:
        logger.warning(
            "مفيش provider جاهز: ضيف مفتاح في .env أو خلي MOCK_MODE=auto. السيرفر شغال برضه."
        )
    elif all(provider.name.startswith("mock") for provider in providers):
        logger.warning(
            "شغال بالـ mock providers (MOCK_MODE=%s, MOCK_VARIANT=%s): مفيش استدعاء API ولا شبكة.",
            settings.mock_mode,
            settings.mock_variant,
        )

    try:
        app.state.db = MedicineDB(settings.meds_db_path)
        logger.info("medicine database: %s products", app.state.db.size)
    except FileNotFoundError as exc:
        app.state.db = None
        logger.error("%s", exc)

    app.state.store = ExampleStore(settings.examples_dir)
    app.state.cache = Cache(settings.cache_dir, enabled=True)
    settings.sessions_dir.mkdir(parents=True, exist_ok=True)

    yield


app = FastAPI(title="Roshtaty v2", version="0.1.0", lifespan=lifespan)

app.include_router(read.router)
app.include_router(corrections.router)
app.include_router(health.router)

if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(Path(WEB_DIR) / "index.html")
