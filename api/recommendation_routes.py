"""
AI Fashion Recommendation API endpoints.

Provides intelligent outfit recommendations using the complete fashion intelligence system.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional, Tuple
from fastapi import APIRouter, HTTPException, Query, Depends
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import EmailStr
from datetime import datetime
import os

from backend.database import get_db
from backend.user_service import UserManagementService
from backend.wardrobe_service import WardrobeManagementService
from recommendation.fashion_intelligence import (
    get_fashion_intelligence_engine, 
    FashionIntelligenceEngine,
    RecommendationContext,
)
from recommendation.outfit_scoring import (
    get_outfit_scoring_engine,
    OutfitScoringEngine,
    ScoringContext
)
from recommendation.learning_loops import (
    get_learning_loop_engine,
    LearningLoopEngine,
    InteractionSignal,
    InteractionType,
)
from recommendation.outfit_quality_validator import (
    get_outfit_quality_validator,
    QualityRating,
)
from recommendation.personalization_strength import (
    get_personalization_strength_tracker,
)


router = APIRouter(prefix="/recommendations", tags=["AI Recommendations"])

logger = logging.getLogger(__name__)

# Threshold for considering a recommendation "personalized" based on confidence score.
# Can be overridden with the environment variable PERSONALIZATION_CONF_THRESHOLD.
PERSONALIZATION_CONF_THRESHOLD = float(os.getenv('PERSONALIZATION_CONF_THRESHOLD', '0.1'))


def _build_fallback_recommendations(
    wardrobe_items: List[Dict[str, Any]],
    num_recommendations: int,
) -> List[dict]:
    """Build a lightweight fallback recommendation list from the user's wardrobe."""
    if not wardrobe_items:
        return []

    categories = {
        "tops": [],
        "bottoms": [],
        "dresses": [],
        "outerwear": [],
        "shoes": [],
    }

    def normalize_type(item: dict) -> str:
        category = item.get("category", "").lower()
        item_type = item.get("type", "").lower()
        if "dress" in category or "dress" in item_type:
            return "dresses"
        if any(term in category or term in item_type for term in ["top", "blouse", "shirt", "tshirt", "t-shirt", "cropped"]):
            return "tops"
        if any(term in category or term in item_type for term in ["bottom", "pants", "jean", "skirt", "trouser"]):
            return "bottoms"
        if any(term in category or term in item_type for term in ["coat", "jacket", "hoodie", "sweater"]):
            return "outerwear"
        if "shoe" in category or "shoe" in item_type or "sneaker" in item_type or "boot" in item_type:
            return "shoes"
        return "tops"

    for item in wardrobe_items:
        categories[normalize_type(item)].append(item)

    outfits: List[dict] = []
    seen_signatures = set()

    def add_outfit(outfit_items: List[dict]) -> None:
        signature = "|".join(sorted(str(i.get("item_id") or i.get("id") or idx) for idx, i in enumerate(outfit_items)))
        if not signature or signature in seen_signatures or len(outfit_items) == 0:
            return
        seen_signatures.add(signature)
        outfits.append({
            "outfit_id": signature,
            "items": outfit_items,
            "total_score": 0.55,
            "personalization_score": {
                "style_dna_match": 0.5,
                "color_preference": 0.5,
                "aesthetic_alignment": 0.5,
                "occasion_suitability": 0.5,
                "confidence_score": 0.5,
                "overall": 0.5,
            },
            "color_harmony_score": 0.55,
            "composition_score": 0.55,
            "weather_suitability": 0.55,
            "occasion_compatibility": 0.55,
            "freshness_score": 0.5,
            "reasoning": ["Fallback outfit assembled from your wardrobe."],
            "created_at": datetime.now().isoformat(),
        })

    # First try standalone dresses and jumpsuits.
    for dress in categories["dresses"]:
        if len(outfits) >= num_recommendations:
            break
        outfit = [dress]
        if categories["shoes"]:
            outfit.append(categories["shoes"][len(outfits) % len(categories["shoes"])])
        add_outfit(outfit)

    # Then make top + bottom pairings.
    for top in categories["tops"]:
        if len(outfits) >= num_recommendations:
            break
        for bottom in categories["bottoms"]:
            if len(outfits) >= num_recommendations:
                break
            outfit = [top, bottom]
            if categories["shoes"]:
                outfit.append(categories["shoes"][len(outfits) % len(categories["shoes"])])
            add_outfit(outfit)

    # Finally, add a few mixed sets if still needed.
    if len(outfits) < num_recommendations:
        pairs = categories["tops"] + categories["bottoms"]
        for idx in range(len(pairs) - 1):
            if len(outfits) >= num_recommendations:
                break
            outfit = [pairs[idx], pairs[idx + 1]]
            add_outfit(outfit)

    return outfits[:num_recommendations]


