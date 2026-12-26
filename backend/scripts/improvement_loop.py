"""Self-improvement loop (roadmap Phase XII). Every step is run by a person:

    collect --chat             # gaps noticed in live chats
    collect --e2e evaluation/end_to_end/runs/e2e_*.json [--feedback-days 30]
    missing-laws               # statutes printed only in Arabic issues -> gaps
    gaps                       # ranked registry
    discover --top 10          # official-domain search for open gaps -> pending candidates
    review                     # approve / reject each pending candidate in the terminal
    publish --index NAME       # add approved laws to an index; rerun after each new index
    stage                      # fetch other approved pages -> staged.jsonl (not indexed)
    queue --out questions.jsonl  # downvotes + gaps for `benchmark_tools annotate`

Then: corpus_release build/diff, evaluate, `benchmark_tools compare
--fail-on-regression`, and only then `corpus_release apply`.
"""
import argparse
import asyncio
import glob
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from app.ai_engineering.legal_rag.improvement import (
    annotation_queue, candidates_from_search, law_gap, record_signal, signals_from_e2e, staged_segment,
)
from app.repositories.improvement import ImprovementRepository


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


async def feedback_rows(days: int) -> list[dict]:
    from psycopg_pool import AsyncConnectionPool
    from app.infrastructure.postgres.checkpoint import get_checkpoint_dsn
    from app.infrastructure.postgres.feedback import FeedbackStore

    async with AsyncConnectionPool(get_checkpoint_dsn(), open=False, kwargs={"autocommit": True}) as pool:
        return await FeedbackStore(pool).export(days)


async def chat_signals(after: int) -> list[tuple]:
    from psycopg_pool import AsyncConnectionPool
    from app.infrastructure.postgres.checkpoint import get_checkpoint_dsn
    from app.infrastructure.postgres.signals import SignalStore

    async with AsyncConnectionPool(get_checkpoint_dsn(), open=False, kwargs={"autocommit": True}) as pool:
        return await SignalStore(pool).after(after)


def collect_chat(repo: ImprovementRepository) -> dict:
    gaps, rows = repo.gaps(), asyncio.run(chat_signals(repo.cursor()))
    for _, signal, law, question in rows:
        if law:
            law_gap(gaps, law, question)
        else:
            record_signal(gaps, question, signal)
    repo.save_gaps(gaps)
    if rows:
        repo.save_cursor(rows[-1][0])
    return {"signals": len(rows), "gaps": len(gaps)}


