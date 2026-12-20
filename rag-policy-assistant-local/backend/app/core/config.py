from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # OpenAI (standard, not Azure)
    openai_api_key: str
    openai_embedding_model: str = "text-embedding-3-small"

    # Groq (free LLM)
    groq_api_key: str
    groq_chat_model: str = "openai/gpt-oss-120b"

    # ChromaDB (local)
    chroma_persist_path: str = "./chroma_db"
    chroma_collection_name: str = "policy_chunks"

    # Simple API key auth (replaces Azure AD)
    api_secret_key: str

    # Comma-separated list of browser origins allowed to call the API
    allowed_origins: str = "http://localhost:5173"

    # Per-client request limit on /api/chat (0 disables)
    rate_limit_per_minute: int = 20

    # Set true only behind a reverse proxy (Render, Railway, ...) that appends the client IP to X-Forwarded-For
    trust_proxy: bool = False

    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
