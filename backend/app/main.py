from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import families, learning, media
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title="AMADIL Tutor API",
    version="0.1.0",
    description="Guide-never-answer AI math tutor — Egypt, English-stream preparatory mathematics.",
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(families.router)
app.include_router(learning.router)
app.include_router(media.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "env": settings.env, "llm_provider": settings.llm_provider}
