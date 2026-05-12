"""
User preference management for personalized recommendations.

Stores and retrieves onboarding assessment data that guides recommendation personalization.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Optional, Dict, Any


@dataclass(frozen=True)
class UserPreferences:
    """Immutable user preference structure matching frontend UserPreferences."""
    
    location: str
    lifestyle: str  # 'student', 'corporate', 'other'
    style: str      # 'casual', 'elegant', 'trendy', 'minimal'
    avoid_sleeveless: bool = False
    avoid_short_outfits: bool = False

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> UserPreferences:
        """Parse preferences from frontend data."""
        restrictions = data.get('restrictions', {})
        return cls(
            location=data.get('location', ''),
            lifestyle=data.get('lifestyle', 'corporate'),
            style=data.get('style', 'elegant'),
            avoid_sleeveless=not restrictions.get('sleevelessAllowed', True),
            avoid_short_outfits=not restrictions.get('shortOutfitsAllowed', True),
        )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return asdict(self)


class UserPreferenceManager:
    """
    In-memory manager for user preferences.
    In production, this would be backed by a database.
    """

    def __init__(self) -> None:
        # email -> UserPreferences mapping
        self._preferences: Dict[str, UserPreferences] = {}

    def set_preferences(self, email: str, prefs: UserPreferences) -> None:
        """Store user preferences."""
        self._preferences[email] = prefs

    def get_preferences(self, email: Optional[str]) -> Optional[UserPreferences]:
        """Retrieve user preferences, returns None if not set."""
        if not email:
            return None
        return self._preferences.get(email)

    def has_preferences(self, email: Optional[str]) -> bool:
        """Check if user has completed onboarding."""
        return email is not None and email in self._preferences

    def clear(self) -> None:
        """Clear all preferences (for testing)."""
        self._preferences.clear()


# Global instance
preference_manager = UserPreferenceManager()
