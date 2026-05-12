"""
Personalization engine that uses user preferences to enhance recommendations.

Applies lifestyle/style/care filters and generates personalized descriptions.
"""

from __future__ import annotations

from typing import List, Dict, Tuple, Optional, Any

from metadata.user_preferences import UserPreferences


class PersonalizationEngine:
    """
    Applies user preferences to recommendation scoring and filtering.
    
    - Filters outfits based on care restrictions
    - Adjusts confidence/styling based on lifestyle match
    - Generates personalized descriptions
    """

    # Lifestyle → aesthetic preferences mapping
    LIFESTYLE_AESTHETICS = {
        'student': ['Urban Streetwear', 'Contemporary Korean Casual', 'Minimal Neutral Aesthetic'],
        'corporate': ['Smart Casual Evening', 'Clean Monochrome Style', 'Minimal Neutral Aesthetic'],
        'other': ['Urban Streetwear', 'Contemporary Korean Casual', 'Smart Casual Evening'],
    }

    # Style → aesthetic mapping (primary signal)
    STYLE_AESTHETICS = {
        'casual': ['Urban Streetwear', 'Contemporary Korean Casual'],
        'elegant': ['Clean Monochrome Style', 'Smart Casual Evening'],
        'trendy': ['Urban Streetwear', 'Contemporary Korean Casual'],
        'minimal': ['Minimal Neutral Aesthetic', 'Clean Monochrome Style'],
    }

    # Weather context based on location (simplified, no heavy APIs)
    WEATHER_PATTERNS = {
        # Hot climates
        'mumbai': 'tropical_hot',
        'delhi': 'tropical_hot',
        'bangalore': 'tropical_warm',
        'bangkok': 'tropical_hot',
        'dubai': 'desert_hot',
        
        # Temperate/Cool
        'london': 'temperate',
        'paris': 'temperate',
        'tokyo': 'temperate',
        'seoul': 'cool',
        'new york': 'variable',
        'toronto': 'cool',
        'moscow': 'cold',
        'singapore': 'tropical_hot',
        'berlin': 'cool',
    }

    WEATHER_TAGS = {
        'tropical_hot': 'warm_weather',
        'tropical_warm': 'warm_weather',
        'desert_hot': 'warm_weather',
        'temperate': 'temperate_weather',
        'cool': 'cold_weather',
        'cold': 'cold_weather',
        'variable': 'variable_weather',
    }

    def __init__(self) -> None:
        pass
    def should_filter_outfit(
        self, 
        outfit_id: str,
        prefs: UserPreferences,
        outfit_metadata: Optional[Dict] = None
    ) -> bool:
        """
        Returns True if outfit should be filtered out based on restrictions.
        
        Currently uses outfit_id patterns as proxy for metadata.
        In production, would check actual outfit metadata.
        """
        outfit_id_lower = outfit_id.lower()
        metadata = outfit_metadata or {}
        
        sleeve_type = metadata.get('sleeve_type', '').lower()
        outfit_length = metadata.get('outfit_length', '').lower()
        
        # Filter sleeveless if disabled
        if prefs.avoid_sleeveless:
            if 'sleeveless' in sleeve_type or any(x in outfit_id_lower for x in ['sleeveless', 'tank', 'halter']):
                return True
        
        # Filter short outfits if disabled
        if prefs.avoid_short_outfits:
            if 'short' in outfit_length or 'mini' in outfit_length or any(x in outfit_id_lower for x in ['short', 'mini', 'shorts']):
                return True
        
        return False

    def get_aesthetics_for_user(self, prefs: UserPreferences) -> List[str]:
        """
        Returns list of aesthetics ranked by user preference.
        Combines lifestyle + style signals.
        """
        # Primary: style preference aesthetics
        style_aesthetics = self.STYLE_AESTHETICS.get(prefs.style, [])
        
        # Secondary: lifestyle aesthetics
        lifestyle_aesthetics = self.LIFESTYLE_AESTHETICS.get(prefs.lifestyle, [])
        
        # Combine and deduplicate while preserving order
        combined = style_aesthetics + [a for a in lifestyle_aesthetics if a not in style_aesthetics]
        return combined[:3]  # Top 3 preferred aesthetics

    def get_weather_context(self, location: str) -> str:
        """Get simplified weather pattern for location."""
        location_lower = location.lower().strip()
        return self.WEATHER_PATTERNS.get(location_lower, 'temperate')

    def calculate_personalized_score(
        self,
        clip_similarity: float,
        outfit_id: str,
        prefs: UserPreferences,
        outfit_metadata: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        Calculates a weighted personalized score and match details.
        
        Formula:
        final_score = clip_similarity * 0.5 + style_match * 0.2 + 
                     lifestyle_match * 0.15 + weather_match * 0.1 + comfort_match * 0.05
        """
        metadata = outfit_metadata or {}
        
        # 1. Style Match (0.0 to 1.0)
        preferred_aesthetics = self.get_aesthetics_for_user(prefs)
        outfit_aesthetic = metadata.get('aesthetic', '')
        
        # Fallback to ID pattern if metadata is missing
        if not outfit_aesthetic:
            for aes in preferred_aesthetics:
                if aes.lower() in outfit_id.lower():
                    outfit_aesthetic = aes
                    break
        
        style_match = 0.0
        if outfit_aesthetic in preferred_aesthetics:
            # Scale based on rank in preferences
            style_match = 1.0 if outfit_aesthetic == preferred_aesthetics[0] else 0.7
        
        # 2. Lifestyle Match (0.0 to 1.0)
        outfit_lifestyles = metadata.get('lifestyle', [])
        if not outfit_lifestyles:
            # Heuristic match based on aesthetics if specific lifestyle tags missing
            lifestyle_aesthetics = self.LIFESTYLE_AESTHETICS.get(prefs.lifestyle, [])
            lifestyle_match = 1.0 if outfit_aesthetic in lifestyle_aesthetics else 0.4
        else:
            lifestyle_match = 1.0 if prefs.lifestyle in outfit_lifestyles else 0.3
        
        # 3. Weather Match (0.0 to 1.0)
        weather_context = self.get_weather_context(prefs.location)
        outfit_weather = metadata.get('weather_suitability', [])
        if not outfit_weather:
            weather_match = 0.8  # Neutral fallback for missing metadata
        else:
            weather_match = 1.0 if weather_context in outfit_weather else 0.5
        
        # 4. Comfort Match (0.0 to 1.0)
        # This is a proxy for how well the outfit respects user's negative preferences
        is_filtered = self.should_filter_outfit(outfit_id, prefs, metadata)
        comfort_match = 0.0 if is_filtered else 1.0
        
        # Final weighted score calculation
        final_score = (
            clip_similarity * 0.5 +
            style_match * 0.2 +
            lifestyle_match * 0.15 +
            weather_match * 0.1 +
            comfort_match * 0.05
        )
        
        return {
            "confidence_score": round(final_score * 100, 1),
            "style_match": f"{int(style_match * 100)}%",
            "weather_match": f"{int(weather_match * 100)}%",
            "lifestyle_match": f"{int(lifestyle_match * 100)}%",
            "comfort_compatible": comfort_match > 0.5,
            "style_tags": metadata.get('style_tags', [outfit_aesthetic]) if outfit_aesthetic else ["Versatile"]
        }

    def personalize_recommendations(
        self,
        recommendations: List[Dict],
        user_prefs: UserPreferences
    ) -> List[Dict]:
        """Enrich and re-rank recommendations based on user preferences."""
        # Apply hard filters first
        filtered = self.filter_recommendations(recommendations, user_prefs)
        
        personalized = []
        for rec in filtered:
            match_data = self.calculate_personalized_score(
                clip_similarity=rec.get('similarity', 0.5),
                outfit_id=rec['id'],
                prefs=user_prefs,
                outfit_metadata=rec.get('metadata')
            )
            # Merge personalization metrics into the recommendation object
            personalized.append({**rec, **match_data})
            
        # Re-sort by final confidence score
        personalized.sort(key=lambda x: x['confidence_score'], reverse=True)
        return personalized

    def calculate_aesthetic_affinity(
        self,
        outfit_aesthetic: str,
        user_prefs: UserPreferences
    ) -> float:
        """
        Calculate how well outfit aesthetic matches user preferences.
        Returns 0.0 to 1.0 boost factor.
        """
        preferred = self.get_aesthetics_for_user(user_prefs)
        
        if outfit_aesthetic in preferred:
            # Highest boost for top preference
            return 0.15 if outfit_aesthetic == preferred[0] else 0.08
        
        return 0.0  # No boost for non-preferred aesthetics

    def boost_recommendation_score(
        self,
        base_score: float,
        outfit_aesthetic: str,
        user_prefs: UserPreferences,
    ) -> float:
        """Apply a small preference boost without overwhelming visual similarity."""
        affinity = self.calculate_aesthetic_affinity(outfit_aesthetic, user_prefs)
        weather = self.get_weather_context(user_prefs.location)
        weather_boost = 0.02 if weather in {"temperate", "cool", "variable"} else 0.0
        return base_score + affinity + weather_boost

    def get_personalized_context(
        self,
        prefs: UserPreferences
    ) -> Dict[str, str]:
        """Generate context variables for personalized descriptions."""
        weather = self.get_weather_context(prefs.location)
        
        context = {
            'location': prefs.location,
            'lifestyle': prefs.lifestyle,
            'style': prefs.style,
            'weather': weather,
        }
        
        # Add lifestyle descriptor
        lifestyle_desc = {
            'student': 'social and campus-ready',
            'corporate': 'professional and office-suited',
            'other': 'creative and expressive',
        }
        context['lifestyle_desc'] = lifestyle_desc.get(prefs.lifestyle, 'everyday')
        
        # Add style descriptor
        style_desc = {
            'casual': 'relaxed and approachable',
            'elegant': 'refined and sophisticated',
            'trendy': 'fashion-forward and contemporary',
            'minimal': 'clean and understated',
        }
        context['style_desc'] = style_desc.get(prefs.style, 'versatile')
        
        # Add weather descriptor
        weather_desc = {
            'tropical_hot': 'warm climate',
            'tropical_warm': 'warm tropical',
            'desert_hot': 'hot and sunny',
            'temperate': 'temperate weather',
            'cool': 'cooler climate',
            'cold': 'cold weather',
            'variable': 'variable weather',
        }
        context['weather_desc'] = weather_desc.get(weather, 'any weather')
        
        return context

    def filter_recommendations(
        self,
        recommendations: List[Dict],
        user_prefs: UserPreferences,
    ) -> List[Dict]:
        """
        Filter recommendations based on user restrictions.
        Returns filtered list.
        """
        filtered = []
        for rec in recommendations:
            if not self.should_filter_outfit(rec['id'], user_prefs):
                filtered.append(rec)
        
        return filtered


# Global instance
personalization_engine = PersonalizationEngine()
