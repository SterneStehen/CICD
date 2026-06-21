import hashlib
import re
import secrets
import time
from dataclasses import dataclass

from app.config import Settings
from app.executor import ExecResult, run_command
from app.metrics import system_snapshot


@dataclass
class PendingCommand:
    args: list[str]
    label: str
    expires_at: float


class CommandRouter:
    def __init__(self) -> None:
        self._pending: dict[str, PendingCommand] = {}

    async def handle(
        self,
        text: str,
        settings: Settings,
        confirm_token: str | None = None,
    ) -> tuple[bool, str, str, bool, str | None]:
        normalized = _normalize(text)

        if confirm_token:
            return await self._confirm(confirm_token, settings)

        if normalized in {"help", "commands", "?"}:
            return True, "help", HELP_TEXT, False, None

        if normalized in {"cpu", "ram", "memory", "mem", "disk", "status", "stats"}:
            return True, "status", system_snapshot(), False, None

        if normalized in {"docker", "docker ps", "containers"}:
            result = await run_command(["docker", "ps", "--format", DOCKER_FORMAT], settings)
            return result.ok, "docker ps", result.output, False, None

        if normalized in {"pods", "k pods", "kubectl pods", "kubectl get pods"}:
            args = ["kubectl", "get", "pods"]
            if settings.kubectl_namespace:
                args.extend(["-n", settings.kubectl_namespace])
            result = await run_command(args, settings)
            return result.ok, "kubectl get pods", result.output, False, None

        if normalized.startswith("logs "):
            return await self._logs(normalized, settings)

        if normalized.startswith("restart "):
            return self._needs_confirmation(
                ["systemctl", "restart", normalized.removeprefix("restart ").strip()],
                f"restart {normalized.removeprefix('restart ').strip()}",
            )

        if normalized.startswith("kubectl "):
            return await self._kubectl(normalized, settings)

        if normalized.startswith("git "):
            return await self._git(normalized, settings)

        if normalized.startswith("terraform "):
            return self._terraform(normalized, settings)

        return (
            False,
            "unknown",
            "Unknown command. Send 'help' for supported commands.",
            False,
            None,
        )

    async def _confirm(self, token: str, settings: Settings) -> tuple[bool, str, str, bool, str | None]:
        pending = self._pending.pop(token, None)
        if not pending or pending.expires_at < time.time():
            return False, "confirm", "Confirmation token expired or not found.", False, None
        result = await run_command(pending.args, settings)
        return result.ok, pending.label, result.output, False, None

    async def _logs(self, normalized: str, settings: Settings) -> tuple[bool, str, str, bool, str | None]:
        name = normalized.removeprefix("logs ").strip()
        if not _is_safe_name(name):
            return False, "logs", "Use a simple pod/container name.", False, None

        args = ["kubectl", "logs", name, "--tail", str(settings.log_tail_lines)]
        if settings.kubectl_namespace:
            args[2:2] = ["-n", settings.kubectl_namespace]
        result = await run_command(args, settings)
        return result.ok, f"logs {name}", _compact(result.output), False, None

    async def _kubectl(
        self,
        normalized: str,
        settings: Settings,
    ) -> tuple[bool, str, str, bool, str | None]:
        args = normalized.split()
        action = args[1] if len(args) > 1 else ""
        if action in {"get", "describe", "logs", "top", "config"}:
            result = await run_command(args, settings)
            return result.ok, normalized, _compact(result.output), False, None
        if action in {"rollout", "delete", "apply", "scale", "cordon", "drain", "uncordon"}:
            return self._needs_confirmation(args, normalized)
        return False, normalized, "kubectl action is not allowed.", False, None

    async def _git(
        self,
        normalized: str,
        settings: Settings,
    ) -> tuple[bool, str, str, bool, str | None]:
        args = normalized.split()
        action = args[1] if len(args) > 1 else ""
        if action in {"status", "log", "branch", "diff", "show"}:
            result = await run_command(args, settings)
            return result.ok, normalized, _compact(result.output), False, None
        if action in {"pull", "fetch"} and settings.mode == "operator":
            return self._needs_confirmation(args, normalized)
        return False, normalized, "git action is not allowed.", False, None

    def _terraform(self, normalized: str, settings: Settings) -> tuple[bool, str, str, bool, str | None]:
        args = normalized.split()
        action = args[1] if len(args) > 1 else ""
        if action in {"plan", "show", "state", "version"}:
            return self._needs_confirmation(args, normalized)
        if action in {"apply", "destroy"} and settings.mode == "operator":
            return self._needs_confirmation(args, normalized)
        return False, normalized, "terraform action is not allowed.", False, None

    def _needs_confirmation(self, args: list[str], label: str) -> tuple[bool, str, str, bool, str]:
        token = _token_for(label)
        self._pending[token] = PendingCommand(
            args=args,
            label=label,
            expires_at=time.time() + 120,
        )
        return (
            True,
            label,
            f"Confirmation required. Re-send with confirm_token={token}",
            True,
            token,
        )


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _token_for(label: str) -> str:
    seed = f"{label}:{time.time()}:{secrets.token_hex(8)}"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]


def _is_safe_name(value: str) -> bool:
    return bool(re.fullmatch(r"[a-zA-Z0-9._:-]+", value))


def _compact(output: str, max_chars: int = 3500) -> str:
    if len(output) <= max_chars:
        return output
    return output[: max_chars - 40].rstrip() + "\n...truncated for glasses display..."


DOCKER_FORMAT = (
    "table {{.Names}}\\t{{.Image}}\\t{{.Status}}\\t{{.Ports}}"
)

HELP_TEXT = """Commands:
status | cpu | memory | disk
docker | docker ps
pods | kubectl get pods
logs <pod>
kubectl get|describe|logs|top|config ...
git status|log|branch|diff|show
terraform plan|show|state|version
restart <service>"""
