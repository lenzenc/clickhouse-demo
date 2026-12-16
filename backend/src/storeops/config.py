from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    clickhouse_host: str = "localhost"
    clickhouse_port: int = 8123
    clickhouse_user: str = "demo"
    clickhouse_password: str = "demo_local_only"  # matches docker-compose.yml
    scale: float = 1.0
    time_compression: float = 12.0  # 5 wall minutes == 1 simulated hour


settings = Settings()
