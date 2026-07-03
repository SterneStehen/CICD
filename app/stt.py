import asyncio
import os
import tempfile
import wave
from functools import lru_cache
from pathlib import Path

from app.config import Settings


SAMPLE_RATE = 16_000
SAMPLE_WIDTH_BYTES = 2
CHANNELS = 1


async def transcribe_pcm(pcm: bytes, settings: Settings) -> str:
    if settings.stt_backend == "mock":
        return settings.stt_mock_transcript

    wav_path = _write_wav(pcm)
    try:
        return await asyncio.to_thread(_transcribe_wav, wav_path, settings)
    finally:
        wav_path.unlink(missing_ok=True)


def max_pcm_bytes(settings: Settings) -> int:
    return settings.voice_max_audio_seconds * SAMPLE_RATE * SAMPLE_WIDTH_BYTES * CHANNELS


def _write_wav(pcm: bytes) -> Path:
    fd, raw_path = tempfile.mkstemp(prefix="addcodexai-", suffix=".wav")
    os.close(fd)
    Path(raw_path).unlink(missing_ok=True)
    path = Path(raw_path)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(CHANNELS)
        wav.setsampwidth(SAMPLE_WIDTH_BYTES)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm)
    return path


def _transcribe_wav(path: Path, settings: Settings) -> str:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed. Install the voice extra or set STT_BACKEND=mock."
        ) from exc

    model = _get_model(settings.stt_model, settings.stt_compute_type)
    segments, _info = model.transcribe(
        str(path),
        language=settings.stt_language,
        vad_filter=True,
    )
    text = " ".join(segment.text.strip() for segment in segments).strip()
    if not text:
        raise RuntimeError("Could not transcribe speech.")
    return text


@lru_cache(maxsize=4)
def _get_model(model_name: str, compute_type: str):
    from faster_whisper import WhisperModel

    return WhisperModel(model_name, device="cpu", compute_type=compute_type)
