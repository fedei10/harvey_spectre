import httpx

from app.core.config import settings


async def get_available_models() -> list[dict[str, str]]:
    url = f"{settings.FREELLMAPI_BASE_URL.rstrip('/')}/models"
    headers = {"Authorization": f"Bearer {settings.FREELLMAPI_API_KEY.get_secret_value()}"}

    async with httpx.AsyncClient(timeout=settings.FREELLMAPI_TIMEOUT) as client:
        response = await client.get(
            url, headers=headers, params={"execution_status": "ready"}
        )
        response.raise_for_status()
        payload = response.json()

    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("Invalid FreeLLM model catalog")

    models = {}
    for entry in payload["data"]:
        if isinstance(entry, dict) and isinstance(entry.get("id"), str) and entry["id"]:
            model_id = entry["id"]
            name = entry.get("name")
            models[model_id] = {"id": model_id, "name": name if isinstance(name, str) and name else model_id}
            provider = entry.get("provider") or entry.get("owned_by")
            if isinstance(provider, str) and provider.strip():
                models[model_id]["provider"] = provider.strip()
    return list(models.values())
