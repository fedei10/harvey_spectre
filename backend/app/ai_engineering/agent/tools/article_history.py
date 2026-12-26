"""The gazette's successive texts about one article of a code, oldest first."""
import json
import re

from elasticsearch import AsyncElasticsearch, ConnectionError, ConnectionTimeout, NotFoundError
from langchain_core.tools import BaseTool, ToolException, tool
from pydantic import BaseModel, Field

from app.ai_engineering.legal_rag.code_names import find_codes, later_versions, own_article
from app.ai_engineering.legal_rag.context_builder import build_legal_context
from app.ai_engineering.legal_rag.corpus.references import canonical_article
from app.ai_engineering.legal_rag.lexical import article_variants
from app.ai_engineering.legal_rag.provisions import history_notes, provision_refs
from app.infrastructure.elasticsearch.search import lookup_legal_references

EXCERPT_CHARS = 2_500
MAX_EVENTS = 14


class ArticleHistoryInput(BaseModel):
    code_name: str = Field(min_length=1, max_length=150, description='Code, e.g. "code de commerce".')
    article_number: str = Field(min_length=1, max_length=20, description="Article number, e.g. 410 or 6-4.")


def excerpt(text: str, labels: list[str]) -> str:
    """An amending act rewrites many articles; keep the part about this one."""
    if len(text) <= EXCERPT_CHARS:
        return text
    label = "|".join(re.escape(x) for x in sorted(labels, key=len, reverse=True))
    match = (re.search(rf"\bart(?:icle|\.)?\s*(?:{label})(?![\w-])", text, re.I)
             or re.search(rf"(?<![\w-])(?:{label})(?![\w-])", text, re.I))
    start = max(0, match.start() - 200) if match else 0
    end = start + EXCERPT_CHARS
    return ("… " if start else "") + text[start:end] + (" …" if end < len(text) else "")


def timeline(hits, refs: set[str], labels: list[str]) -> list[tuple[dict, object]]:
    """One entry per act, with the passage that best shows the article's wording."""
    acts: dict[str, tuple] = {}
    for hit in hits:
        links = [link for link in hit.provision_links if link["ref"] in refs]
        link = next((x for x in links if x["role"] == "body"), links[0] if links else None)
        if link is None:
            own = hit.article_number in labels and not re.search(r"modifi|compl[ée]t", hit.title or "", re.I)
            link = {"role": "original" if own else "mention", "kind": "original" if own else "mentioned"}
        rank = ("body", "instruction", "original", "mention").index(link["role"])
        kind = "original" if link["role"] == "original" else link["kind"]
        if hit.parent_id not in acts or rank < acts[hit.parent_id][0]:
            acts[hit.parent_id] = (rank, kind, link, hit)
    ordered = sorted(acts.values(), key=lambda a: (a[3].publication_year, a[3].jort_number))
    return [({
        "year": hit.publication_year, "jort_number": hit.jort_number, "kind": kind,
        "title": hit.title, "law_number": hit.law_number, "citation_id": hit.chunk_id,
        "source_path": hit.source_path, "page_range": hit.page_range,
        "reviewed": "effective_from" in link,
    }, hit) for _, kind, link, hit in ordered]


def create_article_history_tool(client: AsyncElasticsearch, index_name: str) -> BaseTool:
    @tool("trace_article_history", args_schema=ArticleHistoryInput, response_format="content_and_artifact")
    async def trace_article_history(code_name: str, article_number: str) -> tuple[str, str | None]:
        """
        List the texts found in the Journal officiel that created, amended,
        replaced, suspended or repealed one article of a code, oldest first.

        Use this when the user asks how an article changed, for its history,
        its latest version, or whether it is still in force. The relationships
        are detected automatically: the last text found is not proof that it
        is in force, and a missing change is not proof that none exists.
        """
        codes = find_codes(code_name)
        if not codes:
            raise ToolException("Unknown code name. Use search_legal_documents with the article and the code.")
        labels = article_variants(canonical_article(article_number))
        refs = provision_refs(codes, [article_number])
        any_of = [own_article(code, labels) for code in codes]
        if refs:
            any_of.append({"terms": {"provision_refs": sorted(refs)}})
        for code in codes:
            any_of += later_versions(code, labels)
        try:
            hits = await lookup_legal_references(client, index_name, {}, 40, any_of)
        except (ConnectionError, ConnectionTimeout, NotFoundError) as exc:
            raise ToolException("The indexed legal sources are currently unavailable.") from exc
        entries = timeline(hits, refs, labels)
        if len(entries) > MAX_EVENTS:  # keep the origin and the latest changes
            entries = [entries[0], *entries[1 - MAX_EVENTS:]]
        shown = [hit.model_copy(update={"original_text": excerpt(hit.original_text, labels)}) for _, hit in entries]
        content = json.loads(build_legal_context(shown, max_chars=60_000))
        content.update(code=codes[0], article=article_number, timeline=[entry for entry, _ in entries])
        return json.dumps(content, ensure_ascii=False), history_notes(shown, refs, None) or None

    trace_article_history.handle_tool_error = True
    return trace_article_history
