# VÉRA AI Stylist Backend (MVP)

This backend provides:
- Clothing image upload
- CLIP embedding generation
- Similarity-based outfit recommendation
- Styled recommendation cards
- Outfit collage output

## Required folder layout

Place these folders at project root (`Vera 3.0`):

- `backend/` -> FastAPI app bootstrap and config
- `ai_engine/` -> CLIP model loading and embedding logic
- `recommendation/` -> Similarity ranking and collage creation
- `api/` -> API routes and response schemas
- `uploads/` -> Runtime uploaded images
  - `uploads/catalog/` -> Put known outfit images here
  - `uploads/collages/` -> Generated collage output

## Local run

1. Create virtual environment
2. Install dependencies from `requirements.txt`
3. Start API server

Example:

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8000
```

## API endpoints

- `GET /health`
- `POST /api/v1/upload` (multipart form-data field: `file`)
- `POST /api/v1/catalog/refresh`
- `POST /api/v1/recommend?top_k=5` (multipart form-data field: `file`)

## Basic flow

1. Add wardrobe/outfit sample images to `uploads/catalog`
2. Call `POST /api/v1/catalog/refresh`
3. Send new clothing image to `POST /api/v1/recommend`
4. Receive recommendation cards + generated collage path
