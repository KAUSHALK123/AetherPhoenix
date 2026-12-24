import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from pydantic import BaseModel, Field


class TranscriptConfirmation(BaseModel):
    """Result returned by the Fix 1 input layer prior to planning."""

    raw_transcript: str
    confirmed_goal: str
    source: str = Field(default="text", description="text | voice_whisper_api | voice_local | voice_mock")
    was_edited: bool = False
    confirmed: bool = True
    metadata: dict[str, str] = Field(default_factory=dict)


class SpeechToTextProvider(Protocol):
    """Pluggable speech-to-text interface for voice goals."""

    name: str

    def transcribe(self, audio_path: str) -> str:
        """Transcribes an audio file path to plain text."""
        ...


@dataclass
class MockSTTProvider:
    """Deterministic STT provider for tests and offline verification."""

    canned_transcripts: dict[str, str] = field(default_factory=dict)
    default_transcript: str = "Open example.com and extract the page heading"
    name: str = "voice_mock"

    def transcribe(self, audio_path: str) -> str:
        p = Path(audio_path)
        if not p.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")
        if audio_path in self.canned_transcripts:
            return self.canned_transcripts[audio_path]
        if p.name in self.canned_transcripts:
            return self.canned_transcripts[p.name]
        return self.default_transcript


class WhisperLocalSTTProvider:
    """Local Whisper STT using `faster_whisper` or `openai-whisper` if installed."""

    name: str = "voice_local"

    def __init__(self, model_size: str = "base") -> None:
        self.model_size = model_size

    def transcribe(self, audio_path: str) -> str:
        p = Path(audio_path)
        if not p.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")
        try:
            from faster_whisper import WhisperModel  # type: ignore

            model = WhisperModel(self.model_size, compute_type="int8")
            segments, _ = model.transcribe(str(p))
            return " ".join(seg.text.strip() for seg in segments).strip()
        except ImportError:
            pass
        try:
            import whisper  # type: ignore

            model = whisper.load_model(self.model_size)
            res = model.transcribe(str(p))
            return str(res.get("text", "")).strip()
        except ImportError as exc:
            raise RuntimeError(
                "Local Whisper requested but neither `faster-whisper` nor `openai-whisper` is installed."
            ) from exc


class WhisperAPISTTProvider:
    """OpenAI-compatible `/v1/audio/transcriptions` Whisper API client."""

    name: str = "voice_whisper_api"

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        from llm_planner.providers import _load_dotenv_if_present

        _load_dotenv_if_present()
        openai_key = os.getenv("OPENAI_API_KEY", "")
        groq_key = os.getenv("GROQ_API_KEY", "")
        if api_key:
            self.api_key = api_key
            self.base_url = (base_url or os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
            self.model = model or "whisper-1"
        elif openai_key:
            self.api_key = openai_key
            self.base_url = (base_url or os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
            self.model = model or "whisper-1"
        elif groq_key:
            self.api_key = groq_key
            self.base_url = (base_url or os.getenv("GROQ_BASE_URL") or "https://api.groq.com/openai/v1").rstrip("/")
            self.model = model or os.getenv("GROQ_WHISPER_MODEL") or "whisper-large-v3-turbo"
        else:
            self.api_key = ""
            self.base_url = (base_url or os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
            self.model = model or "whisper-1"

    def transcribe(self, audio_path: str) -> str:
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY is not set for Whisper API transcription.")
        p = Path(audio_path)
        if not p.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        import uuid
        import urllib.request

        boundary = f"----AetherBoundary{uuid.uuid4().hex}"
        audio_bytes = p.read_bytes()
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="model"\r\n\r\n{self.model}\r\n'
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{p.name}"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8") + audio_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

        req = urllib.request.Request(
            f"{self.base_url}/audio/transcriptions",
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "User-Agent": "AetherPhoenix/1.0",
            },
            method="POST",
        )
        import json

        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        return str(payload.get("text", "")).strip()


def build_default_stt_provider(mode: str | None = None) -> SpeechToTextProvider:
    """Selects STT backend from `VOICE_STT_PROVIDER` env var or explicit mode."""
    selected = (mode or os.getenv("VOICE_STT_PROVIDER") or "auto").lower().strip()
    if selected == "mock":
        return MockSTTProvider()
    if selected == "api":
        return WhisperAPISTTProvider()
    if selected == "local":
        return WhisperLocalSTTProvider()
    # auto: prefer OpenAI or Groq Whisper API if key present, else local whisper, else clean error on use
    from llm_planner.providers import _load_dotenv_if_present

    _load_dotenv_if_present()
    if os.getenv("OPENAI_API_KEY") or os.getenv("GROQ_API_KEY"):
        return WhisperAPISTTProvider()
    return WhisperLocalSTTProvider()


class GoalInputLayer:
    """
    Unified Fix 1 input layer accepting either plain text or voice audio,
    returning a transcript that the user can confirm or edit prior to execution.
    """

    def __init__(self, stt_provider: SpeechToTextProvider | None = None) -> None:
        self.stt = stt_provider or build_default_stt_provider()

    def from_text(self, text: str) -> TranscriptConfirmation:
        cleaned = (text or "").strip()
        return TranscriptConfirmation(
            raw_transcript=cleaned,
            confirmed_goal=cleaned,
            source="text",
            was_edited=False,
            confirmed=bool(cleaned),
        )

    def from_voice(
        self,
        audio_path: str,
        confirm_fn: Callable[[str], str | None] | None = None,
    ) -> TranscriptConfirmation:
        """
        Transcribes `audio_path`, shows/passes the transcript to `confirm_fn`
        so the user can confirm (return same string) or edit (return edited string),
        or cancel (return None / empty string).
        """
        transcript = self.stt.transcribe(audio_path).strip()
        if confirm_fn is None:
            return TranscriptConfirmation(
                raw_transcript=transcript,
                confirmed_goal=transcript,
                source=self.stt.name,
                was_edited=False,
                confirmed=False,  # Pending user confirmation before executing
            )

        edited = confirm_fn(transcript)
        if edited is None or not str(edited).strip():
            return TranscriptConfirmation(
                raw_transcript=transcript,
                confirmed_goal="",
                source=self.stt.name,
                was_edited=False,
                confirmed=False,
            )
        final_text = str(edited).strip()
        return TranscriptConfirmation(
            raw_transcript=transcript,
            confirmed_goal=final_text,
            source=self.stt.name,
            was_edited=(final_text != transcript),
            confirmed=True,
        )
