from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    azure_search_endpoint: str
    azure_search_index_name: str

    azure_openai_endpoint: str
    azure_openai_embedding_deployment: str
    azure_openai_api_version: str
    azure_openai_chat_deployment: str

    azure_ad_tenant_id: str
    azure_ad_client_id: str
    azure_ad_audience: str

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
