import asyncio
import os
import tempfile
from pathlib import Path

from app.config import Settings
from app.schemas import ChatMessage


async def ask_codex(messages: list[ChatMessage], settings: Settings) -> str:
    prompt = _build_prompt(messages)
    if not prompt:
        return "I did not receive a question."

    output_path = Path(tempfile.mkstemp(prefix="glass-codex-", suffix=".txt")[1])
    cmd = [
        "codex",
        "exec",
        "--skip-git-repo-check",
        "--sandbox",
        settings.codex_sandbox,
        "-C",
        settings.codex_cwd,
        "-o",
        str(output_path),
    ]
    if settings.codex_model:
        cmd.extend(["--model", settings.codex_model])
    cmd.append(prompt)

    env = os.environ.copy()
    env["CODEX_HOME"] = settings.codex_home
    env["HOME"] = str(Path(settings.codex_home).parent)
    env.setdefault("SSL_CERT_FILE", "/etc/ssl/certs/ca-certificates.crt")
    env.setdefault("SSL_CERT_DIR", "/etc/ssl/certs")

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(),
            timeout=settings.codex_timeout_seconds,
        )
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return "Codex is still thinking. Please ask again or use Terminal Mode for this longer task."
    finally:
        pass

    try:
        answer = output_path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        answer = ""
    finally:
        output_path.unlink(missing_ok=True)

    if proc.returncode != 0:
        details = (stderr or stdout).decode("utf-8", errors="replace").strip()
        return _shorten(f"Codex failed: {details or 'unknown error'}")

    return _shorten(answer or stdout.decode("utf-8", errors="replace").strip() or "(empty response)")


def _build_prompt(messages: list[ChatMessage]) -> str:
    parts = [
        "You are Codex speaking through Even G2 smart glasses.",
        "Respond in English only, even when the user writes in another language.",
        "Answer conversationally, briefly, and clearly.",
        "Keep the final answer suitable for a tiny heads-up display.",
        "If the task requires long editing, deployment, or many commands, say to switch to Terminal Mode.",
        "",
        "Conversation:",
    ]
    for message in messages[-8:]:
        role = message.role.strip() or "user"
        content = message.content.strip()
        if content:
            parts.append(f"{role}: {content}")
    parts.append("")
    parts.append("assistant:")
    return "\n".join(parts)


def _shorten(text: str, limit: int = 1800) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 30].rstrip() + "\n...truncated..."