async def get_user_service(db: AsyncIOMotorDatabase = Depends(get_db)) -> UserManagementService:
    """Dependency injection for user service."""
    return UserManagementService(db)


async def get_wardrobe_service(db: AsyncIOMotorDatabase = Depends(get_db)) -> WardrobeManagementService:
    """Dependency injection for wardrobe service."""
    return WardrobeManagementService(db)


async def get_fashion_engine() -> FashionIntelligenceEngine:
    """Dependency injection for fashion intelligence engine."""
    return get_fashion_intelligence_engine()


async def get_scoring_engine() -> OutfitScoringEngine:
    """Dependency injection for outfit scoring engine."""
    return get_outfit_scoring_engine()


async def get_learning_engine() -> LearningLoopEngine:
    """Dependency injection for learning loop engine."""
    return get_learning_loop_engine()


class RecommendationFormatter:
    """Formats recommendations for premium display."""

    @staticmethod
    def add_personalization_context(
        recommendations: List[dict],
        user_id: str,
        interaction_count: int = 0,
        personalization_weight: float = 0.2,
    ) -> List[dict]:
        """Add personalization context to recommendations."""
        tracker = get_personalization_strength_tracker()
        strength = tracker.assess_personalization(
            interaction_count=interaction_count,
            days_active=1,  # Simplified for now
            adaptive_weights={
                "embedding_weight": 0.4,
                "semantic_weight": 0.3,
                "personalization_weight": personalization_weight,
                "diversity_weight": 0.1,
            },
            preference_consistency=0.7,
            rerank_magnitude=personalization_weight if interaction_count > 5 else 0.0,
        )

        for rec in recommendations:
            rec["personalization_level"] = strength.level.value
            # Prefer any confidence reported by the recommendation itself (e.g. personalization engine),
            # otherwise fall back to the tracker-assessed confidence.
            rec_conf = None
            try:
                rec_conf = rec.get("personalization_score", {}).get("confidence_score")
            except Exception:
                rec_conf = None
            rec["personalization_confidence"] = rec_conf if rec_conf is not None else strength.confidence_score

            # Mark as personalized when the effective confidence is non-trivial
            # or when the user has sufficient interaction history.
            effective_conf = rec["personalization_confidence"] or 0.0
            rec["is_personalized"] = effective_conf >= PERSONALIZATION_CONF_THRESHOLD or (interaction_count >= 5 and personalization_weight > 0.15)

        return recommendations


