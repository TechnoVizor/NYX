from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="NYX_")

    database_url: str = "postgresql+psycopg://nyx:nyx@127.0.0.1:5432/nyx"
    allow_signup: bool = False
    cookie_secure: bool = False
    session_ttl_hours: int = 168
    # Repo root /plugins locally (api/app/config.py -> parents[2]); /plugins inside the API image.
    plugins_dir: str = str(Path(__file__).resolve().parents[2] / "plugins")
    runner_url: str = "http://127.0.0.1:8100"
    runner_token: str = ""
    max_events_per_run: int = 200_000
    # Plugin manifests name nyx-plugin/<tool>:<version>; a second stack on the same Docker host (another branch, a
    # test run) builds its own tags under another prefix instead of overwriting the images the first one runs.
    plugin_image_prefix: str = "nyx-plugin"
    temporal_address: str = "127.0.0.1:7233"
    # Plugin runs at once: the worker's batch slots and each new scan's in-flight limit. Compose gives the runner
    # the same number (NYX_RUNNER_MAX_RUNS from NYX_SLOTS), so extra batches wait in Temporal, not on a 429.
    slots: int = 8
    # Requests per second one target IP may take from all runs together (app/budget.py). A single VPS stopped
    # answering at ~600 (four nuclei runs at 150 each).
    ip_rate_budget: int = 300
    # Evidence store. Only the API and the worker reach it (compose network "default"); plugins never do.
    minio_endpoint: str = "127.0.0.1:9000"
    minio_access_key: str = "nyx"
    minio_secret_key: str = "nyx-local-minio-secret"
    minio_bucket: str = "nyx-evidence"
    minio_secure: bool = False


settings = Settings()
