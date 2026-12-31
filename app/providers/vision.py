"""Read weather from a webcam image with Claude (vision + structured outputs).

The camera AI is an *extra* signal, never the source of truth for numbers: the report compares
its label against the weather model and METAR, and every result is logged so you can measure
its precision/recall later (see app/analytics.py).

Auth: the Anthropic SDK reads ANTHROPIC_API_KEY (or an `ant auth login` profile) from the environment.
"""
from __future__ import annotations

import base64
import logging

import anthropic
import httpx
import pydantic

from app.models import Camera, CameraVision, VisionResult

log = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 5 * 1024 * 1024
SUPPORTED_MEDIA = {"image/jpeg", "image/png", "image/webp", "image/gif"}

SYSTEM_PROMPT = """You label weather conditions in outdoor webcam snapshots for a live weather app.
Report only what is visible in this image right now; do not guess from location or season.
Precipitation: 'rain' covers drizzle, showers and visible rain streaks or drops on the lens;
'snow' covers falling snow or sleet; use 'unknown' when the image is too dark, small or blurry to tell.
Set image_usable to false for black/grey frames, error placeholders, indoor views or a blocked lens.
Confidence is about the precipitation label: about 0.9 for obvious cases, about 0.5 when unsure."""


class ClaudeVisionClassifier:
    def __init__(self, http: httpx.AsyncClient, model: str, effort: str = "low",
                 client: anthropic.AsyncAnthropic | None = None) -> None:
        self.http = http
        self.model = model
        self.effort = effort
        self.client = client or anthropic.AsyncAnthropic()

    async def _fetch_image(self, url: str) -> tuple[str, str]:
        resp = await self.http.get(url, follow_redirects=True)
        resp.raise_for_status()
        media = resp.headers.get("content-type", "image/jpeg").split(";")[0].strip().lower()
        if media not in SUPPORTED_MEDIA:
            raise ValueError(f"unsupported image type {media}")
        if len(resp.content) > MAX_IMAGE_BYTES:
            raise ValueError("image too large")
        return media, base64.standard_b64encode(resp.content).decode("ascii")

    async def classify(self, camera: Camera) -> CameraVision:
        if not camera.image_url:
            return CameraVision(camera_id=camera.id, model=self.model, error="camera has no image")
        try:
            media, data = await self._fetch_image(camera.image_url)
        except (httpx.HTTPError, ValueError) as e:
            return CameraVision(camera_id=camera.id, model=self.model, error=f"image fetch failed: {e}")

        try:
            response = await self.client.beta.messages.parse(
                model=self.model,
                max_tokens=4096,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",  # if the model declines, the API retries on a fallback model
                output_config={"effort": self.effort},
                system=SYSTEM_PROMPT,
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "image", "source": {"type": "base64", "media_type": media, "data": data}},
                        {"type": "text", "text": f"Webcam: {camera.title}. Label the current weather."},
                    ],
                }],
                output_format=VisionResult,
            )
        except pydantic.ValidationError as e:
            return CameraVision(camera_id=camera.id, model=self.model, error=f"unparseable output: {e.error_count()} errors")
        except anthropic.AuthenticationError:
            return CameraVision(camera_id=camera.id, model=self.model, error="Anthropic credentials missing or invalid")
        except anthropic.RateLimitError:
            return CameraVision(camera_id=camera.id, model=self.model, error="Anthropic rate limit")
        except anthropic.APIStatusError as e:
            return CameraVision(camera_id=camera.id, model=self.model, error=f"Anthropic API error {e.status_code}")
        except anthropic.APIConnectionError:
            return CameraVision(camera_id=camera.id, model=self.model, error="cannot reach Anthropic API")

        if response.stop_reason != "end_turn" or response.parsed_output is None:
            return CameraVision(camera_id=camera.id, model=self.model, error=f"no usable output ({response.stop_reason})")
        result: VisionResult = response.parsed_output
        result.confidence = max(0.0, min(1.0, result.confidence))
        return CameraVision(camera_id=camera.id, model=response.model or self.model, result=result)


class DisabledVision:
    async def classify(self, camera: Camera) -> CameraVision:  # pragma: no cover - trivial
        return CameraVision(camera_id=camera.id, model="none", error="vision disabled")
