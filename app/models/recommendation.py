from uuid import UUID

from pydantic import BaseModel, Field


class Recommendation(BaseModel):
    title: str = Field(min_length=1, max_length=255, description="Judul singkat")
    description: str = Field(min_length=1, description="Tindakan dan alasannya")


class RecommendationList(BaseModel):
    recommendations: list[Recommendation] = Field(min_length=1, max_length=5)


class AcceptedResponse(BaseModel):
    status: str = "accepted"
    condition_id: UUID
