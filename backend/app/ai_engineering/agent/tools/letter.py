"""A letter the user edits and approves in the browser. Nothing is sent anywhere."""
import json

from langchain_core.tools import tool
from pydantic import BaseModel, Field


class LetterInput(BaseModel):
    title: str = Field(min_length=1, max_length=200, description="Subject of the letter.")
    body: str = Field(min_length=1, max_length=8000, description=(
        "Full letter as plain text, in the language it must be sent in. Write each unknown fact as "
        "[À COMPLÉTER : what is missing]. No citation ids."))


@tool("prepare_letter", args_schema=LetterInput)
def prepare_letter(title: str, body: str) -> str:
    """
    Show the user an editable draft letter (resignation, formal notice,
    complaint, request). The user reviews and approves it in the interface.
    Use only when the user asks for a letter and gave the essential facts.
    """
    return json.dumps({"status": "draft", "title": title, "body": body}, ensure_ascii=False)
