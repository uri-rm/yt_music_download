from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "YT Local Backend"
    api_key: str | None = None
    log_level: str = "INFO"

    mongo_uri: str = "mongodb://mongo:27017"
    mongo_db: str = "ytdl"
    redis_url: str = "redis://redis:6379/0"

    storage_dir: Path = Path("/data/storage")
    tmp_dir: Path = Path("/data/tmp")

    # Descarga / reconstrucción
    max_concurrent_downloads: int = 2
    ytdlp_format: str = "ba[ext=m4a]/ba/b"
    audio_bitrate_kbps: int = 192
    ytdlp_http_chunk_size: int = 10 * 1024 * 1024
    ytdlp_concurrent_fragments: int = 4
    ffmpeg_path: str = "ffmpeg"

    # Cola 1: entrega al teléfono
    delivery_batch_size: int = 20

    # Cola 2: respaldo a Google Drive
    enable_drive_backup: bool = False
    google_client_id: str | None = None
    google_client_secret: str | None = None
    google_refresh_token: str | None = None
    google_drive_folder_id: str | None = None
    backup_max_attempts: int = 5
    backup_retry_base_seconds: int = 30

    # Restauración desde Drive
    restore_batch_size: int = 5
    restore_max_attempts: int = 3
    max_drive_streams: int = 3
    drive_stream_chunk_kb: int = 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
