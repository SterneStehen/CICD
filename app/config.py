from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        populate_by_name=True,
    )

    app_name: str = "Glass Agent"
    api_token: str = Field(validation_alias="GLASS_AGENT_TOKEN")
    ollama_url: str = Field(default="http://localhost:11434", validation_alias="OLLAMA_URL")
    ollama_model: str = Field(default="qwen2.5:3b", validation_alias="OLLAMA_MODEL")
    command_timeout_seconds: float = Field(default=12, validation_alias="COMMAND_TIMEOUT_SECONDS")
    codex_timeout_seconds: float = Field(default=28, validation_alias="CODEX_TIMEOUT_SECONDS")
    codex_cwd: str = Field(default="/workspace", validation_alias="CODEX_CWD")
    codex_home: str = Field(default="/codex-home", validation_alias="CODEX_HOME")
    codex_model: str | None = Field(default=None, validation_alias="CODEX_MODEL")
    codex_sandbox: str = Field(default="read-only", validation_alias="CODEX_SANDBOX")
    stt_backend: Literal["faster-whisper", "mock"] = Field(
        default="faster-whisper",
        validation_alias="STT_BACKEND",
    )
    stt_model: str = Field(default="base", validation_alias="STT_MODEL")
    stt_language: str | None = Field(default=None, validation_alias="STT_LANGUAGE")
    stt_compute_type: str = Field(default="int8", validation_alias="STT_COMPUTE_TYPE")
    stt_mock_transcript: str = Field(default="Hello Codex", validation_alias="STT_MOCK_TRANSCRIPT")
    voice_max_audio_seconds: int = Field(default=20, validation_alias="VOICE_MAX_AUDIO_SECONDS")
    voice_max_answer_chars: int = Field(default=1500, validation_alias="VOICE_MAX_ANSWER_CHARS")
    log_tail_lines: int = Field(default=80, validation_alias="LOG_TAIL_LINES")
    kubectl_namespace: str | None = Field(default=None, validation_alias="KUBECTL_NAMESPACE")
    mode: Literal["safe", "operator"] = Field(default="safe", validation_alias="AGENT_MODE")

    @field_validator("api_token")
    @classmethod
    def require_secure_api_token(cls, value: str) -> str:
        unsafe_values = {
            "change-me",
            "change-this-long-random-token",
            "replace-with-a-random-token",
        }
        if value in unsafe_values or value.upper().startswith("REPLACE_") or len(value) < 32:
            raise ValueError(
                "GLASS_AGENT_TOKEN must be a unique random value of at least 32 characters"
            )
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
