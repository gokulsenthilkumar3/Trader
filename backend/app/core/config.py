from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment or defaults."""

    app_name: str = "TradeBridge Global Trade Intelligence API"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/v1"
    database_url: str = "sqlite:///./tradebridge.db"
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    # Optional external API keys (live public endpoints work without keys where supported)
    un_comtrade_subscription_key: str | None = None
    wto_api_key: str | None = None
    enable_live_external_fetch: bool = True
    external_http_timeout_sec: float = 8.0

    model_config = SettingsConfigDict(env_file=".env", env_prefix="TRADEBRIDGE_", extra="ignore")


settings = Settings()