@router.get("/")
async def get_recommendations(
    user_id: Optional[str] = Query(None, description="Internal user identifier"),
    user_email: Optional[EmailStr] = Query(None, description="User email address to resolve internal user ID"),
    occasion: Optional[str] = Query(None, description="Target occasion (casual, formal, party, etc.)"),
    num_recommendations: int = Query(5, ge=1, le=10),
    weather_temp: Optional[float] = Query(None, description="Current temperature in Celsius"),
    weather_conditions: Optional[str] = Query(None, description="Weather conditions (sunny, rainy, etc.)"),
    location: Optional[str] = Query(None),
    time_of_day: Optional[str] = Query(None),
    user_service: UserManagementService = Depends(get_user_service),
    wardrobe_service: WardrobeManagementService = Depends(get_wardrobe_service),
    fashion_engine: FashionIntelligenceEngine = Depends(get_fashion_engine),
    scoring_engine: OutfitScoringEngine = Depends(get_scoring_engine),
) -> dict:
    """
    Get personalized AI outfit recommendations.
    
    Uses complete fashion intelligence system including:
    - Style DNA analysis
    - Color harmony
    - Composition balancing
    - Weather compatibility
    - Occasion suitability
    - Trend relevance
    """
    try:
        # Resolve user identifier if email was supplied
        if not user_id and user_email:
            user_id = await user_service.get_user_id_from_email(user_email)

        if not user_id:
            raise HTTPException(status_code=400, detail="Either user_id or user_email must be provided.")

        # Get user Style DNA
        style_dna = await user_service.get_user_style_dna(user_id)
        if not style_dna:
            raise HTTPException(status_code=404, detail="User Style DNA not found. Complete onboarding first.")
        
        # Get user wardrobe
        wardrobe_items_raw = await wardrobe_service.get_user_wardrobe(user_id)
        if len(wardrobe_items_raw) < 2:
            raise HTTPException(status_code=400, detail="Need at least 2 wardrobe items for recommendations")
        
        # Convert ClothingItem objects to dictionaries
        wardrobe_items = [item.to_dict() for item in wardrobe_items_raw]
        
        # Prepare weather conditions
        weather_conditions_dict = None
        if weather_temp is not None or weather_conditions:
            weather_conditions_dict = {
                "temperature": weather_temp or 20,
                "conditions": weather_conditions or "moderate",
            }
        
        # Create recommendation context
        context = RecommendationContext(
            user_id=user_id,
            style_dna=style_dna,
            wardrobe_items=wardrobe_items,
            target_occasion=occasion,
            weather_conditions=weather_conditions_dict,
            location=location,
            time_of_day=time_of_day,
            num_recommendations=num_recommendations,
        )
        
        # Generate recommendations with a bounded timeout to keep API responsive.
        try:
            recommendations = await asyncio.wait_for(
                asyncio.to_thread(fashion_engine.generate_recommendations, context),
                timeout=6.0,
            )

            if not recommendations:
                raise ValueError("No suitable outfit combinations generated by the AI engine.")

        except Exception as engine_error:
            logger.exception("Recommendation engine failed, falling back to lightweight wardrobe composition.")
            fallback_recommendations = _build_fallback_recommendations(wardrobe_items, num_recommendations)
            if not fallback_recommendations:
                raise HTTPException(status_code=500, detail="Recommendation engine failed and fallback could not generate outfits.")

            return {
                "success": True,
                "user_id": user_id,
                "occasion": occasion,
                "recommendations_count": len(fallback_recommendations),
                "recommendations": fallback_recommendations,
                "generated_at": datetime.now().isoformat(),
                "fallback_used": True,
            }

        # Enhanced scoring context
        scoring_context = ScoringContext(
            user_id=user_id,
            style_dna=style_dna,
            current_season=_get_current_season(),
            current_trends=_get_current_trends(),
            weather_conditions=weather_conditions_dict,
        )

        try:
            ranked_outfits = await asyncio.wait_for(
                asyncio.to_thread(scoring_engine.rank_outfits, recommendations, scoring_context),
                timeout=4.0,
            )
        except Exception as scoring_error:
            logger.exception("Outfit scoring failed, returning unranked recommendations.")
            ranked_outfits = [(rec, None) for rec in recommendations]

        # Apply quality filtering for premium experience
        validator = get_outfit_quality_validator()
        quality_context = {"occasion": occasion, "weather_temp": weather_temp}

        # Format and filter response
        response_outfits = []
        filtered_count = 0

        for rec, score_breakdown in ranked_outfits:
            outfit_data = rec.to_dict() if hasattr(rec, "to_dict") else dict(rec)
            outfit_items = outfit_data.get("items", [])

            # Validate outfit quality
            quality = validator.validate_outfit(outfit_items, quality_context)
            outfit_data["quality_score"] = quality.overall_score
            outfit_data["quality_rating"] = quality.rating.value

            # Only include if meets quality threshold or if we don't have enough recommendations
            if quality.overall_score >= 0.65 or len(response_outfits) < 2:
                outfit_data["detailed_scoring"] = score_breakdown.to_dict() if score_breakdown and hasattr(score_breakdown, "to_dict") else {}
                outfit_data["insights"] = scoring_engine.get_scoring_insights(score_breakdown) if score_breakdown else {}
                response_outfits.append(outfit_data)
            else:
                filtered_count += 1
                logger.debug(f"Filtered low-quality outfit: {quality.rejection_reason}")

            if len(response_outfits) >= num_recommendations:
                break

        # Add personalization context
        history = await user_service.get_recommendation_history(user_id)
        interaction_count = history.total_interactions if history else 0
        response_outfits = RecommendationFormatter.add_personalization_context(
            response_outfits,
            user_id,
            interaction_count=interaction_count,
            personalization_weight=0.2 if interaction_count < 10 else min(0.4, 0.2 + interaction_count / 100),
        )

        return {
            "success": True,
            "user_id": user_id,
            "occasion": occasion,
            "recommendations_count": len(response_outfits),
            "recommendations": response_outfits,
            "generated_at": datetime.now().isoformat(),
            "quality_filtered": filtered_count > 0,
        }
        
    except Exception as e:
        logger.exception("Unhandled recommendation exception")
        raise HTTPException(status_code=500, detail=f"Recommendation failed: {str(e)}")


