from uuid import UUID

import httpx

from app.config import Settings
from app.models.recommendation import Recommendation


class LorataniClient:
    def __init__(self, http_client: httpx.AsyncClient, settings: Settings):
        self.http_client = http_client
        self.base_url = settings.loratani_base_url.rstrip("/")
        self.api_key = settings.loratani_service_api_key

    async def save_recommendation(
        self, condition_id: UUID, recommendation: Recommendation
    ) -> None:
        response = await self.http_client.post(
            f"{self.base_url}/conditions/{condition_id}/recommendations",
            headers={"X-Service-Api-Key": self.api_key.get_secret_value()},
            json=recommendation.model_dump(),
        )
        response.raise_for_status()
