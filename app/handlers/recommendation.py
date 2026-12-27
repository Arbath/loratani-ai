import logging

from fastapi import BackgroundTasks, HTTPException, Request, status

from app.models.condition import Condition
from app.models.recommendation import AcceptedResponse, RecommendationList

logger = logging.getLogger("uvicorn.error")


async def create_recommendation(
    condition: Condition, request: Request, background_tasks: BackgroundTasks
) -> AcceptedResponse:
    service = request.app.state.recommendation_service
    background_tasks.add_task(service.process, condition)
    return AcceptedResponse(condition_id=condition.id)


async def preview_recommendation(condition: Condition, request: Request) -> RecommendationList:
    """Jawaban langsung untuk sawah 3D. Kondisinya simulasi, jadi tidak disimpan ke Loratani."""
    try:
        return await request.app.state.recommendation_service.generate(condition)
    except Exception:
        logger.exception("Gagal membuat saran simulasi")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "AI belum bisa menjawab") from None
