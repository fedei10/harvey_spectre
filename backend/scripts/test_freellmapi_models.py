"""Smoke-test every FreeLLMAPI model: list the catalog, then send one small
chat completion to each model and report status, latency and token usage.

    PYTHONPATH=. venv/bin/python scripts/test_freellmapi_models.py
    PYTHONPATH=. venv/bin/python scripts/test_freellmapi_models.py --models qwen,deepseek --json
"""
import argparse
import asyncio
import json
import time

import httpx

from app.core.config import settings

DEFAULT_PROMPT = "Reply with exactly: ok"


async def list_models(client: httpx.AsyncClient) -> list[dict]:
    response = await client.get("models", params={"execution_status": "ready"})
    response.raise_for_status()
    payload = response.json()
    models = {}
    for entry in payload.get("data", []):
        if isinstance(entry, dict) and isinstance(entry.get("id"), str) and entry["id"]:
            models[entry["id"]] = entry
    return list(models.values())


async def test_model(client: httpx.AsyncClient, model_id: str, prompt: str,
                     max_tokens: int) -> dict:
    started = time.perf_counter()
    result = {"model": model_id, "ok": False, "latency_ms": None,
              "reply": None, "error": None, "usage": None}
    try:
        response = await client.post(
            "chat/completions",
            json={
                "model": model_id,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_tokens,
                "temperature": 0,
            },
        )
        result["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        if response.status_code != 200:
            result["error"] = f"HTTP {response.status_code}: {response.text[:200]}"
            return result
        payload = response.json()
        result["usage"] = payload.get("usage")
        choices = payload.get("choices") or []
        if choices:
            message = choices[0].get("message") or {}
            content = message.get("content")
            result["reply"] = content if isinstance(content, str) else json.dumps(content)[:200]
            result["ok"] = bool(result["reply"])
        if not result["reply"]:
            result["error"] = "empty completion"
    except Exception as exc:  # noqa: BLE001 - report any transport/provider failure
        result["latency_ms"] = round((time.perf_counter() - started) * 1000, 1)
        result["error"] = str(exc)[:300]
    return result


async def main(args) -> list[dict]:
    base_url = settings.FREELLMAPI_BASE_URL.rstrip("/")
    api_key = settings.FREELLMAPI_API_KEY.get_secret_value()
    headers = {"Authorization": f"Bearer {api_key}"}

    async with httpx.AsyncClient(base_url=base_url, headers=headers,
                                 timeout=settings.FREELLMAPI_TIMEOUT) as client:
        models = await list_models(client)
        if args.models:
            wanted = [m.strip().lower() for m in args.models.split(",") if m.strip()]
            models = [m for m in models if any(w in m["id"].lower() for w in wanted)]
        if args.limit:
            models = models[: args.limit]

        semaphore = asyncio.Semaphore(args.concurrency)

        async def bounded(model: dict) -> dict:
            async with semaphore:
                return await test_model(client, model["id"], args.prompt, args.max_tokens)

        return await asyncio.gather(*(bounded(m) for m in models))


def print_table(results: list[dict]) -> None:
    print(f"{'model':<48} {'status':<7} {'latency':>9}  reply")
    print("-" * 100)
    for row in results:
        status = "ok" if row["ok"] else "FAIL"
        latency = f"{row['latency_ms']} ms" if row["latency_ms"] is not None else "-"
        detail = row["reply"] or row["error"] or ""
        print(f"{row['model'][:47]:<48} {status:<7} {latency:>9}  {str(detail)[:60]}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--models", help="comma-separated substrings to filter model ids")
    parser.add_argument("--limit", type=int, help="test at most N models")
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--max-tokens", type=int, default=16)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--json", action="store_true", help="print raw JSON results")
    args = parser.parse_args()

    results = asyncio.run(main(args))
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print_table(results)
        failed = [r for r in results if not r["ok"]]
        print(f"\n{len(results) - len(failed)}/{len(results)} models passed")
        if failed:
            raise SystemExit(1)
