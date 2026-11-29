from pathlib import Path
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )
    APP_NAME: str = "My FastAPI Application"
    APP_VERSION: str = "1.0.0"
    OPENAI_API_KEY: SecretStr | None = None
    GROQ_API_KEY: SecretStr | None = None
    GROQ_MODEL_NAME: str = "openai/gpt-oss-120b"
    CHECKPOINT_DB: str = str(BASE_DIR / "checkpoints.sqlite")
    REDIS_HOST: str
    REDIS_PORT: int
    REDIS_PASSWORD: str | None = None
    POSTGRES_HOST: str
    POSTGRES_PORT: int
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str

    # Optional cloud URLs; LANGGRAPH_DATABASE_URL takes priority.
    DATABASE_URL: SecretStr | None = None
    LANGGRAPH_DATABASE_URL: SecretStr | None = None
    POSTGRES_SSLMODE: str = "require"
    LANGGRAPH_POOL_MIN_SIZE: int = 1
    LANGGRAPH_POOL_MAX_SIZE: int = 5
    #FreeLLMAPI
    FREELLMAPI_BASE_URL: str = "http://localhost:3001/v1"
    FREELLMAPI_API_KEY: SecretStr
    FREELLMAPI_MODEL_NAME: str
    FREELLMAPI_TEMPERATURE: float = 0.2
    FREELLMAPI_TIMEOUT: float = 30.0
    FREELLMAPI_MAX_RETRIES: int = 2

    # Elasticsearch
    ELASTICSEARCH_URL: str = "http://localhost:9200"
    ELASTICSEARCH_REQUEST_TIMEOUT: float = 10.0
    ELASTICSEARCH_INDEX: str = "tunisian_legal_chunks_v1"
    # Legal RAG dataset

    LEGAL_DATASET_PATH: Path = Path(
        "/mnt/fedei/linux/project/dataset2/segments_fr_clean.jsonl"
    )

    LEGAL_INDEX_BATCH_SIZE: int = 500







settings = Settings()
