from __future__ import annotations

from typing import Optional, Dict, Any

from metadata.recommendation_metadata import StyleProfile


class StylistWriter:
    """
    Generates concise premium stylist copy for recommendation cards.
    Supports both generic and personalized descriptions based on user preferences.
    """

    @staticmethod
    def build_title(rank: int, aesthetic: str) -> str:
        return f"Look {rank}: {aesthetic}"

    @staticmethod
    def build_description(profile: StyleProfile, confidence_percent: int) -> str:
        """Premium, editorial, and varied stylist copy."""
        import random
        templates = {
            "Urban Streetwear": [
                "City energy, styled with intention. Layered silhouettes and a modern edge for effortless confidence.",
                "A directional street edit—clean lines, bold attitude, and a sense of movement.",
                "Urban polish meets relaxed layering. This look channels downtown cool with a curated finish.",
            ],
            "Minimal Neutral Aesthetic": [
                "Quiet luxury, distilled. Tonal harmony and sculpted lines create a sense of calm refinement.",
                "Minimalism elevated: subtle contrasts, premium textures, and a serene, editorial mood.",
                "A study in restraint—neutral layers, clean tailoring, and understated sophistication.",
            ],
            "Smart Casual Evening": [
                "Tailored ease for the evening. Polished, poised, and ready for any refined occasion.",
                "Effortless structure and subtle shine—this look transitions seamlessly from day to night.",
                "A modern take on evening dressing: sharp lines, soft textures, and a confident silhouette.",
            ],
            "Clean Monochrome Style": [
                "Monochrome, reimagined. Tonal depth and crisp layering for a quietly bold statement.",
                "A sleek, unified palette—each piece amplifies the next for a premium, editorial finish.",
                "Precision in every layer. This look is all about clean contrast and modern clarity.",
            ],
            "Contemporary Korean Casual": [
                "Soft structure, relaxed volume. A fresh, trend-aware edit with subtle sophistication.",
                "Modern Korean influence: gentle layering, airy lines, and a sense of ease.",
                "Current, comfortable, and quietly directional—this look balances softness with style.",
            ],
        }
        options = templates.get(
            profile.aesthetic,
            [f"A polished {profile.aesthetic.lower()} look with a {profile.fashion_mood.lower()} mood."]
        )
        return random.choice(options)

    @staticmethod
    def build_personalized_description(
        profile: StyleProfile,
        confidence_percent: int,
        user_context: Dict[str, str],
    ) -> str:
        """
        Generate personalized, editorial stylist copy using user preferences context.
        """
        import random
        style_desc = user_context.get('style_desc', 'sophisticated')
        lifestyle_desc = user_context.get('lifestyle_desc', 'curated')
        weather_desc = user_context.get('weather_desc', 'your climate')
        location = user_context.get('location', 'your city')
        lifestyle = user_context.get('lifestyle', 'daily')

        templates = {
            "Urban Streetwear": [
                f"A {style_desc} city edit—layered for movement, finished for confidence.",
                f"Modern streetwear, tuned to your {lifestyle_desc} rhythm in {location}.",
                f"Urban attitude, styled for {weather_desc} and your {lifestyle} pace.",
            ],
            "Minimal Neutral Aesthetic": [
                f"Clean, tonal, and refined—luxury for your {lifestyle_desc} wardrobe.",
                f"Minimalism, elevated for {weather_desc} and your {style_desc} taste.",
                f"A serene, neutral edit—crafted for {location} sophistication.",
            ],
            "Smart Casual Evening": [
                f"Effortless polish for {lifestyle_desc} evenings in {location}.",
                f"Tailored ease, perfect for {weather_desc} and your {style_desc} mood.",
                f"A modern take on evening style—refined for your {lifestyle} life.",
            ],
            "Clean Monochrome Style": [
                f"A sleek, tonal look—restrained and premium for {weather_desc}.",
                f"Monochrome clarity, styled for {location} and your {style_desc} sensibility.",
                f"Precision layering, perfect for your {lifestyle_desc} routine.",
            ],
            "Contemporary Korean Casual": [
                f"Soft structure, relaxed volume—current and comfortable for {weather_desc}.",
                f"Modern Korean influence, styled for {location} and your {lifestyle} days.",
                f"A trend-aware edit—gentle layering for your {style_desc} approach.",
            ],
        }

        options = templates.get(
            profile.aesthetic,
            [f"A polished {profile.aesthetic.lower()} edit for your {style_desc} style in {location}."]
        )
        return random.choice(options)


stylist_writer = StylistWriter()