async def missing_laws(repo: ImprovementRepository, markdown: Path) -> dict:
    """Arabic issues filed as French still say which statutes they publish."""
    from app.ai_engineering.legal_rag.corpus.references import find_instruments
    from app.ai_engineering.legal_rag.ingestion_policy import is_arabic_dominant
    from app.ai_engineering.legal_rag.lexical import STATUTES as INDEXED, law_number_variants
    from app.ai_engineering.legal_rag.web_law import STATUTES
    from app.core.data_config import ElasticsearchSettings
    from app.infrastructure.elasticsearch.client import create_elasticsearch_client

    laws = {}
    for path in sorted(markdown.glob("*/*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if not is_arabic_dominant(text[:6_000]):
            continue
        for line in text.splitlines():
            line = line.strip(" #*-|")
            found = find_instruments(line)
            # A published law opens its line and carries its date; a cited one does not.
            if found and found[0].start == 0 and found[0].type in STATUTES and found[0].date \
                    and abs(found[0].date.year - int(path.parent.name)) <= 1:
                laws.setdefault(found[0].number, (found[0], line, f"{path.parent.name}/{path.stem}"))
    gaps, client, index, added = repo.gaps(), create_elasticsearch_client(), ElasticsearchSettings().ELASTICSEARCH_INDEX, 0
    try:
        for number, (reference, line, issue) in sorted(laws.items()):
            found = await client.count(index=index, query={"bool": {"filter": [
                {"terms": {"law_number": law_number_variants(number)}}, {"terms": {"document_type": list(INDEXED)}}]}})
            if found["count"] == 0 and f"law:{number}" not in gaps:
                kind = {"loi": "Loi", "loi_organique": "Loi organique", "decret_loi": "Décret-loi"}[reference.type]
                law_gap(gaps, number, f"{kind} n° {number} (JORT {issue}) {line[:200]}")
                added += 1
    finally:
        await client.close()
    repo.save_gaps(gaps)
    return {"statutes_in_arabic_issues": len(laws), "missing_from_index": added}


def collect(repo: ImprovementRepository, patterns: list[str], days: int | None) -> dict:
    gaps, added = repo.gaps(), 0
    for path in sorted({p for pattern in patterns for p in glob.glob(pattern)}):
        for question, signal in signals_from_e2e(json.loads(Path(path).read_text())["scores"]):
            record_signal(gaps, question, signal)
            added += 1
    if days:
        for row in asyncio.run(feedback_rows(days)):
            if row["rating"] == -1 and row.get("question"):
                record_signal(gaps, row["question"], "downvote")
                added += 1
    repo.save_gaps(gaps)
    return {"signals": added, "gaps": len(gaps), "open": sum(g.status == "open" for g in gaps.values())}


async def discover(repo: ImprovementRepository, top: int, retry: bool = False) -> dict:
    from app.core.config import settings
    from app.infrastructure.providers.freellm_search import FreeLLMSearchClient, WebSearchProviderError
    from app.infrastructure.providers.web_page import SafeWebPageFetcher, WebPageError
    from app.ai_engineering.legal_rag.web_law import check_law, extract_law, unprinted_articles
    from app.ai_engineering.agent.tools.web_search import OFFICIAL_DOMAINS

    client = FreeLLMSearchClient(base_url=settings.FREELLMAPI_BASE_URL,
                                 api_key=settings.FREELLMAPI_API_KEY.get_secret_value(),
                                 timeout=settings.WEB_SEARCH_TIMEOUT)
    gaps, candidates = repo.gaps(), repo.candidates()
    if retry:  # forget automatic refusals only; a person's decision stays
        waiting = {c.law for c in candidates if c.law and not c.problems}
        candidates = [c for c in candidates if not c.problems or c.law in waiting]
        for gap in gaps.values():
            if gap.law and gap.law not in waiting and gap.status == "searching":
                gap.status = "open"
    known = {c.url for c in candidates}
    sites = " OR ".join(f"site:{d}" for d in OFFICIAL_DOMAINS)
    fetcher = SafeWebPageFetcher(timeout=settings.WEB_SEARCH_TIMEOUT)
    limit, failed, downloads = asyncio.Semaphore(6), 0, {}

    def download(url):  # several laws can point to the same file
        if url not in downloads:
            downloads[url] = asyncio.create_task(fetcher.fetch(url))
        return downloads[url]

    async def explore(gap):
        nonlocal failed
        query = f'loi n° {gap.law} texte français' if gap.law else gap.question
        async with limit:
            try:
                response = await client.search(query=f"{query} {sites}", max_results=10)
            except WebSearchProviderError:
                failed += 1  # stays open for the next run
                return
            # One law can sit in a file already seen for another, so only this gap's URLs are skipped.
            seen = {c.url for c in candidates if c.gap == gap.key} if gap.law else known
            new = candidates_from_search(gap, [asdict(r) for r in response.results], seen)
            for candidate in new if gap.law else []:
                candidate.law = gap.law
                try:
                    text = extract_law((await download(candidate.url)).text, gap.law)
                    candidate.problems = check_law(text, gap.law)
                    if not candidate.problems:
                        repo.save_text(candidate, text)
                        if missing := unprinted_articles(text):
                            candidate.reviewer_note = f"La source n'imprime pas de titre pour l'article {missing[0]}."
                except WebPageError as error:
                    candidate.problems = [str(error)]
                if candidate.problems:
                    candidate.status = "rejected"
            candidates.extend(new)
            known.update(c.url for c in new)
            gap.status = "searching"

    await asyncio.gather(*(explore(g) for g in sorted(
        (g for g in gaps.values() if g.status == "open"), key=lambda g: -g.priority)[:top]))
    repo.save_candidates(candidates)
    repo.save_gaps(gaps)
    return {"candidates": len(candidates), "search_failed": failed,
            "pending": sum(c.status == "pending" for c in candidates)}


def review(repo: ImprovementRepository) -> dict:
    gaps, candidates = repo.gaps(), repo.candidates()
    for candidate in [c for c in candidates if c.status == "pending"]:
        gap = gaps.get(candidate.gap)
        print(f"\nGap: {gap.question if gap else candidate.gap}\n{candidate.title}\n{candidate.url}\n{candidate.snippet}")
        if candidate.law:
            print(candidate.reviewer_note or "Articles numbered without a break.")
            print(f"Checks passed for law {candidate.law}. Text: {repo.root / 'texts' / (candidate.id + '.txt')}")
        answer = input("[a]pprove / [r]eject / [s]kip / [q]uit > ").strip().lower()
        if answer == "q":
            break
        if answer in ("a", "r"):
            candidate.status = "approved" if answer == "a" else "rejected"
            candidate.reviewer_note = input("note (optional) > ").strip()
    repo.save_candidates(candidates)
    return {status: sum(c.status == status for c in candidates) for status in ("pending", "approved", "rejected", "staged")}


async def publish(repo: ImprovementRepository, index: str) -> dict:
    """Add approved statutes to `index`. Undo: delete_by_query on corpus "web-official"."""
    from app.ai_engineering.legal_rag.ingestion_policy import evaluate_segment
    from app.ai_engineering.legal_rag.normalization import normalize_segment
    from app.ai_engineering.legal_rag.web_law import law_segments
    from app.infrastructure.elasticsearch.bulk_indexer import bulk_index_documents
    from app.infrastructure.elasticsearch.client import create_elasticsearch_client

    gaps, candidates, documents, laws = repo.gaps(), repo.candidates(), [], set()
    for candidate in candidates:
        if not candidate.law or candidate.status not in ("approved", "staged") or candidate.law in laws:
            continue  # one copy per law is enough
        for segment in law_segments(repo.text(candidate), candidate.law, candidate.url, now()):
            documents.append(normalize_segment(segment, evaluate_segment(segment)))
        laws.add(candidate.law)
        candidate.status = "staged"
    client = create_elasticsearch_client()
    try:
        result = await bulk_index_documents(client, index, documents)
    finally:
        await client.close()
    if result["failed"]:
        raise SystemExit(f"{result['failed']} passages were refused; gaps stay open.")
    for law in laws:
        gaps[f"law:{law}"].status = "resolved"
    repo.save_candidates(candidates)
    repo.save_gaps(gaps)
    return {"laws": sorted(laws), "passages": result["successful"], "index": index}


async def stage(repo: ImprovementRepository) -> dict:
    from app.infrastructure.providers.web_page import SafeWebPageFetcher, WebPageError

    fetcher, candidates, staged, failed = SafeWebPageFetcher(), repo.candidates(), [], []
    for candidate in [c for c in candidates if c.status == "approved" and not c.law]:
        try:
            page = await fetcher.fetch(candidate.url)
        except WebPageError as error:
            failed.append({"url": candidate.url, "error": str(error)})
            continue
        staged.append(staged_segment(candidate, page.title, page.text, now()))
        candidate.status = "staged"
    repo.append_staged(staged)
    repo.save_candidates(candidates)
    return {"staged": len(staged), "failed": failed, "file": str(repo.root / "staged.jsonl")}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("collect", "missing-laws", "gaps", "discover", "review", "publish", "stage", "queue"))
    parser.add_argument("--root", default="../dataset2/derived/improvement")
    parser.add_argument("--chat", action="store_true")
    parser.add_argument("--index")
    parser.add_argument("--retry", action="store_true", help="discover: search again for laws with no usable copy yet")
    parser.add_argument("--markdown", type=Path, default=Path("../dataset2/journal-officiel/fr"))
    parser.add_argument("--e2e", nargs="*", default=[])
    parser.add_argument("--feedback-days", type=int)
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--out", type=Path, default=Path("evaluation/retrieval/feedback_questions.jsonl"))
    args = parser.parse_args()
    repo = ImprovementRepository(args.root)

    if args.command == "collect":
        result = collect(repo, args.e2e, args.feedback_days)
        if args.chat:
            result = {**result, "chat": collect_chat(repo)}
    elif args.command == "missing-laws":
        result = asyncio.run(missing_laws(repo, args.markdown))
    elif args.command == "publish":
        if not args.index:
            parser.error("publish needs --index")
        result = asyncio.run(publish(repo, args.index))
    elif args.command == "gaps":
        result = [{"priority": g.priority, "status": g.status, "question": g.question, "signals": g.signals}
                  for g in sorted(repo.gaps().values(), key=lambda g: -g.priority)[:args.top]]
    elif args.command == "discover":
        result = asyncio.run(discover(repo, args.top, args.retry))
    elif args.command == "review":
        result = review(repo)
    elif args.command == "stage":
        result = asyncio.run(stage(repo))
    else:
        feedback = asyncio.run(feedback_rows(args.feedback_days)) if args.feedback_days else []
        queue = annotation_queue(feedback, list(repo.gaps().values()))
        args.out.write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in queue))
        result = {"questions": len(queue), "path": str(args.out),
                  "next": f"benchmark_tools.py annotate --questions {args.out}"}
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
