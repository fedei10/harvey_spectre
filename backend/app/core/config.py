import os

from dotenv import dotenv_values
from pydantic import SecretStr

from app.core.data_config import BASE_DIR, DatasetSettings, ElasticsearchSettings


class Settings(DatasetSettings, ElasticsearchSettings):
    AUTH_ORIGIN: str = "http://localhost:3000"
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
    WEB_SEARCH_TIMEOUT: float = 10.0
    # Phase XI: chat requests per user per minute (0 disables the limit).
    CHAT_RATE_LIMIT_PER_MINUTE: int = 20


settings = Settings()

# LangSmith tracing reads its settings from the process environment, which
# Settings never fills; docker compose passes them through env_file already.
for _key, _value in dotenv_values(BASE_DIR / ".env").items():
    if _key.startswith("LANGSMITH_") and _value:
        os.environ.setdefault(_key, _value)