@router.get("/wardrobe-analysis")
async def analyze_wardrobe(
    user_id: Optional[str] = Query(None),
    user_email: Optional[EmailStr] = Query(None),
    user_service: UserManagementService = Depends(get_user_service),
    wardrobe_service: WardrobeManagementService = Depends(get_wardrobe_service),
) -> dict:
    """
    Analyze user's wardrobe for recommendation insights.
    
    Provides statistics and recommendations for wardrobe improvement.
    """
    try:
        if not user_id and user_email:
            user_id = await user_service.get_user_id_from_email(user_email)

        if not user_id:
            raise HTTPException(status_code=400, detail="Either user_id or user_email must be provided.")

        # Get user data
        style_dna = await user_service.get_user_style_dna(user_id)
        wardrobe_items = await wardrobe_service.get_user_wardrobe(user_id)
        
        if not style_dna:
            raise HTTPException(status_code=404, detail="User Style DNA not found")
        
        # Get wardrobe statistics
        stats = await wardrobe_service.get_wardrobe_stats(user_id)
        
        # Analyze gaps and recommendations
        analysis = _analyze_wardrobe_gaps(wardrobe_items, style_dna, stats)
        
        return {
            "success": True,
            "user_id": user_id,
            "wardrobe_size": len(wardrobe_items),
            "statistics": stats,
            "analysis": analysis,
            "analyzed_at": datetime.now().isoformat(),
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")


@router.post("/feedback/{outfit_id}")
async def submit_recommendation_feedback(
    outfit_id: str,
    user_id: Optional[str] = Query(None),
    user_email: Optional[EmailStr] = Query(None),
    liked: bool = Query(...),
    worn: bool = Query(False),
    saved: bool = Query(False),
    notes: Optional[str] = Query(None),
    user_service: UserManagementService = Depends(get_user_service),
    learning_engine: LearningLoopEngine = Depends(get_learning_engine),
) -> dict:
    """
    Submit feedback on outfit recommendation.
    
    Helps improve future recommendations through learning.
    """
    try:
        # Resolve user identifier if email was supplied
        if not user_id and user_email:
            user_id = await user_service.get_user_id_from_email(user_email)

        if not user_id:
            raise HTTPException(status_code=400, detail="Either user_id or user_email must be provided.")

        interaction_type = InteractionType.WORN if worn else InteractionType.SAVED if saved else InteractionType.LIKE if liked else InteractionType.SKIPPED
        signal = InteractionSignal(
            user_id=user_id,
            outfit_id=outfit_id,
            interaction_type=interaction_type,
            timestamp=datetime.now(),
            metadata={"notes": notes} if notes else {},
        )

        await learning_engine.record_interaction(signal)

        # Record engagement history in the user service/repository
        await user_service.track_recommendation_engagement(
            user_id=user_id,
            outfit_id=outfit_id,
            liked=liked,
            worn=worn,
            saved=saved,
            notes=notes,
        )
        
        return {
            "success": True,
            "outfit_id": outfit_id,
            "feedback_recorded": True,
            "message": "Thank you for your feedback!",
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Feedback submission failed: {str(e)}")


@router.get("/trends")
async def get_fashion_trends() -> dict:
    """
    Get current fashion trends for recommendation context.
    """
    trends = _get_current_trends()
    season = _get_current_season()
    
    return {
        "success": True,
        "current_season": season,
        "trending_styles": trends,
        "trend_categories": {
            "minimalist": "Clean, simple designs",
            "sustainable": "Eco-friendly fashion",
            "athleisure": "Athletic-inspired casual wear",
            "bohemian": "Free-spirited, artistic styles",
            "streetwear": "Urban, casual fashion",
            "luxury": "High-end, sophisticated pieces",
            "vintage": "Retro and nostalgic styles",
            "tech_wear": "Functional, innovative fabrics",
        },
    }


def _get_current_season() -> str:
    """Get current season based on date."""
    month = datetime.now().month
    if month in [12, 1, 2]:
        return "winter"
    elif month in [3, 4, 5]:
        return "spring"
    elif month in [6, 7, 8]:
        return "summer"
    else:
        return "fall"


def _get_current_trends() -> List[str]:
    """Get current fashion trends (would be updated regularly)."""
    # In a real system, this would pull from fashion APIs or manual curation
    return [
        "minimalist",
        "sustainable",
        "athleisure",
        "bohemian",
        "luxury",
    ]


@router.post("/learning/track-interaction")
async def track_user_interaction(
    user_id: str = Query(...),
    outfit_id: str = Query(...),
    interaction_type: str = Query(...),
    metadata: Optional[dict] = None,
    learning_engine: LearningLoopEngine = Depends(get_learning_engine),
) -> dict:
    """
    Track user interaction for learning system.
    
    Args:
        user_id: User identifier
        outfit_id: Outfit that was interacted with
        interaction_type: Type of interaction (view, like, save, wear, skip)
        metadata: Additional interaction data
    """
    try:
        # Create interaction signal
        signal = InteractionSignal(
            user_id=user_id,
            outfit_id=outfit_id,
            interaction_type=InteractionType(interaction_type),
            timestamp=datetime.now(),
            metadata=metadata or {},
        )
        
        # Record interaction
        await learning_engine.record_interaction(signal)
        
        return {
            "success": True,
            "interaction_recorded": True,
            "message": f"Interaction '{interaction_type}' recorded for learning",
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Interaction tracking failed: {str(e)}")


@router.get("/learning/insights/{user_id}")
async def get_user_learning_insights(
    user_id: str,
    learning_engine: LearningLoopEngine = Depends(get_learning_engine),
) -> dict:
    """
    Get learning insights for a user.
    
    Returns engagement patterns and style adaptations.
    """
    try:
        insights = learning_engine.get_learning_insights(user_id)
        
        if not insights:
            return {
                "success": True,
                "user_id": user_id,
                "insights_available": False,
                "message": "No learning data available yet",
            }
        
        pattern = insights.engagement_pattern
        return {
            "success": True,
            "user_id": user_id,
            "insights_available": True,
            "total_interactions": insights.total_interactions,
            "learning_active_since": insights.learning_active_since.isoformat() if insights.learning_active_since else None,
            "engagement_summary": {
                "skip_rate": pattern.skip_rate,
                "save_rate": pattern.save_rate,
                "wear_rate": pattern.wear_rate,
                "avg_time_to_action": pattern.avg_time_to_action,
            },
            "preferred_categories": pattern.preferred_categories,
            "preferred_aesthetics": pattern.preferred_aesthetics,
            "preferred_colors": pattern.preferred_colors,
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get learning insights: {str(e)}")


@router.post("/learning/adapt-style/{user_id}")
async def trigger_style_adaptation(
    user_id: str,
    learning_engine: LearningLoopEngine = Depends(get_learning_engine),
    user_service: UserManagementService = Depends(get_user_service),
) -> dict:
    """
    Trigger style DNA adaptation based on learning data.
    
    This analyzes user interactions and updates their style preferences.
    """
    try:
        # Get current style DNA
        current_style_dna = await user_service.get_user_style_dna(user_id)
        if not current_style_dna:
            raise HTTPException(status_code=404, detail="User style DNA not found")
        
        # Trigger adaptation
        adaptation_result = await learning_engine.adapt_style_dna(user_id, current_style_dna)
        
        if adaptation_result["adapted"]:
            # Update user profile with adapted style DNA
            await user_service.update_user_style_dna(user_id, adaptation_result["adapted_style_dna"])
            
            return {
                "success": True,
                "adaptation_applied": True,
                "changes_made": adaptation_result["changes"],
                "message": "Style DNA adapted based on your preferences",
            }
        else:
            return {
                "success": True,
                "adaptation_applied": False,
                "message": "No significant adaptation needed at this time",
            }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Style adaptation failed: {str(e)}")


def _analyze_wardrobe_gaps(wardrobe_items: List[Dict], style_dna: any, stats: Dict) -> Dict:
    """Analyze wardrobe gaps and provide recommendations."""
    analysis = {
        "strengths": [],
        "gaps": [],
        "recommendations": [],
        "versatility_score": 0.0,
    }
    
    # Analyze color distribution
    color_dist = stats.get("color_distribution", {})
    if len(color_dist) < 3:
        analysis["gaps"].append("Limited color variety")
        analysis["recommendations"].append("Add pieces in complementary colors")
    
    # Analyze category balance
    category_dist = stats.get("category_distribution", {})
    essential_categories = ["tops", "bottoms", "dresses", "outerwear", "shoes"]
    
    missing_categories = []
    for cat in essential_categories:
        if cat not in category_dist or category_dist[cat] < 2:
            missing_categories.append(cat)
    
    if missing_categories:
        analysis["gaps"].extend([f"Need more {cat}" for cat in missing_categories])
        analysis["recommendations"].append(f"Consider adding {', '.join(missing_categories)}")
    
    # Style DNA alignment
    preferred_aesthetics = set(style_dna.preferred_aesthetics)
    wardrobe_aesthetics = set()
    
    for item in wardrobe_items:
        aesthetic = item.get("aesthetic", "")
        if aesthetic:
            wardrobe_aesthetics.add(aesthetic.lower())
    
    missing_aesthetics = preferred_aesthetics - wardrobe_aesthetics
    if missing_aesthetics:
        analysis["gaps"].append(f"Missing preferred styles: {', '.join(missing_aesthetics)}")
        analysis["recommendations"].append("Add pieces that match your preferred aesthetics")
    
    # Calculate versatility
    total_occasions = set()
    for item in wardrobe_items:
        occasions = item.get("occasions", [])
        total_occasions.update(occ.lower() for occ in occasions)
    
    versatility = len(total_occasions) / 5.0  # Normalize to 0-1 (assuming 5 main occasions)
    analysis["versatility_score"] = min(1.0, versatility)
    
    if versatility > 0.7:
        analysis["strengths"].append("Highly versatile wardrobe")
    elif versatility < 0.4:
        analysis["gaps"].append("Limited occasion versatility")
        analysis["recommendations"].append("Add transitional pieces for different occasions")
    
    return analysis