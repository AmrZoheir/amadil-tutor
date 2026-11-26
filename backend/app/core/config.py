"""Runtime configuration. All values can be overridden with TUTOR_* environment variables or backend/.env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="TUTOR_", extra="ignore")

    env: str = "dev"
    database_url: str = "postgresql+psycopg://tutor:tutor@localhost:5432/tutor"

    # Model gateway (§4.1): one hosted provider, a second as fallback. "fake" needs no key.
    llm_provider: str = "fake"  # fake | anthropic
    llm_fallback_provider: str | None = None
    llm_model: str = "claude-sonnet-5-5"
    llm_max_tokens: int = 400
    anthropic_api_key: str | None = None

    content_dir: Path = REPO_ROOT / "content" / "items"
    content_root: Path = REPO_ROOT / "content"
    prompts_dir: Path = Path(__file__).resolve().parents[1] / "prompts"

    # RAG (§8 Retrieval and verification)
    rag_index_dir: Path = REPO_ROOT / "content" / "rag_index"
    rag_figures_dir: Path = REPO_ROOT / "content" / "rag_index" / "figures"
    rag_sources_manifest: Path = REPO_ROOT / "content" / "sources" / "sources.yaml"
    rag_embedder: str = "hashing"  # hashing (offline, dev) | voyage
    rag_embedding_dim: int = 1024
    voyage_api_key: str | None = None
    voyage_model: str = "voyage-3"
    rag_captioner: str = "context"  # context (offline) | anthropic (vision)
    rag_top_k: int = 3

    # Free plan (§11) — configuration, not code, so it can be tuned in the beta.
    free_plan_weekly_sessions: int = 3
    free_plan_topic_cap: int = 1

    # Cost control (§10)
    per_student_daily_token_cap: int = 60_000

    # Engagement / pacing (§6)
    break_after_minutes: float = 25.0

    cors_origins: list[str] = ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
