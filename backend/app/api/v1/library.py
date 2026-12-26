"""Public search over the official PDFs (gazettes, circulars and notes)."""
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from fastapi.responses import FileResponse

from app.core.data_config import LibrarySettings
from app.infrastructure.library import Library

router = APIRouter(prefix="/v1/library")
Key = Annotated[str, Path(pattern=r"^(jort|doc)-[\w-]{1,80}$")]


@lru_cache
def _library() -> Library:
    settings = LibrarySettings()
    return Library(settings.LIBRARY_DATABASE, jort=settings.LIBRARY_JORT_DIR,
                   corpus=settings.LIBRARY_CORPUS_DIR)


def get_library() -> Library:
    return _library()


Documents = Annotated[Library, Depends(get_library)]


# Plain functions: SQLite blocks, so FastAPI runs these in its thread pool.
@router.get("/search")
def search(
    library: Documents,
    q: Annotated[str, Query(max_length=200)] = "",
    type: Literal["jort", "codes", "lois", "decrets", "notes"] | None = None,
    year: Annotated[int | None, Query(ge=1900, le=2100)] = None,
    lang: Literal["fr", "ar"] | None = None,
    page: Annotated[int, Query(ge=1, le=50)] = 1,
):
    return library.search(q, kind=type, year=year, lang=lang, page=page)


@router.get("/documents/{key}")
def document(key: Key, library: Documents):
    found = library.document(key)
    if found is None:
        raise HTTPException(404, "Document not found.")
    return found


@router.get("/documents/{key}/pages/{page}")
def page_text(key: Key, page: Annotated[int, Path(ge=1)], library: Documents):
    text = library.page_text(key, page)
    if text is None:
        raise HTTPException(404, "Page not found.")
    return {"page": page, "text": text}


@router.get("/documents/{key}/pdf")
def pdf(key: Key, library: Documents):
    path = library.pdf_path(key)
    if path is None:
        raise HTTPException(404, "PDF not found.")
    return FileResponse(path, media_type="application/pdf", filename=f"{key}.pdf",
                        content_disposition_type="inline")
