from pydantic import BaseModel, Field
from typing import List


class UploadResponse(BaseModel):
    filename: str
    stored_path: str
    embedding_dim: int


class RecommendationCard(BaseModel):
    rank: int
    id: str
    image_path: str
    outfit_image_paths: List[str]
    similarity_score: float = Field(ge=-1.0, le=1.0)
    ranking_score: float
    title: str
    subtitle: str
    aesthetic: str
    stylist_description: str
    style_tip: str
    occasion: str
    confidence_label: str
    confidence_percentage: int = Field(ge=0, le=100)
    palette_hint: str
    style_tags: List[str]
    fashion_mood: str
    outfit_category: str
    palette_type: str
    outfit_aesthetic: str
    formality_level: str
    weather_suitability: str
    outfit_cohesion_score: float = Field(ge=0.0, le=1.0)
    styling_rationale: str
    anchor_piece: str
    outfit_categories: List[str]


class CollageResponse(BaseModel):
    path: str
    width: int
    height: int
    layout: str
    items_used: int
    gap: int | None = None
    margin: int | None = None


class RecommendationResponse(BaseModel):
    uploaded_item: str
    recommendations: List[RecommendationCard]
    collage: CollageResponse | None = None


class RecommendationFromUploadRequest(BaseModel):
    stored_filename: str
    top_k: int = Field(default=5, ge=1, le=10)
