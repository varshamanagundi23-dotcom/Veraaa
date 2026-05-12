from __future__ import annotations

from ai_engine.clip_embedding import ClipEmbeddingGenerator, clip_embedding_generator


# Keep older imports working while using the new dedicated module.
ClipService = ClipEmbeddingGenerator
clip_service = clip_embedding_generator
