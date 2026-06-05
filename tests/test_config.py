import pytest
from pydantic import ValidationError

from app.config import Settings


def test_rejects_short_api_token() -> None:
    with pytest.raises(ValidationError, match="GLASS_AGENT_TOKEN"):
        Settings(api_token="too-short")


def test_rejects_known_placeholder_token() -> None:
    with pytest.raises(ValidationError, match="GLASS_AGENT_TOKEN"):
        Settings(api_token="change-me")


def test_rejects_example_placeholder_token() -> None:
    with pytest.raises(ValidationError, match="GLASS_AGENT_TOKEN"):
        Settings(api_token="REPLACE_WITH_A_RANDOM_TOKEN_AT_LEAST_32_CHARACTERS")


def test_accepts_random_length_token() -> None:
    settings = Settings(api_token="x" * 32)
    assert settings.api_token == "x" * 32
