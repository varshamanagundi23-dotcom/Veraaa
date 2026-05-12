from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class StyleProfile:
    aesthetic: str
    fashion_mood: str
    outfit_category: str
    subtitle: str
    style_tags: List[str]


STYLE_PROFILES: List[StyleProfile] = [
    StyleProfile(
        aesthetic="Urban Streetwear",
        fashion_mood="Confident and dynamic",
        outfit_category="Street Casual",
        subtitle="Layered city-ready styling with statement balance",
        style_tags=["streetwear", "layered", "youthful"],
    ),
    StyleProfile(
        aesthetic="Minimal Neutral Aesthetic",
        fashion_mood="Calm and refined",
        outfit_category="Minimal Casual",
        subtitle="Clean silhouettes with modern neutral harmony",
        style_tags=["minimal", "neutral", "clean"],
    ),
    StyleProfile(
        aesthetic="Smart Casual Evening",
        fashion_mood="Polished and social",
        outfit_category="Smart Casual",
        subtitle="Tailored casual pieces suited for evening settings",
        style_tags=["smart-casual", "evening", "elegant"],
    ),
    StyleProfile(
        aesthetic="Clean Monochrome Style",
        fashion_mood="Sharp and sleek",
        outfit_category="Monochrome",
        subtitle="Single-tone coordination with premium visual depth",
        style_tags=["monochrome", "sleek", "balanced"],
    ),
    StyleProfile(
        aesthetic="Contemporary Korean Casual",
        fashion_mood="Soft and trendy",
        outfit_category="Contemporary Casual",
        subtitle="Relaxed proportions with modern Korean-inspired details",
        style_tags=["k-style", "modern", "soft-structured"],
    ),
]
