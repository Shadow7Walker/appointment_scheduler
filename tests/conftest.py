import io
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import pytest
from PIL import Image

from app.config import Settings


@dataclass
class FakeResponse:
    text: str | None


class FakeAsyncModels:
    def __init__(self, responses: Sequence[FakeResponse | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    async def generate_content(self, **kwargs: Any) -> FakeResponse:
        self.calls.append(kwargs)
        if not self._responses:
            raise AssertionError("FakeAsyncModels ran out of queued responses.")
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeAio:
    def __init__(self, responses: Sequence[FakeResponse | Exception]) -> None:
        self.models = FakeAsyncModels(responses)


class FakeGeminiClient:
    """Minimal async-compatible stub for `google.genai.Client`."""

    def __init__(self, responses: Sequence[FakeResponse | Exception]) -> None:
        self.aio = FakeAio(responses)
        self.closed = False

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        GEMINI_API_KEY="test-api-key",
        GEMINI_MODEL="gemini-2.5-flash",
        DEFAULT_TIMEZONE="Asia/Kolkata",
        MIN_CONFIDENCE_THRESHOLD=0.5,
        MAX_IMAGE_SIZE_MB=1,
        AUTO_OPEN_BROWSER=False,
        _env_file=None,
    )


@pytest.fixture
def sample_png_bytes() -> bytes:
    buffer = io.BytesIO()
    image = Image.new("RGB", (64, 32), color=(255, 255, 255))
    image.save(buffer, format="PNG")
    return buffer.getvalue()
