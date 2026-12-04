from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "PulseOps"
    api_v1_prefix: str = "/api/v1"
    host: str = "0.0.0.0"
    port: int = 8003

    database_url: str = "postgresql+asyncpg://pulseops:pulseops@localhost:5434/pulseops"
    database_pool_size: int = 20
    database_max_overflow: int = 10
    database_echo: bool = False

    redis_url: str = "redis://localhost:6379/0"
    secret_key: str = "change-me-in-production-use-openssl-rand-hex-32"

    # Sonda / motor de health-checks
    probe_timeout_sec: float = 10.0
    probe_concurrency: int = 50
    incident_failure_threshold: int = 3

    # Retención de datos
    ping_logs_retention_days: int = 90
    webhook_events_retention_days: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
