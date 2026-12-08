"""Versioned legal indexes behind a stable alias (D17).

Readers keep using `ELASTICSEARCH_INDEX`; once that name is an alias, a new
release is built in `<alias>_v<N>`, verified, then swapped in atomically.
Rollback points the alias back at the previous version, which is kept.
"""
import re

from elasticsearch import AsyncElasticsearch

from app.infrastructure.elasticsearch.index import INDEX_MAPPINGS, INDEX_SETTINGS


def versioned_name(alias: str, version: int) -> str:
    return f"{alias}_v{version}"


async def list_versions(client: AsyncElasticsearch, alias: str) -> list[int]:
    response = await client.indices.get(index=f"{alias}_v*", allow_no_indices=True)
    pattern = re.compile(rf"^{re.escape(alias)}_v(\d+)$")
    return sorted(int(m.group(1)) for name in response if (m := pattern.match(name)))


async def current_index(client: AsyncElasticsearch, alias: str) -> str | None:
    if not await client.indices.exists_alias(name=alias):
        return None
    return next(iter(await client.indices.get_alias(name=alias)))


async def create_version(client: AsyncElasticsearch, alias: str, version: int) -> str:
    name = versioned_name(alias, version)
    await client.indices.create(index=name, settings=INDEX_SETTINGS, mappings=INDEX_MAPPINGS)
    return name


async def promote(client: AsyncElasticsearch, alias: str, index: str) -> str | None:
    """Point `alias` at `index` in one atomic request; returns the previous index."""
    previous = await current_index(client, alias)
    actions = [{"add": {"index": index, "alias": alias}}]
    if previous and previous != index:
        actions.insert(0, {"remove": {"index": previous, "alias": alias}})
    await client.indices.update_aliases(actions=actions)
    return previous


async def rollback(client: AsyncElasticsearch, alias: str) -> str:
    """Point the alias at the newest version older than the current one."""
    current = await current_index(client, alias)
    versions = await list_versions(client, alias)
    match = re.search(r"_v(\d+)$", current or "")
    older = [v for v in versions if match and v < int(match.group(1))]
    if not older:
        raise RuntimeError("No older index version to roll back to.")
    target = versioned_name(alias, older[-1])
    await promote(client, alias, target)
    return target
