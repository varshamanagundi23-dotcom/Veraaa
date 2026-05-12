from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
UPLOADS_DIR = BASE_DIR / "uploads"
CATALOG_DIR = UPLOADS_DIR / "catalog"
COLLAGES_DIR = UPLOADS_DIR / "collages"

# CLIP model preset used for quick, practical MVP inference.
CLIP_MODEL_NAME = "ViT-B-32"
CLIP_PRETRAINED = "laion2b_s34b_b79k"
