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

    auth_mode: str = "jwt_strict"  # jwt_strict (default) | demo_headers (local dev only)
    jwt_secret: str = "tradebridge-dev-secret-change-in-production"  # must be overridden in jwt_strict
    trust_proxy_headers: bool = False  # honour X-Forwarded-For for client IP (only behind a trusted proxy)
    public_web_url: str = "http://localhost:3000"
    jwt_issuer: str = "https://auth.tradebridge.local"
    jwt_audience: str = "tradebridge-api"

    rate_limit_per_minute: int = 600
    link_secret: str = ""  # optional separate key for emailed links; defaults to the JWT secret. Lets you rotate one without killing the other.
    owner_approval_usd: float = 50_000.0  # orders/awards at or above this need the organization owner
    session_max_age_sec: int = 12 * 3600  # refresh cannot extend a login beyond this; the user must sign in again
    alert_check_minutes: int = 60  # how often the API re-checks alert rules in the background; 0 turns it off
    background_delivery: bool = True  # send queued webhooks and scheduled digests from this process
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_seconds: int = 300
    document_storage_backend: str = "local"  # local | s3
    document_storage_dir: str = "./storage/documents"
    document_max_upload_bytes: int = 10_485_760  # 10 MB
    document_signed_url_ttl_sec: int = 600
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    allow_local_webhook_targets: bool = False

    # Paid plans are off, and no limits apply, until a Stripe key is set.
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_prices: dict[str, str] = {}  # plan -> Stripe price id, e.g. {"starter": "price_123"}

    un_comtrade_subscription_key: str | None = None
    wto_api_key: str | None = None
    enable_live_external_fetch: bool = True
    external_http_timeout_sec: float = 8.0

    model_config = SettingsConfigDict(env_file=".env", env_prefix="TRADEBRIDGE_", extra="ignore")


    def assert_auth_config_safe(self) -> None:
        """Refuse to boot with settings that would silently misbehave."""
        if self.document_storage_backend not in ("local", "s3"):
            raise RuntimeError("TRADEBRIDGE_DOCUMENT_STORAGE_BACKEND must be 'local' or 's3'.")
        if self.document_storage_backend == "s3" and not self.s3_bucket:
            raise RuntimeError("TRADEBRIDGE_S3_BUCKET must be set when documents are stored in S3.")
        if self.stripe_secret_key and not (self.stripe_webhook_secret and self.stripe_prices):
            raise RuntimeError("Billing needs TRADEBRIDGE_STRIPE_WEBHOOK_SECRET and TRADEBRIDGE_STRIPE_PRICES as well as the secret key.")
        if self.auth_mode != "jwt_strict":
            return
        if self.jwt_secret == "tradebridge-dev-secret-change-in-production" or len(self.jwt_secret) < 32:
            raise RuntimeError(
                "TRADEBRIDGE_JWT_SECRET must be set to a random value of at least 32 characters "
                "when TRADEBRIDGE_AUTH_MODE=jwt_strict (e.g. `python -c \"import secrets;print(secrets.token_urlsafe(48))\"`). "
                "For local dev only, set TRADEBRIDGE_AUTH_MODE=demo_headers."
            )


settings = Settings()
