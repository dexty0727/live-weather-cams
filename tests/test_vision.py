"""Claude vision classifier with a fake Anthropic client (no API calls)."""
from types import SimpleNamespace

import httpx
import respx

from app.models import Camera, VisionResult
from app.providers.vision import ClaudeVisionClassifier

IMG = "https://img.example/cam.jpg"


class FakeMessages:
    def __init__(self, response):
        self.response = response
        self.kwargs = None

    async def parse(self, **kwargs):
        self.kwargs = kwargs
        return self.response


def fake_client(response):
    msgs = FakeMessages(response)
    return SimpleNamespace(beta=SimpleNamespace(messages=msgs)), msgs


def _result(conf=1.4):
    return VisionResult(precipitation="snow", sky="overcast", snow_on_ground=True, wet_surfaces=None,
                        light="day", visibility="poor", image_usable=True, confidence=conf, notes="snowing")


@respx.mock
async def test_classify_success_sends_image_and_schema():
    respx.get(IMG).mock(return_value=httpx.Response(200, content=b"\xff\xd8jpeg", headers={"content-type": "image/jpeg"}))
    client, msgs = fake_client(SimpleNamespace(stop_reason="end_turn", parsed_output=_result(), model="claude-opus-5-6"))
    async with httpx.AsyncClient() as http:
        out = await ClaudeVisionClassifier(http, "claude-opus-5-6", client=client).classify(
            Camera(id="c", provider="t", title="Cam", image_url=IMG))
    assert out.error is None and out.result.precipitation == "snow"
    assert out.result.confidence == 1.0  # clamped
    block = msgs.kwargs["messages"][0]["content"][0]
    assert block["type"] == "image" and block["source"]["media_type"] == "image/jpeg"
    assert msgs.kwargs["output_format"] is VisionResult
    assert msgs.kwargs["fallbacks"] == "default"


@respx.mock
async def test_classify_refusal_and_bad_image():
    respx.get(IMG).mock(return_value=httpx.Response(200, content=b"<html>", headers={"content-type": "text/html"}))
    client, _ = fake_client(None)
    async with httpx.AsyncClient() as http:
        out = await ClaudeVisionClassifier(http, "m", client=client).classify(Camera(id="c", provider="t", title="C", image_url=IMG))
    assert "unsupported image type" in out.error

    respx.get(IMG).mock(return_value=httpx.Response(200, content=b"png", headers={"content-type": "image/png"}))
    client, _ = fake_client(SimpleNamespace(stop_reason="refusal", parsed_output=None, model="m"))
    async with httpx.AsyncClient() as http:
        out = await ClaudeVisionClassifier(http, "m", client=client).classify(Camera(id="c", provider="t", title="C", image_url=IMG))
    assert out.result is None and "refusal" in out.error


async def test_classify_without_image():
    client, _ = fake_client(None)
    async with httpx.AsyncClient() as http:
        out = await ClaudeVisionClassifier(http, "m", client=client).classify(Camera(id="c", provider="t", title="C"))
    assert out.error == "camera has no image"
