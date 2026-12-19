from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment or defaults."""

    app_name: str = "TradeBridge Global Trade Intelligence API"
    app_version: str = "0.2.0"
    api_v1_prefix: str = "/v1"
    # Supports sqlite:///./tradebridge.db or postgresql+psycopg://tradebridge:tradebridge_dev_password@localhost:5432/tradebridge
    database_url: str = "sqlite:///./tradebridge.db"
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ]

    auth_mode: str = "demo_headers"  # demo_headers | jwt_strict
    jwt_secret: str = "tradebridge-dev-secret-change-in-production"
    jwt_issuer: str = "https://auth.tradebridge.local"
    jwt_audience: str = "tradebridge-api"

    rate_limit_per_minute: int = 180
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_seconds: int = 300
    document_storage_backend: str = "local"  # local | s3
    document_storage_dir: str = "./storage/documents"
    document_max_upload_bytes: int = 10_485_760  # 10 MB
    document_signed_url_ttl_sec: int = 600
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    allow_local_webhook_targets: bool = False

    un_comtrade_subscription_key: str | None = None
    wto_api_key: str | None = None
    enable_live_external_fetch: bool = True
    external_http_timeout_sec: float = 8.0

    model_config = SettingsConfigDict(env_file=".env", env_prefix="TRADEBRIDGE_", extra="ignore")


settings = Settings()
