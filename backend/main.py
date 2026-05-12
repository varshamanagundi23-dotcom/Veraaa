from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router as stylist_router


app = FastAPI(
    title="VÉRA AI Stylist API",
    description="MVP backend for clothing similarity and styled outfit recommendations.",
    version="1.0.0",
)

# Allow frontend apps to call this API during local development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stylist_router, prefix="/api/v1", tags=["AI Stylist"])


@app.get("/health")
def health_check() -> dict:
    return {"status": "ok", "service": "vera-ai-stylist"}
