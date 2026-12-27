from fastapi import APIRouter, Depends

from app.handlers.recommendation import create_recommendation, preview_recommendation
from app.middleware.auth import require_service_key

router = APIRouter(dependencies=[Depends(require_service_key)])
router.add_api_route(
    "/recommendations", create_recommendation, methods=["POST"], status_code=202
)
router.add_api_route("/recommendations/simulasi", preview_recommendation, methods=["POST"])
