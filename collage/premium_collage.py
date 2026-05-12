from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image, ImageDraw, ImageOps


class PremiumCollageBuilder:
    """
    Builds visually polished outfit collages with adaptive grid sizing.
    """

    def build(self, recommendation_cards: List[Dict], output_path: Path) -> Dict:
        if not recommendation_cards:
            raise ValueError("No recommendations to create collage.")

        cards = recommendation_cards[:4]
        collage_items = self._collage_items(cards)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        if len(collage_items) > 1:
            return self._build_editorial_outfit(collage_items, output_path)

        cols, rows = self._grid_dimensions(len(collage_items))
        card_w, card_h = 360, 360
        gap = 28
        margin = 32
        header_h = 92

        canvas_w = margin * 2 + cols * card_w + (cols - 1) * gap
        canvas_h = margin * 2 + header_h + rows * card_h + (rows - 1) * gap + rows * 32

        canvas = Image.new("RGB", (canvas_w, canvas_h), color=(248, 248, 248))
        draw = ImageDraw.Draw(canvas)
        draw.text((margin, 18), "VERA - Premium AI Stylist Collage", fill=(18, 18, 18))
        draw.text((margin, 50), "Balanced curated outfit composition", fill=(78, 78, 78))

        for idx, item in enumerate(collage_items):
            col = idx % cols
            row = idx // cols

            x = margin + col * (card_w + gap)
            y = margin + header_h + row * (card_h + gap + 34)

            image = Image.open(item["image_path"]).convert("RGB")
            fitted = ImageOps.contain(image, (card_w - 36, card_h - 36), Image.Resampling.LANCZOS)
            tile = Image.new("RGB", (card_w, card_h), color=(252, 252, 252))
            paste_x = (card_w - fitted.width) // 2
            paste_y = (card_h - fitted.height) // 2
            tile.paste(fitted, (paste_x, paste_y))
            canvas.paste(tile, (x, y))

            # Clean card border and label area for polished demos.
            draw.rectangle((x, y, x + card_w, y + card_h), outline=(218, 218, 218), width=2)
            draw.text((x + 10, y + card_h + 8), item["label"][:40], fill=(30, 30, 30))

        canvas.save(output_path, quality=94)

        return {
            "path": str(output_path),
            "width": canvas_w,
            "height": canvas_h,
            "layout": f"{rows}x{cols}",
            "items_used": len(collage_items),
            "gap": gap,
            "margin": margin,
        }

    def _build_editorial_outfit(self, collage_items: List[Dict], output_path: Path) -> Dict:
        # Premium editorial: more margin/gap, subtle layering, anchor dominance, elegant spacing
        canvas_w, canvas_h = 1000, 1000
        margin = 64
        gap = 36
        header_h = 110
        canvas = Image.new("RGB", (canvas_w, canvas_h), color=(248, 248, 246))
        draw = ImageDraw.Draw(canvas)
        draw.text((margin, 32), "VERA - Curated Outfit", fill=(18, 18, 18))
        draw.text((margin, 68), "Editorial palette, proportion, and luxury hierarchy", fill=(82, 82, 78))

        positions = self._editorial_positions_refined(len(collage_items), margin, header_h, gap)
        anchor_idx = 0  # visually dominant anchor is first
        z_order = list(range(len(collage_items)))
        # Layer: outerwear behind, anchor first, accessories in front
        for idx in z_order:
            item = collage_items[idx]
            x, y, w, h = positions[idx]
            tile = Image.new("RGB", (w, h), color=(252, 252, 250))
            image = Image.open(item["image_path"]).convert("RGB")
            max_w, max_h = self._category_bounds_refined(item["category"], w, h, anchor=(idx==anchor_idx))
            fitted = ImageOps.contain(image, (max_w, max_h), Image.Resampling.LANCZOS)
            paste_x = (w - fitted.width) // 2
            paste_y = (h - fitted.height) // 2
            # Subtle offset for layering: outerwear behind, accessories in front
            if item["category"] == "outerwear":
                paste_y += 10
                paste_x -= 8
            if item["category"] == "accessory":
                paste_y -= 8
                paste_x += 8
            tile.paste(fitted, (paste_x, paste_y))

            # Anchor piece: slight shadow for visual dominance
            if idx == anchor_idx:
                shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                shadow_draw = ImageDraw.Draw(shadow)
                shadow_draw.ellipse([(8, 8), (w-8, h-8)], fill=(0,0,0,32))
                canvas.paste(shadow, (x-4, y-4), shadow)

            canvas.paste(tile, (x, y))
            draw.rectangle((x, y, x + w, y + h), outline=(224, 222, 216), width=1)
            draw.text((x + 18, y + h + 10), item["label"][:34], fill=(42, 42, 40))

        canvas.save(output_path, quality=94)
        return {
            "path": str(output_path),
            "width": canvas_w,
            "height": canvas_h,
            "layout": "editorial-outfit",
            "items_used": len(collage_items),
            "gap": gap,
            "margin": margin,
        }

    @staticmethod
    def _category_bounds_refined(category: str, width: int, height: int, anchor: bool = False) -> Tuple[int, int]:
        # Reduce shoe/accessory scale, anchor is slightly larger
        base = {
            "shoe": 0.48,
            "accessory": 0.44,
            "bottom": 0.80,
            "top": 0.86,
            "outerwear": 0.84,
            "one_piece": 0.92,
        }.get(category, 0.80)
        if anchor:
            base += 0.08
        return int(width * base), int(height * base)

    @staticmethod
    def _editorial_positions_refined(item_count: int, margin: int, header_h: int, gap: int) -> List[Tuple[int, int, int, int]]:
        # Centered, more breathing room, elegant overlap
        top = margin + header_h
        center_x = 500
        if item_count == 2:
            return [
                (center_x - 220, top, 420, 600),
                (center_x + 40, top + 60, 340, 440),
            ]
        if item_count == 3:
            return [
                (center_x - 240, top, 400, 540),
                (center_x + 60, top, 340, 480),
                (center_x - 80, top + 600, 340, 220),
            ]
        # Default: 4 items, grid with overlap
        return [
            (center_x - 260, top, 380, 400),
            (center_x + 40, top, 340, 380),
            (center_x - 260, top + 440, 340, 260),
            (center_x + 60, top + 420, 340, 260),
        ][:item_count]

    @staticmethod
    def _collage_items(recommendation_cards: List[Dict]) -> List[Dict]:
        primary = recommendation_cards[0]
        outfit_paths = primary.get("outfit_image_paths") or [primary["image_path"]]
        categories = primary.get("outfit_categories") or []

        if len(outfit_paths) > 1:
            return [
                {
                    "image_path": path,
                    "category": categories[idx] if idx < len(categories) else "piece",
                    "label": categories[idx].replace("_", " ").title() if idx < len(categories) else "Outfit Piece",
                }
                for idx, path in enumerate(outfit_paths[:6])
            ]

        return [
            {
                "image_path": card["image_path"],
                "category": "look",
                "label": card.get("title", "Curated Look"),
            }
            for card in recommendation_cards[:4]
        ]

    @staticmethod
    def _editorial_positions(item_count: int, margin: int, header_h: int, gap: int) -> List[Tuple[int, int, int, int]]:
        top = margin + header_h
        if item_count == 2:
            return [(margin, top, 396, 570), (478, top + 54, 396, 470)]
        if item_count == 3:
            return [(margin, top, 390, 520), (482, top, 390, 520), (266, top + 560, 390, 190)]
        return [
            (margin, top, 390, 376),
            (482, top, 390, 376),
            (margin, top + 420, 390, 280),
            (482, top + 420, 390, 280),
        ][:item_count]

    @staticmethod
    def _category_bounds(category: str, width: int, height: int) -> Tuple[int, int]:
        scale = {
            "shoe": 0.58,
            "accessory": 0.52,
            "bottom": 0.82,
            "top": 0.88,
            "outerwear": 0.88,
            "one_piece": 0.92,
        }.get(category, 0.82)
        return int(width * scale), int(height * scale)

    @staticmethod
    def _grid_dimensions(item_count: int) -> Tuple[int, int]:
        if item_count <= 1:
            return 1, 1
        if item_count == 2:
            return 2, 1
        cols = 2
        rows = int(math.ceil(item_count / cols))
        return cols, rows


premium_collage_builder = PremiumCollageBuilder()
