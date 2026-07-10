from fastapi import Depends, FastAPI

from app.codex_bridge import ask_codex
from app.commands import CommandRouter
from app.config import Settings, get_settings
from app.ollama import ask_ollama
from app.schemas import (
    AskRequest,
    AskResponse,
    ChatCompletionChoice,
    ChatCompletionMessage,
    ChatCompletionRequest,
    ChatCompletionResponse,
    CommandRequest,
    CommandResponse,
)
from app.security import require_token
from app.voice_ws import register_voice_routes
import time
import uuid

app = FastAPI(title="Glass Agent", version="0.1.0")
router = CommandRouter()
register_voice_routes(app)


@app.on_event("startup")
async def validate_configuration() -> None:
    """Fail closed before accepting requests with an unsafe configuration."""
    get_settings()


@app.get("/health")
async def health(settings: Settings = Depends(get_settings)) -> dict[str, str]:
    return {"ok": "true", "model": settings.ollama_model}


@app.post("/command", dependencies=[Depends(require_token)])
async def command(
    request: CommandRequest,
    settings: Settings = Depends(get_settings),
) -> CommandResponse:
    ok, label, output, needs_confirmation, token = await router.handle(
        request.text,
        settings,
        request.confirm_token,
    )
    return CommandResponse(
        ok=ok,
        command=label,
        output=output,
        needs_confirmation=needs_confirmation,
        confirm_token=token,
    )


@app.post("/ask", dependencies=[Depends(require_token)])
async def ask(request: AskRequest, settings: Settings = Depends(get_settings)) -> AskResponse:
    return AskResponse(ok=True, answer=await ask_ollama(request.question, settings))


@app.post("/", dependencies=[Depends(require_token)])
@app.post("/v1/chat/completions", dependencies=[Depends(require_token)])
async def chat_completions(
    request: ChatCompletionRequest,
    settings: Settings = Depends(get_settings),
) -> ChatCompletionResponse:
    answer = await ask_codex(request.messages, settings)
    model = request.model or settings.codex_model or "codex"
    return ChatCompletionResponse(
        id=f"chatcmpl-{uuid.uuid4().hex}",
        created=int(time.time()),
        model=model,
        choices=[
            ChatCompletionChoice(
                message=ChatCompletionMessage(content=answer),
            )
        ],
    )
