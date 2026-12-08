from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # OpenAI (standard, not Azure)
    openai_api_key: str
    openai_embedding_model: str = "text-embedding-3-small"

    # Groq (free LLM)
    groq_api_key: str
    groq_chat_model: str = "llama-3.3-70b-versatile"

    # ChromaDB (local)
    chroma_persist_path: str = "./chroma_db"
    chroma_collection_name: str = "policy_chunks"

    # Simple API key auth (replaces Azure AD)
    api_secret_key: str

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
