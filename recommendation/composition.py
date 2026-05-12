from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from metadata.user_preferences import UserPreferences
from recommendation.personalization import personalization_engine


@dataclass(frozen=True)
class ItemStyleMetadata:
    category: str
    color_family: str
    palette_group: str
    formality: str
    weather_tags: List[str]
    lifestyle_tags: List[str]
    silhouette: str
    aesthetic_family: str
    fit_type: str
    structure_level: str
    layering_compatibility: str


class OutfitCompositionEngine:
    """
    Lightweight stylist rules that compose ranked catalog items into cohesive looks.

    This intentionally sits after CLIP similarity: similarity still finds relevant
    pieces, while composition decides whether the pieces read as an outfit.
    """

    CATEGORY_PRIORITY = {
        "top": 0,
        "bottom": 1,
        "outerwear": 2,
        "shoe": 3,
        "accessory": 4,
        "one_piece": 5,
        "unknown": 6,
    }

    FORMALITY_ORDER = {
        "casual": 0,
        "smart-casual": 1,
        "formal": 2,
    }

    NEUTRAL_FAMILIES = {"black", "white", "gray", "cream", "beige", "navy", "denim"}
    EARTH_FAMILIES = {"brown", "tan", "olive", "khaki", "rust", "cream", "beige"}
    WARM_FAMILIES = {"red", "orange", "yellow", "brown", "tan", "rust", "cream", "beige"}
    COOL_FAMILIES = {"blue", "navy", "green", "olive", "gray", "black", "white"}
    STATEMENT_FAMILIES = {"red", "orange", "yellow", "green"}

    def compose(
        self,
        ranked_items: Sequence[Tuple[Dict, Dict, float, float]],
        top_k: int,
        user_prefs: Optional[UserPreferences] = None,
    ) -> List[Dict]:
        pools = []
        for item, profile_data, ranking_score, similarity in ranked_items:
            metadata = self.infer_item_metadata(item)
            pools.append(
                {
                    "item": item,
                    "profile_data": profile_data,
                    "ranking_score": ranking_score,
                    "similarity": similarity,
                    "style_metadata": metadata,
                }
            )

        # Enhanced anchor selection: prioritize statement/hero pieces
        anchor_candidates = sorted(
            pools,
            key=lambda entry: self._anchor_score(entry),
            reverse=True,
        )

        outfits: List[Dict] = []
        used_anchor_ids = set()
        used_outfit_signatures = set()
        for anchor in anchor_candidates:
            anchor_id = anchor["item"]["id"]
            if anchor_id in used_anchor_ids:
                continue

            outfit_items = self._assemble_for_anchor_strict(anchor, pools, user_prefs)
            if len(outfit_items) == 1:
                outfit_items = self._fallback_companion_set(anchor, pools, user_prefs)
            signature = tuple(sorted(entry["item"]["id"] for entry in outfit_items))
            if signature in used_outfit_signatures and len(outfit_items) > 1:
                used_anchor_ids.add(anchor_id)
                continue

            score_data = self.score_outfit(outfit_items, user_prefs)
            outfit = {
                "anchor": anchor,
                "items": outfit_items,
                **score_data,
            }
            outfits.append(outfit)
            used_anchor_ids.add(anchor_id)
            used_outfit_signatures.add(signature)

        outfits.sort(
            key=lambda x: (
                x["outfit_cohesion_score"],
                x["anchor"]["ranking_score"],
                len(x["items"]),
            ),
            reverse=True,
        )
        return outfits[:top_k]

    def _anchor_score(self, entry: Dict) -> float:
        """
        Score anchor candidates for statement/hero potential and curation.
        """
        meta = entry["style_metadata"]
        # Prioritize statement outerwear, one-piece, visually distinctive tops
        statement_bonus = 0.0
        if meta.category in {"outerwear", "one_piece"}:
            statement_bonus += 0.25
        if meta.category == "top" and meta.silhouette in {"structured", "wide"}:
            statement_bonus += 0.12
        if meta.color_family in self.STATEMENT_FAMILIES:
            statement_bonus += 0.10
        if meta.palette_group in {"neutral", "earth"}:
            statement_bonus += 0.08
        # Penalize accessories/shoes as anchors
        if meta.category in {"accessory", "shoe"}:
            statement_bonus -= 0.18
        # Slight boost for high ranking score
        return (
            entry["ranking_score"] * 0.5
            + statement_bonus
            + (0.08 if meta.formality == "formal" else 0.0)
        )

    def _assemble_for_anchor_strict(
        self,
        anchor: Dict,
        pools: Sequence[Dict],
        user_prefs: Optional[UserPreferences],
    ) -> List[Dict]:
        """
        Assemble outfit with stricter palette, formality, and silhouette rules.
        """
        selected = [anchor]
        anchor_meta = anchor["style_metadata"]
        desired = self._desired_categories(anchor_meta.category)
        for category in desired:
            candidate = self._best_candidate_strict(category, selected, pools, user_prefs, anchor_meta)
            if candidate:
                selected.append(candidate)
        selected.sort(key=lambda entry: self.CATEGORY_PRIORITY.get(entry["style_metadata"].category, 99))
        return selected

    def _best_candidate_strict(
        self,
        category: str,
        selected: Sequence[Dict],
        pools: Sequence[Dict],
        user_prefs: Optional[UserPreferences],
        anchor_meta: ItemStyleMetadata,
    ) -> Optional[Dict]:
        selected_ids = {entry["item"]["id"] for entry in selected}
        candidates = [
            entry for entry in pools
            if entry["item"]["id"] not in selected_ids
            and entry["style_metadata"].category == category
        ]
        if not candidates:
            return None

        best = None
        best_score = -1.0
        for candidate in candidates:
            trial = list(selected) + [candidate]
            meta = candidate["style_metadata"]
            # Palette: prefer same palette group or compatible (neutral/earth, warm/earth, etc.)
            palette_compatible = (
                meta.palette_group == anchor_meta.palette_group
                or (meta.palette_group in {"neutral", "earth"} and anchor_meta.palette_group in {"neutral", "earth"})
            )
            # Formality: must match anchor formality
            formality_match = meta.formality == anchor_meta.formality or (
                anchor_meta.formality == "smart-casual" and meta.formality in {"casual", "formal", "smart-casual"}
            )
            # Silhouette: avoid wide+wide, prefer structured+relaxed or oversized+slim
            silhouette_ok = True
            silhouettes = {meta.silhouette for meta in [anchor_meta, meta]}
            if silhouettes == {"wide"}:
                silhouette_ok = False
            if meta.silhouette == anchor_meta.silhouette == "structured":
                silhouette_ok = True
            # Penalize if not compatible
            if not (palette_compatible and formality_match and silhouette_ok):
                continue
            score_data = self.score_outfit(trial, user_prefs)
            pair_score = self._pair_score(selected[-1]["style_metadata"], meta)
            score = (
                score_data["outfit_cohesion_score"] * 0.74
                + pair_score * 0.18
                + candidate["ranking_score"] * 0.08
            )
            if score > best_score:
                best = candidate
                best_score = score
        return best

    def infer_item_metadata(self, item: Dict) -> ItemStyleMetadata:
        item_id = item.get("id", "").lower()
        signature = item.get("color_signature", {})
        color_family = self._color_family(item_id, signature)
        category = self._category(item_id)
        formality = self._formality(item_id, category)
        weather_tags = self._weather_tags(item_id, category, color_family)
        lifestyle_tags = self._lifestyle_tags(formality, category)
        silhouette = self._silhouette(item_id, category)
        aesthetic_family = self._aesthetic_family(item_id, color_family, formality, category)
        fit_type = self._fit_type(item_id, category)
        structure_level = self._structure_level(item_id, category)
        layering_compatibility = self._layering_compatibility(item_id, category, silhouette, structure_level)

        return ItemStyleMetadata(
            category=category,
            color_family=color_family,
            palette_group=self._palette_group(color_family),
            formality=formality,
            weather_tags=weather_tags,
            lifestyle_tags=lifestyle_tags,
            silhouette=silhouette,
            aesthetic_family=aesthetic_family,
            fit_type=fit_type,
            structure_level=structure_level,
            layering_compatibility=layering_compatibility,
        )

    @staticmethod
    def _fit_type(item_id: str, category: str) -> str:
        if any(key in item_id for key in ["slim", "skinny"]):
            return "slim"
        if any(key in item_id for key in ["oversized", "wide", "relaxed"]):
            return "oversized"
        if any(key in item_id for key in ["regular", "classic"]):
            return "regular"
        if category == "outerwear":
            return "regular"
        return "regular"

    @staticmethod
    def _structure_level(item_id: str, category: str) -> str:
        if any(key in item_id for key in ["blazer", "coat", "structured", "trouser"]):
            return "structured"
        if any(key in item_id for key in ["hoodie", "sweater", "cardigan", "soft"]):
            return "soft"
        if category in {"top", "bottom"}:
            return "relaxed"
        return "balanced"

    @staticmethod
    def _layering_compatibility(item_id: str, category: str, silhouette: str, structure_level: str) -> str:
        if category == "outerwear":
            return "easy"
        if silhouette == "wide" or structure_level == "structured":
            return "moderate"
        if structure_level == "soft":
            return "easy"
        return "moderate"

    def score_outfit(
        self,
        outfit_items: Sequence[Dict],
        user_prefs: Optional[UserPreferences] = None,
    ) -> Dict:
        metadatas = [entry["style_metadata"] for entry in outfit_items]
        palette_score, palette_type = self._palette_score(metadatas)
        style_score = self._style_consistency_score(outfit_items)
        formality_score, formality_level = self._formality_score(metadatas)
        weather_score, weather_suitability = self._weather_score(metadatas, user_prefs)
        silhouette_score = self._silhouette_score(metadatas)
        category_score = self._category_score(metadatas)
        compatibility_score = self._compatibility_score(metadatas, user_prefs)

        cohesion = (
            palette_score * 0.28
            + compatibility_score * 0.20
            + formality_score * 0.16
            + style_score * 0.14
            + weather_score * 0.10
            + silhouette_score * 0.08
            + category_score * 0.04
        )

        aesthetic = self._outfit_aesthetic(palette_type, formality_level, outfit_items)
        rationale = self._styling_rationale(
            palette_type,
            aesthetic,
            formality_level,
            weather_suitability,
            metadatas,
        )

        return {
            "palette_type": palette_type,
            "outfit_aesthetic": aesthetic,
            "formality_level": formality_level,
            "weather_suitability": weather_suitability,
            "outfit_cohesion_score": round(max(0.0, min(1.0, cohesion)), 4),
            "styling_rationale": rationale,
        }

    def _assemble_for_anchor(
        self,
        anchor: Dict,
        pools: Sequence[Dict],
        user_prefs: Optional[UserPreferences],
    ) -> List[Dict]:
        selected = [anchor]
        anchor_category = anchor["style_metadata"].category
        desired = self._desired_categories(anchor_category)

        for category in desired:
            candidate = self._best_candidate(category, selected, pools, user_prefs)
            if candidate:
                selected.append(candidate)

        selected.sort(key=lambda entry: self.CATEGORY_PRIORITY.get(entry["style_metadata"].category, 99))
        return selected

    def _best_candidate(
        self,
        category: str,
        selected: Sequence[Dict],
        pools: Sequence[Dict],
        user_prefs: Optional[UserPreferences],
    ) -> Optional[Dict]:
        selected_ids = {entry["item"]["id"] for entry in selected}
        candidates = [
            entry for entry in pools
            if entry["item"]["id"] not in selected_ids
            and entry["style_metadata"].category == category
        ]
        if not candidates:
            return None

        best = None
        best_score = -1.0
        for candidate in candidates:
            trial = list(selected) + [candidate]
            score_data = self.score_outfit(trial, user_prefs)
            pair_score = self._pair_score(selected[-1]["style_metadata"], candidate["style_metadata"])
            score = (
                score_data["outfit_cohesion_score"] * 0.74
                + pair_score * 0.18
                + candidate["ranking_score"] * 0.08
            )
            if score > best_score:
                best = candidate
                best_score = score
        return best

    def _fallback_companion_set(
        self,
        anchor: Dict,
        pools: Sequence[Dict],
        user_prefs: Optional[UserPreferences],
    ) -> List[Dict]:
        selected = [anchor]
        for candidate in pools:
            if candidate["item"]["id"] == anchor["item"]["id"]:
                continue
            trial = selected + [candidate]
            if self.score_outfit(trial, user_prefs)["outfit_cohesion_score"] >= 0.58:
                selected.append(candidate)
            if len(selected) >= 3:
                break
        return selected

    @staticmethod
    def _desired_categories(anchor_category: str) -> List[str]:
        if anchor_category == "top":
            return ["bottom", "outerwear", "shoe", "accessory"]
        if anchor_category == "bottom":
            return ["top", "outerwear", "shoe", "accessory"]
        if anchor_category == "outerwear":
            return ["top", "bottom", "shoe", "accessory"]
        if anchor_category == "shoe":
            return ["top", "bottom", "outerwear", "accessory"]
        if anchor_category == "one_piece":
            return ["outerwear", "shoe", "accessory"]
        return ["top", "bottom", "outerwear", "shoe", "accessory"]

    def _palette_score(self, metadatas: Sequence[ItemStyleMetadata]) -> Tuple[float, str]:
        families = [m.color_family for m in metadatas if m.color_family != "unknown"]
        unique = set(families)
        statement_count = len(unique & self.STATEMENT_FAMILIES)
        if not families:
            return 0.65, "balanced neutral"
        if len(unique) == 1:
            return 1.0, "monochrome"
        # Luxury minimal: only black, white, gray, cream, beige, navy
        luxury_minimal = {"black", "white", "gray", "cream", "beige", "navy"}
        if unique.issubset(luxury_minimal) and len(unique) <= 3:
            return 0.98, "luxury minimal palette"
        if unique.issubset(self.NEUTRAL_FAMILIES):
            return 0.96, "luxury neutrals"
        if unique.issubset(self.EARTH_FAMILIES):
            return 0.90, "earth-tone harmony"
        # Elegant contrast: one neutral + one accent (not both warm and cool)
        if len(unique) == 2 and len(unique & self.NEUTRAL_FAMILIES) == 1:
            accent = (unique - self.NEUTRAL_FAMILIES).pop()
            if accent in self.WARM_FAMILIES or accent in self.COOL_FAMILIES:
                return 0.92, "elegant contrast"
        # Penalize visually noisy combos (3+ non-neutrals, or warm+cool+statement)
        non_neutrals = unique - self.NEUTRAL_FAMILIES
        if len(non_neutrals) >= 3:
            return 0.40, "visually noisy palette"
        if statement_count > 1:
            return 0.38, "clashing statement palette"
        if unique & self.WARM_FAMILIES and unique & self.COOL_FAMILIES and len(non_neutrals) > 1:
            return 0.50, "controlled contrast"
        return 0.68, "balanced contrast"

    @staticmethod
    def _style_consistency_score(outfit_items: Sequence[Dict]) -> float:
        profile_ids = [entry["profile_data"]["profile_index"] for entry in outfit_items]
        if not profile_ids:
            return 0.5
        dominant = max(profile_ids.count(pid) for pid in set(profile_ids))
        return 0.62 + 0.38 * (dominant / len(profile_ids))

    def _formality_score(self, metadatas: Sequence[ItemStyleMetadata]) -> Tuple[float, str]:
        levels = [self.FORMALITY_ORDER.get(m.formality, 1) for m in metadatas]
        if not levels:
            return 0.7, "smart-casual"
        spread = max(levels) - min(levels)
        avg = sum(levels) / len(levels)
        label = "casual" if avg < 0.65 else "formal" if avg > 1.45 else "smart-casual"
        shoe_penalty = 0.0
        outerwear_penalty = 0.0
        accessory_penalty = 0.0
        shoes = [m for m in metadatas if m.category == "shoe"]
        outerwears = [m for m in metadatas if m.category == "outerwear"]
        accessories = [m for m in metadatas if m.category == "accessory"]
        if shoes:
            shoe_penalty = max(abs(self.FORMALITY_ORDER.get(m.formality, 1) - avg) for m in shoes) * 0.16
        if outerwears:
            outerwear_penalty = max(abs(self.FORMALITY_ORDER.get(m.formality, 1) - avg) for m in outerwears) * 0.10
        if accessories:
            accessory_penalty = max(abs(self.FORMALITY_ORDER.get(m.formality, 1) - avg) for m in accessories) * 0.08
        penalty = shoe_penalty + outerwear_penalty + accessory_penalty
        return max(0.35, 1.0 - spread * 0.26 - penalty), label

    def _weather_score(
        self,
        metadatas: Sequence[ItemStyleMetadata],
        user_prefs: Optional[UserPreferences],
    ) -> Tuple[float, str]:
        weather_context = personalization_engine.get_weather_context(user_prefs.location) if user_prefs else "temperate"
        weather_tag = personalization_engine.WEATHER_TAGS.get(weather_context, "temperate_weather")
        matches = [weather_tag in metadata.weather_tags or "variable_weather" in metadata.weather_tags for metadata in metadatas]
        if not matches:
            return 0.75, "temperate"
        score = sum(1 for match in matches if match) / len(matches)
        label_map = {
            "warm_weather": "warm weather",
            "temperate_weather": "temperate weather",
            "cold_weather": "cool weather",
            "variable_weather": "variable weather",
        }
        return 0.58 + score * 0.42, label_map.get(weather_tag, "temperate weather")

    @staticmethod
    def _silhouette_score(metadatas: Sequence[ItemStyleMetadata]) -> float:
        silhouettes = {m.silhouette for m in metadatas}
        fit_types = {getattr(m, 'fit_type', 'regular') for m in metadatas}
        structure_levels = {getattr(m, 'structure_level', 'balanced') for m in metadatas}
        # Penalize wide+wide, reward structured+relaxed or oversized+slim
        if "wide" in silhouettes and len(silhouettes) == 1:
            return 0.68
        if "oversized" in fit_types and "slim" in fit_types:
            return 0.94
        if "structured" in structure_levels and "relaxed" in structure_levels:
            return 0.92
        if len(silhouettes) <= 2:
            return 0.84
        return 0.78

    @staticmethod
    def _category_score(metadatas: Sequence[ItemStyleMetadata]) -> float:
        categories = {m.category for m in metadatas}
        if "one_piece" in categories:
            return 0.82 + min(0.16, (len(categories) - 1) * 0.05)
        has_top_bottom = "top" in categories and "bottom" in categories
        has_finish = bool(categories & {"outerwear", "shoe", "accessory"})
        if has_top_bottom and has_finish:
            return 1.0
        if has_top_bottom:
            return 0.86
        if len(categories) >= 2:
            return 0.72
        return 0.56

    def _compatibility_score(
        self,
        metadatas: Sequence[ItemStyleMetadata],
        user_prefs: Optional[UserPreferences],
    ) -> float:
        if not metadatas:
            return 0.5

        pair_scores = []
        for index, current in enumerate(metadatas):
            for other in metadatas[index + 1:]:
                pair_scores.append(self._pair_score(current, other))

        pair_average = sum(pair_scores) / len(pair_scores) if pair_scores else 0.64
        lifestyle_score = 0.82
        if user_prefs:
            matches = [user_prefs.lifestyle in metadata.lifestyle_tags for metadata in metadatas]
            lifestyle_score = sum(1 for match in matches if match) / len(matches)

        category_bonus = 0.06 if {"top", "bottom"}.issubset({m.category for m in metadatas}) else 0.0
        return max(0.0, min(1.0, pair_average * 0.78 + lifestyle_score * 0.16 + category_bonus))

    def _pair_score(self, first: ItemStyleMetadata, second: ItemStyleMetadata) -> float:
        score = 0.58
        colors = {first.color_family, second.color_family} - {"unknown"}
        if len(colors) <= 1:
            score += 0.22
        elif colors.issubset(self.NEUTRAL_FAMILIES):
            score += 0.20
        elif colors.issubset(self.EARTH_FAMILIES):
            score += 0.16
        elif len(colors - self.NEUTRAL_FAMILIES) == 1:
            score += 0.12
        elif colors & self.WARM_FAMILIES and colors & self.COOL_FAMILIES:
            score -= 0.18

        formality_gap = abs(
            self.FORMALITY_ORDER.get(first.formality, 1)
            - self.FORMALITY_ORDER.get(second.formality, 1)
        )
        score -= formality_gap * 0.10

        if first.aesthetic_family == second.aesthetic_family:
            score += 0.10
        if {first.category, second.category} == {"top", "bottom"}:
            score += 0.08
        if first.category == "shoe" or second.category == "shoe":
            score += 0.06 if formality_gap <= 1 else -0.10
        if first.silhouette == "structured" and second.silhouette == "structured":
            score += 0.04
        if first.silhouette == "wide" and second.silhouette == "wide":
            score -= 0.08

        return max(0.0, min(1.0, score))

    @staticmethod
    def _outfit_aesthetic(palette_type: str, formality_level: str, outfit_items: Sequence[Dict]) -> str:
        profile_names = {
            0: "Urban Streetwear",
            1: "Minimal Neutral Aesthetic",
            2: "Smart Casual Evening",
            3: "Clean Monochrome Style",
            4: "Contemporary Korean Casual",
        }
        profile_ids = [entry["profile_data"]["profile_index"] for entry in outfit_items]
        if palette_type == "monochrome":
            return "Clean Monochrome Style"
        if palette_type in {"luxury neutrals", "earth-tone harmony"}:
            return "Minimal Neutral Aesthetic"
        if formality_level == "formal":
            return "Smart Casual Evening"
        if profile_ids:
            dominant = max(set(profile_ids), key=profile_ids.count)
            return profile_names.get(dominant, "Curated Everyday Styling")
        return "Curated Everyday Styling"

    @staticmethod
    def _styling_rationale(
        palette_type: str,
        aesthetic: str,
        formality_level: str,
        weather_suitability: str,
        metadatas: Sequence[ItemStyleMetadata],
    ) -> str:
        categories = [m.category.replace("_", " ") for m in metadatas]
        category_text = OutfitCompositionEngine._human_join(categories)
        palette_phrase = OutfitCompositionEngine._palette_phrase(palette_type)
        return (
            f"A {formality_level} {aesthetic.lower()} edit with {palette_phrase}. "
            f"The {category_text} work together through balanced proportion and {weather_suitability} layering."
        )

    @staticmethod
    def _palette_phrase(palette_type: str) -> str:
        if palette_type in {"luxury neutrals", "earth-tone harmony"}:
            return palette_type
        article = "an" if palette_type[:1].lower() in {"a", "e", "i", "o", "u"} else "a"
        return f"{article} {palette_type}"

    @staticmethod
    def _human_join(values: Sequence[str]) -> str:
        if not values:
            return "pieces"
        if len(values) == 1:
            return values[0]
        if len(values) == 2:
            return f"{values[0]} and {values[1]}"
        return f"{', '.join(values[:-1])}, and {values[-1]}"

    def _category(self, item_id: str) -> str:
        rules = {
            "outerwear": ["jacket", "coat", "blazer", "cardigan", "shacket", "trench"],
            "bottom": ["jean", "denim", "trouser", "pant", "skirt", "short", "cargo"],
            "shoe": ["shoe", "sneaker", "heel", "boot", "loafer", "sandal"],
            "accessory": ["bag", "belt", "scarf", "watch", "cap", "hat", "jewel"],
            "one_piece": ["dress", "jumpsuit", "romper", "co-ord", "coord"],
            "top": ["top", "shirt", "tee", "tshirt", "blouse", "sweater", "hoodie", "tank"],
        }
        for category, keywords in rules.items():
            if any(keyword in item_id for keyword in keywords):
                return category
        return "unknown"

    def _color_family(self, item_id: str, signature: Dict) -> str:
        keyword_colors = [
            "black", "white", "gray", "grey", "cream", "beige", "navy", "blue",
            "red", "brown", "tan", "olive", "green", "khaki", "rust",
        ]
        for color in keyword_colors:
            if color in item_id:
                return "gray" if color == "grey" else color

        r = float(signature.get("r_mean", 128.0))
        g = float(signature.get("g_mean", 128.0))
        b = float(signature.get("b_mean", 128.0))
        brightness = float(signature.get("brightness", (r + g + b) / 3.0))
        saturation = float(signature.get("saturation", 0.0))

        if saturation < 0.08:
            if brightness < 80:
                return "black"
            if brightness > 205:
                return "white"
            return "gray"
        if b >= r * 1.08 and b >= g:
            return "blue"
        if r >= g * 1.12 and r >= b * 1.12:
            return "red"
        if g >= r and g >= b:
            return "olive" if r > 95 else "green"
        if r > g > b:
            return "tan" if brightness > 145 else "brown"
        return "unknown"

    def _palette_group(self, color_family: str) -> str:
        if color_family in self.NEUTRAL_FAMILIES:
            return "neutral"
        if color_family in self.EARTH_FAMILIES:
            return "earth"
        if color_family in self.WARM_FAMILIES:
            return "warm"
        if color_family in self.COOL_FAMILIES:
            return "cool"
        return "balanced"

    @staticmethod
    def _formality(item_id: str, category: str) -> str:
        if any(key in item_id for key in ["blazer", "trouser", "loafer", "heel", "formal"]):
            return "formal"
        if "shirt" in item_id and category == "top":
            return "smart-casual"
        if any(key in item_id for key in ["jacket", "coat", "white", "black", "navy", "cream"]):
            return "smart-casual"
        if category in {"accessory", "unknown"}:
            return "smart-casual"
        return "casual"

    @staticmethod
    def _weather_tags(item_id: str, category: str, color_family: str) -> List[str]:
        tags = ["temperate_weather", "variable_weather"]
        if category == "outerwear" or any(key in item_id for key in ["wool", "coat", "sweater", "hoodie"]):
            tags.append("cold_weather")
        if category in {"top", "bottom", "shoe", "accessory"} and color_family in {"white", "cream", "beige", "blue"}:
            tags.append("warm_weather")
        if any(key in item_id for key in ["linen", "cotton", "sandal", "short", "tank"]):
            tags.append("warm_weather")
        return sorted(set(tags))

    @staticmethod
    def _lifestyle_tags(formality: str, category: str) -> List[str]:
        if formality == "formal":
            return ["corporate", "other"]
        if formality == "smart-casual":
            return ["corporate", "student", "other"]
        if category == "shoe":
            return ["student", "corporate", "other"]
        return ["student", "other"]

    @staticmethod
    def _silhouette(item_id: str, category: str) -> str:
        if any(key in item_id for key in ["oversized", "wide", "cargo"]):
            return "wide"
        if any(key in item_id for key in ["blazer", "jacket", "coat", "trouser"]):
            return "structured"
        if category in {"top", "bottom"}:
            return "relaxed"
        return "balanced"

    @staticmethod
    def _aesthetic_family(item_id: str, color_family: str, formality: str, category: str) -> str:
        if any(key in item_id for key in ["blazer", "trouser", "loafer", "heel", "formal"]):
            return "tailored"
        if color_family in {"black", "white", "gray", "navy", "cream", "beige"}:
            return "minimal"
        if any(key in item_id for key in ["cargo", "hoodie", "sneaker", "denim", "jean"]):
            return "casual"
        if formality == "formal" or category == "outerwear":
            return "polished"
        return "versatile"


outfit_composition_engine = OutfitCompositionEngine()
