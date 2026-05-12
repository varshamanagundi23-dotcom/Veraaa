from __future__ import annotations

from pathlib import Path
from uuid import uuid4
from typing import Optional

from fastapi import APIRouter, File, HTTPException, UploadFile, Query

from ai_engine.clip_service import clip_service
from api.schemas import RecommendationFromUploadRequest, RecommendationResponse, UploadResponse
from backend.config import CATALOG_DIR, UPLOADS_DIR
from metadata.user_preferences import preference_manager
from recommendation.stylist import stylist_recommender


router = APIRouter()


def _validate_image_suffix(filename: str) -> str:
    suffix = Path(filename or "").suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png"}:
        raise HTTPException(status_code=400, detail="Only JPG/JPEG/PNG files are allowed.")
    return suffix


def _generate_recommendation_response(
    query_path: Path,
    uploaded_item: str,
    top_k: int,
    user_email: Optional[str] = None,
) -> RecommendationResponse:
    """Generate recommendations, optionally with personalization."""
    if top_k < 1 or top_k > 10:
        raise HTTPException(status_code=400, detail="top_k must be between 1 and 10.")

    if not stylist_recommender.catalog:
        raise HTTPException(
            status_code=400,
            detail="Catalog is empty. Add images to uploads/catalog and call /catalog/refresh.",
        )

    # Retrieve user preferences if available
    user_prefs = None
    if user_email:
        user_prefs = preference_manager.get_preferences(user_email)

    query_embedding = clip_service.encode_image(query_path)
    cards = stylist_recommender.recommend(
        query_embedding=query_embedding,
        top_k=top_k,
        user_prefs=user_prefs,
    )
    collage_data = stylist_recommender.create_collage(cards)

    return RecommendationResponse(
        uploaded_item=uploaded_item,
        recommendations=cards,
        collage=collage_data,
    )


@router.post("/upload", response_model=UploadResponse)
async def upload_clothing_image(file: UploadFile = File(...)) -> UploadResponse:
    """
    Uploads a clothing image and returns its CLIP embedding size.
    """
    suffix = _validate_image_suffix(file.filename or "")

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    unique_name = f"{uuid4().hex}{suffix}"
    destination = UPLOADS_DIR / unique_name

    content = await file.read()
    destination.write_bytes(content)

    embedding = clip_service.encode_image(destination)
    return UploadResponse(
        filename=file.filename or unique_name,
        stored_path=str(destination),
        embedding_dim=len(embedding),
    )


@router.post("/catalog/refresh")
def refresh_catalog() -> dict:
    """
    Rebuilds embeddings for catalog images in uploads/catalog.
    """
    CATALOG_DIR.mkdir(parents=True, exist_ok=True)
    count = stylist_recommender.refresh_catalog()
    return {"catalog_items": count, "catalog_path": str(CATALOG_DIR)}


@router.post("/recommend", response_model=RecommendationResponse)
async def recommend_outfits(
    file: UploadFile = File(...),
    top_k: int = 5,
    user_email: Optional[str] = Query(None),
) -> RecommendationResponse:
    """
    Uploads query clothing image and returns top similar outfit cards.
    
    Optional user_email parameter enables personalized recommendations based on
    onboarding preferences (location, lifestyle, style, care restrictions).
    
    Example:
        POST /api/v1/recommend?user_email=user@example.com
        with file upload
    """
    suffix = _validate_image_suffix(file.filename or "")

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    query_path = UPLOADS_DIR / f"query_{uuid4().hex}{suffix}"
    query_path.write_bytes(await file.read())

    return _generate_recommendation_response(
        query_path=query_path,
        uploaded_item=file.filename or query_path.name,
        top_k=top_k,
        user_email=user_email,
    )


@router.post("/recommend/uploaded", response_model=RecommendationResponse)
def recommend_from_uploaded_image(
    payload: RecommendationFromUploadRequest,
    user_email: Optional[str] = Query(None),
) -> RecommendationResponse:
    """
    Generates recommendations from an already uploaded image in uploads/.
    
    Optional user_email parameter enables personalized recommendations.
    
    Example stored_filename: "query_abc123.jpg" or "abc123.jpg"
    """
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    query_path = UPLOADS_DIR / Path(payload.stored_filename).name

    if not query_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Uploaded file not found: {query_path.name}",
        )

    _validate_image_suffix(query_path.name)

    return _generate_recommendation_response(
        query_path=query_path,
        uploaded_item=query_path.name,
        top_k=payload.top_k,
        user_email=user_email,
    )


@router.post("/preferences")
def save_user_preferences(payload: dict) -> dict:
    """
    Save user onboarding preferences for personalized recommendations.
    
    Called after user completes onboarding flow.
    
    Expected payload:
    {
        "email": "user@example.com",
        "location": "Mumbai",
        "lifestyle": "corporate",
        "style": "elegant",
        "restrictions": {
            "sleevelessAllowed": true,
            "shortOutfitsAllowed": false
        }
    }
    """
    email = payload.get('email', '').strip()
    if not email:
        raise HTTPException(status_code=400, detail="Email is required.")
    
    try:
        from metadata.user_preferences import UserPreferences
        user_prefs = UserPreferences.from_dict(payload)
        preference_manager.set_preferences(email, user_prefs)
        return {
            "status": "success",
            "message": f"Preferences saved for {email}",
            "preferences": user_prefs.to_dict(),
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid preferences: {str(e)}")


@router.get("/preferences")
def get_user_preferences(user_email: str = Query(...)) -> dict:
    """
    Retrieve saved user preferences.
    
    Returns user preferences if onboarding completed, or empty dict otherwise.
    """
    user_prefs = preference_manager.get_preferences(user_email)
    if user_prefs:
        return {
            "has_preferences": True,
            "preferences": user_prefs.to_dict(),
        }
    return {
        "has_preferences": False,
        "preferences": None,
    }
