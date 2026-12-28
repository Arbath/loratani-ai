import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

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


# Dengan cadangan, provider utama tidak ditunggu lama: yang bertanya menunggu di depan layar.
UTAMA_MAKS_DETIK = 25
# Venice menambah prompt-nya sendiri, dan berpikir panjang membuat jawabannya lama.
VENICE = {"venice_parameters": {"include_venice_system_prompt": False, "disable_thinking": True}}


def build_llms(settings: Settings) -> list[ChatOpenAI]:
    """Provider AI menurut urutan dicoba."""

    def llm(url: str, key: SecretStr, model: str, timeout: float, max_retries: int) -> ChatOpenAI:
        return ChatOpenAI(
            base_url=url,
            api_key=key,
            model=model,
            temperature=settings.ai_temperature,
            timeout=timeout,
            max_retries=max_retries,
            extra_body=VENICE if "venice.ai" in url else None,
        )

    utama = (settings.ai_base_url, settings.ai_api_key, settings.ai_model)
    batas, key = settings.ai_timeout_seconds, settings.ai_fallback_api_key
    if not key.get_secret_value().strip():
        return [llm(*utama, batas, 2)]
    return [
        llm(*utama, min(batas, UTAMA_MAKS_DETIK), 0),
        llm(settings.ai_fallback_base_url, key, settings.ai_fallback_model, batas, 1),
    ]


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    async with httpx.AsyncClient(timeout=30) as http_client:
        app.state.recommendation_service = RecommendationService(
            build_llms(settings),
            LorataniClient(http_client, settings),
            context_providers=load_context_providers(settings),
        )
        yield


def create_app() -> FastAPI:
    app = FastAPI(title="Loratani AI Service", lifespan=lifespan)
    app.include_router(recommendation.router)
    return app
