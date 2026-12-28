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


# Dengan cadangan, provider utama tidak ditunggu lama: sawah 3D menyerah sesudah 75 detik.
UTAMA_MAKS_DETIK = 40


def build_llms(settings: Settings) -> list[ChatOpenAI]:
    """Provider AI menurut urutan dicoba."""
    ada_cadangan = bool(settings.ai_fallback_api_key.get_secret_value().strip())
    batas = settings.ai_timeout_seconds
    llms = [
        ChatOpenAI(
            base_url=settings.ai_base_url,
            api_key=settings.ai_api_key,
            model=settings.ai_model,
            temperature=settings.ai_temperature,
            timeout=min(batas, UTAMA_MAKS_DETIK) if ada_cadangan else batas,
            max_retries=0 if ada_cadangan else 2,
        )
    ]
    if ada_cadangan:
        # Tanpa ini Venice menambah prompt-nya sendiri, dan model penalaran bisa menolak tool yang diwajibkan.
        venice = {"include_venice_system_prompt": False, "disable_thinking": True}
        llms.append(
            ChatOpenAI(
                base_url=settings.ai_fallback_base_url,
                api_key=settings.ai_fallback_api_key,
                model=settings.ai_fallback_model,
                temperature=settings.ai_temperature,
                timeout=batas,
                max_retries=1,
                extra_body={"venice_parameters": venice}
                if "venice.ai" in settings.ai_fallback_base_url
                else None,
            )
        )
    return llms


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
