from __future__ import annotations

from pathlib import Path
from typing import Iterable, List

import cv2
import numpy as np
import open_clip
import torch
from PIL import Image

from backend.config import CLIP_MODEL_NAME, CLIP_PRETRAINED


class ClipEmbeddingGenerator:
    """
    CLIP integration module for clothing image embeddings.
    Uses pretrained CLIP weights and PyTorch inference only.
    """

    def __init__(self) -> None:
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model, _, self.preprocess = open_clip.create_model_and_transforms(
            CLIP_MODEL_NAME, pretrained=CLIP_PRETRAINED
        )
        self.model = self.model.to(self.device).eval()

    @staticmethod
    def _enhance_clothing_image(image: Image.Image) -> Image.Image:
        # Lightweight denoising helps stabilize embeddings for noisy photos.
        rgb_array = np.array(image.convert("RGB"))
        bgr = cv2.cvtColor(rgb_array, cv2.COLOR_RGB2BGR)
        denoised = cv2.fastNlMeansDenoisingColored(bgr, None, 3, 3, 7, 21)
        enhanced_rgb = cv2.cvtColor(denoised, cv2.COLOR_BGR2RGB)
        return Image.fromarray(enhanced_rgb)

    def generate_embedding(self, image_path: Path) -> List[float]:
        image = Image.open(image_path).convert("RGB")
        enhanced = self._enhance_clothing_image(image)
        image_tensor = self.preprocess(enhanced).unsqueeze(0).to(self.device)

        with torch.no_grad():
            features = self.model.encode_image(image_tensor)
            features = features / features.norm(dim=-1, keepdim=True)

        return features.squeeze(0).cpu().numpy().astype(np.float32).tolist()

    def generate_embeddings(self, image_paths: Iterable[Path]) -> List[List[float]]:
        return [self.generate_embedding(path) for path in image_paths]

    # Backward-compatible alias used by existing API/recommendation modules.
    def encode_image(self, image_path: Path) -> List[float]:
        return self.generate_embedding(image_path)


clip_embedding_generator = ClipEmbeddingGenerator()
