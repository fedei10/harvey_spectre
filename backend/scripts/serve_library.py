"""Serve the PDF library on the host, where the external disk is mounted.

    PYTHONPATH=. venv/bin/python -m scripts.serve_library
"""
import uvicorn
from fastapi import FastAPI

from app.api.v1.library import router

app = FastAPI(title="9anounji library")
app.include_router(router)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8010)
