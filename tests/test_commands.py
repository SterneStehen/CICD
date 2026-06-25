from app.commands import CommandRouter
from app.config import Settings
import pytest


pytestmark = pytest.mark.asyncio
TEST_TOKEN = "test-token-which-is-long-enough-for-security-checks"


async def test_status_returns_snapshot() -> None:
    router = CommandRouter()
    ok, command, output, needs_confirmation, token = await router.handle(
        "memory",
        Settings(api_token=TEST_TOKEN),
    )

    assert ok is True
    assert command == "status"
    assert "RAM" in output
    assert needs_confirmation is False
    assert token is None


async def test_unknown_command_is_rejected() -> None:
    router = CommandRouter()
    ok, command, output, needs_confirmation, token = await router.handle(
        "rm -rf /",
        Settings(api_token=TEST_TOKEN),
    )

    assert ok is False
    assert command == "unknown"
    assert "Unknown command" in output
    assert needs_confirmation is False
    assert token is None


async def test_mutating_kubectl_requires_confirmation() -> None:
    router = CommandRouter()
    ok, command, output, needs_confirmation, token = await router.handle(
        "kubectl delete pod api-123",
        Settings(api_token=TEST_TOKEN),
    )

    assert ok is True
    assert command == "kubectl delete pod api-123"
    assert "Confirmation required" in output
    assert needs_confirmation is True
    assert token
