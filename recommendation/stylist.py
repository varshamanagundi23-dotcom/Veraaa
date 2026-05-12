from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple, Optional

import numpy as np
from PIL import Image

from ai_engine.clip_service import clip_service
from backend.config import CATALOG_DIR, COLLAGES_DIR
from metadata.recommendation_metadata import STYLE_PROFILES
from metadata.user_preferences import UserPreferences
from recommendation.collage import outfit_collage_generator
from recommendation.composition import outfit_composition_engine
from recommendation.personalization import personalization_engine
from recommendation.similarity import cosine_similarity
from styling.stylist_writer import stylist_writer


class StylistRecommender:
    """
    Maintains a simple in-memory catalog for MVP recommendations.
    On startup, it scans catalog images and builds CLIP embeddings.
    """

    def __init__(self) -> None:
        self.catalog: List[Dict] = []
        self._load_catalog()

    def _load_catalog(self) -> None:
        CATALOG_DIR.mkdir(parents=True, exist_ok=True)
        COLLAGES_DIR.mkdir(parents=True, exist_ok=True)

        image_paths = [
            p for p in CATALOG_DIR.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
        ]

        self.catalog = []
        for path in image_paths:
            embedding = clip_service.encode_image(path)
            color_signature = self._extract_color_signature(path)
            self.catalog.append(
                {
                    "id": path.stem,
                    "image_path": str(path),
                    "embedding": embedding,
                    "color_signature": color_signature,
                }
            )

    def refresh_catalog(self) -> int:
        self._load_catalog()
        return len(self.catalog)

    def recommend(
        self,
        query_embedding: List[float],
        top_k: int = 5,
        user_prefs: Optional[UserPreferences] = None,
    ) -> List[Dict]:
        """
        Generate personalized outfit recommendations.
        
        Args:
            query_embedding: CLIP embedding of queried outfit
            top_k: number of recommendations to return
            user_prefs: optional user preference profile for personalization
        
        Returns:
            List of recommendation cards (personalized if user_prefs provided)
        """
        query_visual = self._extract_visual_signature(query_embedding)
        scored = []
        for item in self.catalog:
            base_similarity = cosine_similarity(query_embedding, item["embedding"])
            profile = self._select_profile(
                item["id"],
                base_similarity,
                query_visual,
                item.get("color_signature", {}),
            )

            # Lightweight curated boosting: preserve CLIP similarity while refining style rank.
            boosted_score = base_similarity + self._profile_boost(profile["profile_index"], query_visual)
            
            # Apply personalization boost if user preferences available
            if user_prefs:
                style_profile = STYLE_PROFILES[profile["profile_index"]]
                boosted_score = personalization_engine.boost_recommendation_score(
                    boosted_score,
                    style_profile.aesthetic,
                    user_prefs,
                )
            
            scored.append((item, profile, boosted_score, base_similarity))

        ranked: List[Tuple[Dict, Dict, float, float]] = sorted(scored, key=lambda x: x[2], reverse=True)
        
        # Filter based on restrictions if user preferences provided
        if user_prefs:
            ranked = [
                item for item in ranked
                if not personalization_engine.should_filter_outfit(item[0]["id"], user_prefs)
            ]
        
        composed_outfits = outfit_composition_engine.compose(ranked, top_k, user_prefs)

        cards: List[Dict] = []
        for idx, outfit in enumerate(composed_outfits, start=1):
            anchor = outfit["anchor"]
            item = anchor["item"]
            profile_data = anchor["profile_data"]
            final_score = anchor["ranking_score"]
            base_similarity = anchor["similarity"]
            confidence_percent = self._confidence_percent(base_similarity)
            confidence_label = self._confidence_label(base_similarity)
            style_profile = STYLE_PROFILES[profile_data["profile_index"]]
            outfit_aesthetic = outfit["outfit_aesthetic"]
            display_profile = self._profile_for_aesthetic(outfit_aesthetic) or style_profile
            outfit_image_paths = [entry["item"]["image_path"] for entry in outfit["items"]]
            outfit_categories = [
                entry["style_metadata"].category for entry in outfit["items"]
            ]

            # Generate personalized description if user preferences available
            if user_prefs:
                user_context = personalization_engine.get_personalized_context(user_prefs)
                description = stylist_writer.build_personalized_description(
                    display_profile, confidence_percent, user_context
                )
            else:
                description = stylist_writer.build_description(
                    display_profile, confidence_percent
                )
            description = f"{description} {outfit['styling_rationale']}"

            cards.append(
                {
                    "rank": idx,
                    "id": item["id"],
                    "image_path": item["image_path"],
                    "outfit_image_paths": outfit_image_paths,
                    "similarity_score": round(base_similarity, 4),
                    "ranking_score": round((final_score * 0.55) + (outfit["outfit_cohesion_score"] * 0.45), 4),
                    "title": stylist_writer.build_title(idx, outfit_aesthetic),
                    "subtitle": display_profile.subtitle,
                    "aesthetic": outfit_aesthetic,
                    "stylist_description": description,
                    "style_tip": self._style_tip_for_rank(idx, outfit_aesthetic),
                    "occasion": self._occasion_for_rank(idx),
                    "confidence_label": confidence_label,
                    "confidence_percentage": confidence_percent,
                    "palette_hint": self._palette_hint_for_profile(outfit_aesthetic),
                    "style_tags": self._style_tags_for_outfit(display_profile.style_tags, outfit),
                    "fashion_mood": display_profile.fashion_mood,
                    "outfit_category": display_profile.outfit_category,
                    "palette_type": outfit["palette_type"],
                    "outfit_aesthetic": outfit_aesthetic,
                    "formality_level": outfit["formality_level"],
                    "weather_suitability": outfit["weather_suitability"],
                    "outfit_cohesion_score": outfit["outfit_cohesion_score"],
                    "styling_rationale": outfit["styling_rationale"],
                    "anchor_piece": item["id"],
                    "outfit_categories": outfit_categories,
                }
            )
        return cards

    @staticmethod
    def _profile_for_aesthetic(aesthetic: str):
        for profile in STYLE_PROFILES:
            if profile.aesthetic == aesthetic:
                return profile
        return None

    @staticmethod
    def _select_diverse_top_items(
        ranked_items: List[Tuple[Dict, Dict, float, float]], top_k: int
    ) -> List[Tuple[Dict, Dict, float, float]]:
        diverse: List[Tuple[Dict, Dict, float, float]] = []
        used_profiles = set()

        for candidate in ranked_items:
            profile_index = candidate[1]["profile_index"]
            if profile_index in used_profiles:
                continue
            diverse.append(candidate)
            used_profiles.add(profile_index)
            if len(diverse) == top_k:
                return diverse

        # Fill remaining slots by score if unique profiles were fewer than top_k.
        for candidate in ranked_items:
            if candidate in diverse:
                continue
            diverse.append(candidate)
            if len(diverse) == top_k:
                break
        return diverse

    @staticmethod
    def _style_tip_for_rank(rank: int, aesthetic: str) -> str:
        tips = {
            1: f"Signature pick: emphasize the {aesthetic.lower()} tone with clean footwear.",
            2: "Layer lightly to keep the silhouette polished and proportional.",
            3: "Add one refined accessory to create depth without crowding the look.",
            4: "Keep the base neutral and let texture do the visual work.",
            5: "A reliable style option for an elevated everyday rotation.",
        }
        return tips.get(rank, "Mix with basics for an easy everyday style.")

    @staticmethod
    def _occasion_for_rank(rank: int) -> str:
        options = {
            1: "College casual",
            2: "Smart casual",
            3: "Weekend outing",
            4: "Cafe meet",
            5: "Backup daily look",
        }
        return options.get(rank, "Everyday wear")

    @staticmethod
    def _palette_hint_for_profile(aesthetic: str) -> str:
        mapping = {
            "Urban Streetwear": "Deep base colors with one energetic accent",
            "Minimal Neutral Aesthetic": "Beige, white, charcoal, and soft earth tones",
            "Smart Casual Evening": "Muted navy, cream, and refined contrast tones",
            "Clean Monochrome Style": "Single-tone layering with subtle shade shifts",
            "Contemporary Korean Casual": "Soft grayscale with pastel accents",
        }
        return mapping.get(aesthetic, "Neutral-balanced palette")

    @staticmethod
    def _style_tags_for_outfit(base_tags: List[str], outfit: Dict) -> List[str]:
        additions = [
            outfit["palette_type"],
            outfit["formality_level"],
            "cohesive-outfit",
            "curated",
        ]
        tags: List[str] = []
        for tag in [*base_tags, *additions]:
            normalized = tag.lower().replace(" ", "-")
            if normalized not in tags:
                tags.append(normalized)
        return tags

    @staticmethod
    def _extract_visual_signature(query_embedding: List[float]) -> Dict:
        arr = np.array(query_embedding, dtype=np.float32)
        return {
            "mean": float(arr.mean()),
            "std": float(arr.std()),
            "energy": float(np.linalg.norm(arr)),
        }

    @staticmethod
    def _extract_color_signature(image_path: Path) -> Dict:
        image = Image.open(image_path).convert("RGB").resize((80, 80), Image.Resampling.BILINEAR)
        arr = np.array(image, dtype=np.float32)
        r_mean = float(arr[:, :, 0].mean())
        g_mean = float(arr[:, :, 1].mean())
        b_mean = float(arr[:, :, 2].mean())
        brightness = float((r_mean + g_mean + b_mean) / 3.0)

        # Light-weight saturation estimate (higher means colorful, lower means neutral/mono).
        channel_max = np.max(arr, axis=2)
        channel_min = np.min(arr, axis=2)
        saturation = float(np.mean((channel_max - channel_min) / (channel_max + 1e-6)))

        return {
            "r_mean": r_mean,
            "g_mean": g_mean,
            "b_mean": b_mean,
            "brightness": brightness,
            "saturation": saturation,
        }

    @staticmethod
    def _select_profile(
        item_id: str,
        base_similarity: float,
        query_visual: Dict,
        color_signature: Dict,
    ) -> Dict:
        item_lower = item_id.lower()
        keyword_map = {
            0: ["street", "hoodie", "cargo", "oversized", "urban"],
            1: ["neutral", "beige", "cream", "minimal", "white"],
            2: ["blazer", "formal", "shirt", "smart", "evening"],
            3: ["black", "mono", "charcoal", "grey", "gray"],
            4: ["korean", "soft", "relaxed", "contemporary"],
        }

        profile_index = 1
        for idx, keys in keyword_map.items():
            if any(key in item_lower for key in keys):
                profile_index = idx
                break

        # Small adaptive shift based on query embedding signature.
        if query_visual["std"] < 0.04 and base_similarity > 0.6:
            profile_index = 3  # cleaner monochrome match preference
        elif query_visual["mean"] > 0 and base_similarity > 0.62:
            profile_index = 0  # stronger streetwear compatibility

        # Color-aware refinement for better aesthetic matching quality.
        saturation = float(color_signature.get("saturation", 0.0))
        brightness = float(color_signature.get("brightness", 128.0))
        if saturation < 0.08 and brightness < 120:
            profile_index = 3  # clean monochrome style
        elif saturation < 0.11 and brightness >= 150:
            profile_index = 1  # minimal neutral
        elif saturation >= 0.18 and brightness >= 120:
            profile_index = 0  # urban streetwear
        elif 0.10 <= saturation < 0.18 and brightness >= 130:
            profile_index = 4  # contemporary korean casual
        elif brightness < 105 and base_similarity > 0.5:
            profile_index = 2  # smart casual evening

        return {"profile_index": profile_index}

    @staticmethod
    def _profile_boost(profile_index: int, query_visual: Dict) -> float:
        base = {
            0: 0.02,
            1: 0.018,
            2: 0.017,
            3: 0.019,
            4: 0.016,
        }.get(profile_index, 0.015)
        adaptive = min(0.01, abs(query_visual["mean"]) * 0.05)
        return base + adaptive

    @staticmethod
    def _confidence_percent(score: float) -> int:
        normalized = max(0.0, min(1.0, (score + 1.0) / 2.0))
        return int(round(normalized * 100))

    @staticmethod
    def _confidence_label(score: float) -> str:
        if score >= 0.88:
            return "very-high"
        if score >= 0.75:
            return "high"
        if score >= 0.6:
            return "medium"
        return "low"

    def create_collage(self, recommendation_cards: List[Dict]) -> Dict:
        output_path = COLLAGES_DIR / "latest_collage.jpg"
        return outfit_collage_generator.create_collage(recommendation_cards, output_path)


stylist_recommender = StylistRecommender()
