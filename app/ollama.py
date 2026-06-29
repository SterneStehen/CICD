import httpx

from app.config import Settings


async def ask_ollama(question: str, settings: Settings) -> str:
    prompt = (
        "You are a concise DevOps assistant for smart glasses. "
        "Respond in English only, even when the user writes in another language. "
        "Answer in short, actionable text. Prefer commands and checks when useful.\n\n"
        f"Question: {question}"
    )
    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.post(
            f"{settings.ollama_url.rstrip('/')}/api/generate",
            json={
                "model": settings.ollama_model,
                "prompt": prompt,
                "stream": False,
            },
        )
        response.raise_for_status()
    data = response.json()
    return str(data.get("response", "")).strip() or "(empty model response)"
