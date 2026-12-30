from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="BL_", extra="ignore")

    database_url: str = "postgresql+asyncpg://babylanguage:babylanguage@localhost:5432/babylanguage"
    secret_key: str = "dev-secret-change-me"
    token_ttl_days: int = 30
    cookie_secure: bool = False
    # Origins allowed to call the API from a browser (e.g. the Expo web preview,
    # "http://localhost:8081"). Empty: no CORS. The native app does not need it.
    cors_origins: list[str] = []

    # Uploaded videos and images: temporary files, deleted as soon as they are processed.
    upload_dir: str = "/tmp/babylanguage-uploads"

    # HTTP proxy for YouTube only (subtitles and audio), e.g. "http://user:password@host:port":
    # YouTube blocks the IP addresses of most hosting providers. Empty: direct connection.
    youtube_proxy: str = ""

    # faster-whisper model used when a video has no subtitles.
    whisper_model: str = "small"
    max_upload_mb: int = 500  # a video, or all the images of an extraction
    # Text recognition models (images), downloaded on first use.
    ocr_model_dir: str = "~/.cache/babylanguage-ocr"

    # A/B tests: title and description of the extraction page, parts of today on the learning page.
    extract_intro_ab_test: bool = False
    learn_parts_ab_test: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
