from uuid import UUID

from pydantic import BaseModel, Field


class Recommendation(BaseModel):
    title: str = Field(min_length=1, max_length=255, description="Perintah singkat untuk petani")
    description: str = Field(min_length=1, description="Apa yang dikerjakan, kapan, dan alasannya; 2 sampai 4 kalimat pendek")


class RecommendationList(BaseModel):
    recommendations: list[Recommendation] = Field(min_length=1, max_length=5)


class AcceptedResponse(BaseModel):
    status: str = "accepted"
    condition_id: UUID
