import logging
from collections.abc import Sequence

from langchain_core.language_models import BaseChatModel

from app.domain.context_provider import ContextProvider
from app.models.condition import Condition
from app.models.recommendation import RecommendationList
from app.services.loratani import LorataniClient
from app.services.prompt import build_messages

logger = logging.getLogger("uvicorn.error")


class RecommendationService:
    def __init__(
        self,
        llms: Sequence[BaseChatModel],
        loratani: LorataniClient,
        context_providers: Sequence[ContextProvider] = (),
    ):
        self.llms = [
            llm.with_structured_output(RecommendationList, method="function_calling")
            for llm in llms
        ]
        self.loratani = loratani
        self.context_providers = context_providers

    async def generate(self, condition: Condition) -> RecommendationList:
        parts = []
        for provider in self.context_providers:
            try:
                parts.append(await provider.get_context(condition))
            except Exception:
                logger.exception(
                    "%s dilewati untuk condition %s", type(provider).__name__, condition.id
                )
        context = "\n\n".join(part for part in parts if part)
        messages = build_messages(condition, context)
        for nomor, llm in enumerate(self.llms, start=1):
            try:
                result = await llm.ainvoke(messages)
                if result is None:
                    raise ValueError("Provider AI tidak mengembalikan rekomendasi")
                return result
            except Exception as galat:
                if nomor == len(self.llms):
                    raise
                logger.warning("Provider AI %d gagal (%s), pindah ke cadangan", nomor, type(galat).__name__)

    async def process(self, condition: Condition) -> None:
        """Dijalankan di background: generate lalu simpan ke Loratani."""
        try:
            result = await self.generate(condition)
            for item in result.recommendations:
                await self.loratani.save_recommendation(condition.id, item)
        except Exception:
            logger.exception("Gagal memproses condition %s", condition.id)
