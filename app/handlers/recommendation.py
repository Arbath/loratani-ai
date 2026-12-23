from fastapi import BackgroundTasks, Request

from app.models.condition import Condition
from app.models.recommendation import AcceptedResponse


async def create_recommendation(
    condition: Condition, request: Request, background_tasks: BackgroundTasks
) -> AcceptedResponse:
    service = request.app.state.recommendation_service
    background_tasks.add_task(service.process, condition)
    return AcceptedResponse(condition_id=condition.id)
