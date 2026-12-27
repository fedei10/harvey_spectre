"""Configuration used by dataset and Elasticsearch commands independently of the API."""
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class FileSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )


class DatasetSettings(FileSettings):
    LEGAL_DATASET_PATH: Path = BASE_DIR.parent / "dataset2" / "segments_fr_clean.jsonl"
    LEGAL_INDEX_BATCH_SIZE: int = 500
    # Default: .embeddings beside the dataset.
    EMBEDDING_CACHE_DIR: Path | None = None


class LibrarySettings(FileSettings):
    # Written by scripts/build_library.py.
    LIBRARY_DATABASE: Path = BASE_DIR.parent / "dataset2/derived/library/library.sqlite"
    LIBRARY_JORT_DIR: Path = BASE_DIR / "../../../jort-pdfs"
    LIBRARY_CORPUS_DIR: Path = BASE_DIR.parent / "tunisian_legal_corpus"


class ElasticsearchSettings(FileSettings):
    ELASTICSEARCH_URL: str = "http://localhost:9200"
    ELASTICSEARCH_REQUEST_TIMEOUT: float = 10.0
    ELASTICSEARCH_INDEX: str = "tunisian_legal_chunks_v1"
    # "lexical" (Phase III, reference-aware), "bm25" (the original query) or
    # "hybrid" (lexical + dense over the laws; needs scripts/serve_models.py).
    # Measured on 300+ held-out questions: exact-reference nDCG@5 0.13 -> 0.96.
    LEGAL_RETRIEVER: Literal["bm25", "lexical", "hybrid"] = "lexical"
    # Hybrid only. Vectors live in their own index, so the text index never changes.
    LEGAL_VECTOR_INDEX: str = "tunisian_legal_vectors"
    # Hybrid only: Arabic edition of the laws, for questions in Arabic. Empty turns it off.
    LEGAL_ARABIC_INDEX: str = "tunisian_legal_ar"
    MODEL_SERVER_URL: str = "http://127.0.0.1:8011"
    MODEL_SERVER_TIMEOUT: float = 3.0
    LEGAL_RERANK: bool = False
    # Phase VII: route search_legal_documents through the research graph in
    # evidence-only mode (plan, grade, corrective rewrite). Off until its
    # grading is measured on annotated natural-language questions.
    LEGAL_RESEARCH_GRADING: bool = False
    # Phase XI: identical searches within this many seconds reuse results (0 = off).
    LEGAL_SEARCH_CACHE_SECONDS: float = 600.0
