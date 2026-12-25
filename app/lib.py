import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from langchain_openai import ChatOpenAI

from app.config import Settings, get_settings
from app.routes import recommendation
from app.services.dosis import DosisProvider
from app.services.loratani import LorataniClient
from app.services.pedoman import PedomanProvider
from app.services.recommendation import RecommendationService


logger = logging.getLogger("uvicorn.error")


def load_context_providers(settings: Settings) -> list:
    """Urutan daftar = urutan di prompt. Data hilang/rusak tidak boleh mematikan service."""
    sumber = (
        (DosisProvider, settings.rag_dir / "dosis-padi-permentan-13-2022.json"),
        (PedomanProvider, settings.rag_dir / "rag-corpus-all.jsonl", settings.rag_max_chars),
    )
    providers = []
    for kelas, *argumen in sumber:
        try:
            providers.append(kelas(*argumen))
        except Exception:
            logger.exception("RAG: %s dilewati", kelas.__name__)
    return providers


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    llm = ChatOpenAI(
        base_url=settings.ai_base_url,
        api_key=settings.ai_api_key,
        model=settings.ai_model,
        temperature=settings.ai_temperature,
        timeout=settings.ai_timeout_seconds,
        max_retries=2,
    )
    async with httpx.AsyncClient(timeout=30) as http_client:
        app.state.recommendation_service = RecommendationService(
            llm,
            LorataniClient(http_client, settings),
            context_providers=load_context_providers(settings),
        )
        yield


def create_app() -> FastAPI:
    app = FastAPI(title="Loratani AI Service", lifespan=lifespan)
    app.include_router(recommendation.router)
    return app
