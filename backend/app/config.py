"""App settings from the project .env (repo root) and real environment variables (env wins)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / '.env', extra='ignore')

    database_url: str
    azure_docint_endpoint: str = ''
    azure_docint_key: str = ''
    llm_endpoint: str = ''          # Responses API URL: https://<res>.services.ai.azure.com/openai/v1/responses
    llm_api_key: str = ''
    llm_model: str = 'gpt-6-luna'
    llm_fallback_model: str | None = None     # stronger model for the second opinion (default: llm_model)
    llm_reasoning_effort: str | None = None   # low|medium|high, omitted if unset
    storage_path: Path = REPO_ROOT / 'data' / 'receipts'
    taxonomy_file: Path = REPO_ROOT / 'taxonomy' / 'categories.yaml'
    store_profiles_dir: Path = REPO_ROOT / 'store_profiles'
    frontend_dist: Path = REPO_ROOT / 'frontend' / 'dist'
    oidc_issuer: str = ''           # empty = login disabled (dev, tests)
    oidc_client_id: str = ''
    oidc_client_secret: str = ''
    oidc_redirect_uri: str = ''
    session_secret: str = ''
    match_auto_threshold: float = 0.85
    second_opinion: bool = True     # vision re-read when checks fail
    worker_enabled: bool = True     # run the job worker inside the API process
    worker_poll_seconds: float = 2.0
    mlflow_tracking_uri: str = ''   # empty = the evaluation only prints
    examples_per_receipt: int = 1   # learned few-shot examples from verified receipts of the same store

    @property
    def auth_enabled(self) -> bool:
        return bool(self.oidc_issuer)

    def resolved_storage(self) -> Path:
        p = self.storage_path
        return p if p.is_absolute() else (REPO_ROOT / p).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
