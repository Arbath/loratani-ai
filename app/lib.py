from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from langchain_openai import ChatOpenAI

from app.config import get_settings
from app.routes import recommendation
from app.services.loratani import LorataniClient
from app.services.recommendation import RecommendationService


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
            context_providers=[],  # daftarkan RAG dll di sini
        )
        yield


def create_app() -> FastAPI:
    app = FastAPI(title="Loratani AI Service", lifespan=lifespan)
    app.include_router(recommendation.router)
    return app
