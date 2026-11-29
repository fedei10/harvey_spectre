"""Configuration used by dataset and Elasticsearch commands independently of the API."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class FileSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )


class DatasetSettings(FileSettings):
    LEGAL_DATASET_PATH: Path = BASE_DIR.parent / "dataset2" / "segments_fr_clean.jsonl"
    LEGAL_INDEX_BATCH_SIZE: int = 500


class ElasticsearchSettings(FileSettings):
    ELASTICSEARCH_URL: str = "http://localhost:9200"
    ELASTICSEARCH_REQUEST_TIMEOUT: float = 10.0
    ELASTICSEARCH_INDEX: str = "tunisian_legal_chunks_v1"
