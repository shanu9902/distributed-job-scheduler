import os
from pydantic_settings import BaseSettings
from pydantic import Field

class Settings(BaseSettings):
    POSTGRES_USER: str = Field(default="scheduler_user")
    POSTGRES_PASSWORD: str = Field(default="scheduler_secure_pass_2026")
    POSTGRES_DB: str = Field(default="job_scheduler_db")
    POSTGRES_HOST: str = Field(default="postgres")
    POSTGRES_PORT: int = Field(default=5432)
    DATABASE_URL: str = Field(default="postgresql://scheduler_user:scheduler_secure_pass_2026@postgres:5432/job_scheduler_db")

    REDIS_HOST: str = Field(default="redis")
    REDIS_PORT: int = Field(default=6379)
    REDIS_URL: str = Field(default="redis://redis:6379/0")

    JWT_SECRET_KEY: str = Field(default="45c9bf39cd7f67713d09a06c5b98ad5bc08b9826a7f34c2ab1e27a6f2365bf87")
    JWT_REFRESH_SECRET_KEY: str = Field(default="9a6c5b98ad5bc08b9826a7f34c2ab1e27a6f2365bf8745c9bf39cd7f67713d0")
    ALGORITHM: str = Field(default="HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30)
    REFRESH_TOKEN_EXPIRE_MINUTES: int = Field(default=10080)

    ENV: str = Field(default="development")
    API_HOST: str = Field(default="0.0.0.0")
    API_PORT: int = Field(default=8000)
    WS_URL: str = Field(default="ws://localhost:8000/api/v1/ws/dashboard")

    # Worker Configurations
    WORKER_CONCURRENCY_LIMIT: int = Field(default=10)
    WORKER_POLL_INTERVAL_MS: int = Field(default=1000)
    WORKER_HEARTBEAT_INTERVAL_SECONDS: int = Field(default=10)
    WORKER_CRASH_TIMEOUT_SECONDS: int = Field(default=30)

    class Config:
        env_file = ".env"
        extra = "ignore"

# Instantiate setting singleton
settings = Settings()
