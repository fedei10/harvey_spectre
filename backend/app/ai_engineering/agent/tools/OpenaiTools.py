from datetime import datetime, timezone

from langchain_core.tools import tool

from app.ai_engineering.rag.search import format_results, search


@tool
def get_current_time() -> str:
    """Return the current UTC time in ISO format."""
    return datetime.now(timezone.utc).isoformat()


@tool
def search_tunisian_law(query: str) -> str:
    """Search Tunisian legislation: the consolidated codes and the laws, decrees and arrêtés
    published in the Journal Officiel (French text). Use it for every question about Tunisian law.
    Write the query in French, with the legal terms a text would use (e.g. "conditions du divorce
    code du statut personnel"), whatever language the user wrote in."""
    return format_results(search(query))


tools = [get_current_time, search_tunisian_law]
