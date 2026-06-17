import asyncio
import os
import shutil
from dataclasses import dataclass

from app.config import Settings


@dataclass(frozen=True)
class ExecResult:
    ok: bool
    output: str
    code: int | None = None


async def run_command(args: list[str], settings: Settings, cwd: str | None = None) -> ExecResult:
    if not args:
        return ExecResult(ok=False, output="No command provided")

    if shutil.which(args[0]) is None:
        return ExecResult(ok=False, output=f"Command not found: {args[0]}")

    try:
        proc = await asyncio.create_subprocess_exec(
            *args,
            cwd=cwd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env=_safe_env(),
        )
        stdout, _ = await asyncio.wait_for(
            proc.communicate(),
            timeout=settings.command_timeout_seconds,
        )
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return ExecResult(ok=False, output=f"Timed out after {settings.command_timeout_seconds:g}s")

    text = stdout.decode("utf-8", errors="replace").strip()
    return ExecResult(ok=proc.returncode == 0, output=text or "(no output)", code=proc.returncode)


def _safe_env() -> dict[str, str]:
    allowed = {
        "HOME",
        "PATH",
        "KUBECONFIG",
        "DOCKER_HOST",
        "AWS_PROFILE",
        "AWS_REGION",
        "AWS_DEFAULT_REGION",
        "TERRAFORM_CLI_CONFIG_FILE",
    }
    env = {key: value for key, value in os.environ.items() if key in allowed}
    env.setdefault("PATH", "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin")
    return env
