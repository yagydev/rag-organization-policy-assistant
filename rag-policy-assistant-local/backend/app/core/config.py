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

    # Optional limited codes: "code-one:Compliance,Risk;code-two:Customer Support".
    # They read General plus the listed departments. api_secret_key reads everything.
    department_access_codes: str = ""

    # Local development only: let requests without an access code through. It is ignored unless every
    # allowed origin is on this machine, so a hosted deployment keeps asking for the code.
    open_access: bool = False

    # Comma-separated list of browser origins allowed to call the API
    allowed_origins: str = "http://localhost:5173"

    # Per-client request limit on /api/chat (0 disables)
    rate_limit_per_minute: int = 20

    # Set true only behind a reverse proxy (Render, Railway, ...) that appends the client IP to X-Forwarded-For
    trust_proxy: bool = False

    @property
    def access_codes(self) -> dict[str, frozenset[str]]:
        codes = {}
        for entry in filter(str.strip, self.department_access_codes.split(";")):
            code, separator, departments = entry.partition(":")
            if not separator or len(code.strip()) < 16:
                raise ValueError("Each DEPARTMENT_ACCESS_CODES entry needs a code of 16+ characters and ':'")
            codes[code.strip()] = frozenset(d.strip() for d in departments.split(",") if d.strip())
        return codes

    @property
    def open_access_active(self) -> bool:
        def local(origin: str) -> bool:
            return any(origin == host or origin.startswith(host + ":") for host in ("http://localhost", "http://127.0.0.1"))

        origins = self.allowed_origins_list
        return self.open_access and bool(origins) and all(local(o) for o in origins)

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
settings.access_codes  # a malformed entry stops the server at start-up
