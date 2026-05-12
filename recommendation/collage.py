from __future__ import annotations

from pathlib import Path
from typing import Dict, List

from collage.premium_collage import premium_collage_builder


class OutfitCollageGenerator:
    """
    Creates a simple 2x2 outfit collage from recommendation cards.
    """

    def create_collage(self, recommendation_cards: List[Dict], output_path: Path) -> Dict:
        return premium_collage_builder.build(recommendation_cards, output_path)


outfit_collage_generator = OutfitCollageGenerator()
