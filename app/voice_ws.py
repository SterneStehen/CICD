import json
from dataclasses import dataclass, field

from fastapi import WebSocket, WebSocketDisconnect

from app.codex_bridge import ask_codex
from app.config import Settings, get_settings
from app.schemas import ChatMessage
from app.stt import max_pcm_bytes, transcribe_pcm


@dataclass
class VoiceSession:
    pcm: bytearray = field(default_factory=bytearray)
    started: bool = False


def register_voice_routes(app) -> None:
    @app.websocket("/g2/ws")
    async def g2_voice_ws(websocket: WebSocket) -> None:
        settings = get_settings()
        if not _is_authorized(websocket, settings):
            await websocket.close(code=1008, reason="Unauthorized")
            return

        await websocket.accept()
        session = VoiceSession()
        limit = max_pcm_bytes(settings)

        try:
            while True:
                message = await websocket.receive()
                if message.get("text") is not None:
                    await _handle_text(websocket, session, message["text"], settings)
                    if not session.started and session.pcm:
                        pcm = bytes(session.pcm)
                        session.pcm.clear()
                        await _process_audio(websocket, pcm, settings)
                elif message.get("bytes") is not None:
                    if not session.started:
                        continue
                    session.pcm.extend(message["bytes"])
                    if len(session.pcm) > limit:
                        await _send_error(websocket, "Recording is too long. Please try a shorter prompt.")
                        session.started = False
                        session.pcm.clear()
        except WebSocketDisconnect:
            return


async def _handle_text(
    websocket: WebSocket,
    session: VoiceSession,
    raw: str,
    settings: Settings,
) -> None:
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        await _send_error(websocket, "Invalid JSON message.")
        return

    kind = payload.get("type")
    if kind == "start":
        session.started = True
        session.pcm.clear()
        await _send_status(websocket, "Listening...")
        return

    if kind == "stop":
        session.started = False
        if not session.pcm:
            await _send_error(websocket, "No audio was received.")
        return

    if kind == "ping":
        await websocket.send_json({"type": "pong"})
        return

    await _send_error(websocket, f"Unknown message type: {kind}")


async def _process_audio(websocket: WebSocket, pcm: bytes, settings: Settings) -> None:
    try:
        await _send_status(websocket, "Transcribing...")
        transcript = await transcribe_pcm(pcm, settings)
        await websocket.send_json({"type": "transcript", "text": transcript})

        await _send_status(websocket, "Thinking...")
        answer = await ask_codex([ChatMessage(role="user", content=transcript)], settings)
        if len(answer) > settings.voice_max_answer_chars:
            answer = answer[: settings.voice_max_answer_chars - 30].rstrip() + "\n...truncated..."
        await websocket.send_json({"type": "answer", "text": answer})
    except Exception:
        await _send_error(websocket, "The voice request could not be processed. Check the server logs.")


def _is_authorized(websocket: WebSocket, settings: Settings) -> bool:
    # A token in the query string is supported for constrained G2 clients.
    # It should be used only over a private network: URLs can be logged.
    token = websocket.query_params.get("token")
    if token == settings.api_token:
        return True

    authorization = websocket.headers.get("authorization")
    return authorization == f"Bearer {settings.api_token}"


async def _send_status(websocket: WebSocket, text: str) -> None:
    await websocket.send_json({"type": "status", "text": text})


async def _send_error(websocket: WebSocket, text: str) -> None:
    await websocket.send_json({"type": "error", "text": text})
