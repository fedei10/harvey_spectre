"""Self-improvement loop (roadmap Phase XII). Every step is run by a person:

    collect --e2e evaluation/end_to_end/runs/e2e_*.json [--feedback-days 30]
    gaps                       # ranked registry
    discover --top 10          # official-domain search for open gaps -> pending candidates
    review                     # approve / reject each pending candidate in the terminal
    stage                      # fetch approved pages -> staged.jsonl (not indexed)
    queue --out questions.jsonl  # downvotes + gaps for `benchmark_tools annotate`

Then: corpus_release build/diff, evaluate, `benchmark_tools compare
--fail-on-regression`, and only then `corpus_release apply`.
"""
import argparse
import asyncio
import glob
import json
from datetime import datetime, timezone
from pathlib import Path

from app.ai_engineering.legal_rag.improvement import (
    annotation_queue, candidates_from_search, record_signal, signals_from_e2e, staged_segment,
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


async def discover(repo: ImprovementRepository, top: int) -> dict:
    from app.core.config import settings
    from app.infrastructure.providers.freellm_search import FreeLLMSearchClient
    from app.ai_engineering.agent.tools.web_search import OFFICIAL_DOMAINS

    client = FreeLLMSearchClient(base_url=settings.FREELLMAPI_BASE_URL,
                                 api_key=settings.FREELLMAPI_API_KEY.get_secret_value(),
                                 timeout=settings.WEB_SEARCH_TIMEOUT)
    gaps, candidates = repo.gaps(), repo.candidates()
    known = {c.url for c in candidates}
    sites = " OR ".join(f"site:{d}" for d in OFFICIAL_DOMAINS)
    for gap in sorted((g for g in gaps.values() if g.status == "open"), key=lambda g: -g.priority)[:top]:
        response = await client.search(query=f"{gap.question} {sites}", max_results=10)
        new = candidates_from_search(gap, [r.model_dump() for r in response.results], known)
        candidates += new
        known |= {c.url for c in new}
        gap.status = "searching"
    repo.save_candidates(candidates)
    repo.save_gaps(gaps)
    return {"candidates": len(candidates), "pending": sum(c.status == "pending" for c in candidates)}


def review(repo: ImprovementRepository) -> dict:
    gaps, candidates = repo.gaps(), repo.candidates()
    for candidate in [c for c in candidates if c.status == "pending"]:
        gap = gaps.get(candidate.gap)
        print(f"\nGap: {gap.question if gap else candidate.gap}\n{candidate.title}\n{candidate.url}\n{candidate.snippet}")
        answer = input("[a]pprove / [r]eject / [s]kip / [q]uit > ").strip().lower()
        if answer == "q":
            break
        if answer in ("a", "r"):
            candidate.status = "approved" if answer == "a" else "rejected"
            candidate.reviewer_note = input("note (optional) > ").strip()
    repo.save_candidates(candidates)
    return {status: sum(c.status == status for c in candidates) for status in ("pending", "approved", "rejected", "staged")}


async def stage(repo: ImprovementRepository) -> dict:
    from app.infrastructure.providers.web_page import SafeWebPageFetcher, WebPageError

    fetcher, candidates, staged, failed = SafeWebPageFetcher(), repo.candidates(), [], []
    for candidate in [c for c in candidates if c.status == "approved"]:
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
    parser.add_argument("command", choices=("collect", "gaps", "discover", "review", "stage", "queue"))
    parser.add_argument("--root", default="../dataset2/derived/improvement")
    parser.add_argument("--e2e", nargs="*", default=[])
    parser.add_argument("--feedback-days", type=int)
    parser.add_argument("--top", type=int, default=10)
    parser.add_argument("--out", type=Path, default=Path("evaluation/retrieval/feedback_questions.jsonl"))
    args = parser.parse_args()
    repo = ImprovementRepository(args.root)

    if args.command == "collect":
        result = collect(repo, args.e2e, args.feedback_days)
    elif args.command == "gaps":
        result = [{"priority": g.priority, "status": g.status, "question": g.question, "signals": g.signals}
                  for g in sorted(repo.gaps().values(), key=lambda g: -g.priority)[:args.top]]
    elif args.command == "discover":
        result = asyncio.run(discover(repo, args.top))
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
