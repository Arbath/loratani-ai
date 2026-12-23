from typing import Protocol

from app.models.condition import Condition


class ContextProvider(Protocol):
    """Sumber konteks tambahan untuk prompt (RAG, cuaca, data zona, dll)."""

    async def get_context(self, condition: Condition) -> str: ...
