"""Adapters against recorded response shapes. These prove the contract we coded, not that the live services answer."""

import base64
import json

import httpx
import pytest
import respx

from lumenos.errors import Unsupported
from lumenos.providers.base import ProviderError, ProviderRequest, Reference
from lumenos.providers.bfl import BFLAdapter
from lumenos.providers.fixture import FixtureAdapter
from lumenos.providers.gemini import GeminiAdapter
from lumenos.providers.openai import OpenAIAdapter
from lumenos.providers.registry import all_models, clean_params

PNG = b"\x89PNG-not-really"
B64 = base64.b64encode(PNG).decode()


def request(adapter, refs=0, **params):
    model = adapter.models()[0]
    return ProviderRequest(model, "A chair", clean_params(model, params, refs), [Reference("image/png", b"ref")] * refs)


@respx.mock
def test_openai_generate_and_edit():
    route = respx.post("https://api.openai.com/v1/images/generations").respond(json={"data": [{"b64_json": B64}], "usage": {"total_tokens": 9}})
    out = OpenAIAdapter().submit("k", request(OpenAIAdapter(), aspect_ratio="3:2", quality="low"))
    assert out.images == [PNG] and out.meta["usage"]["total_tokens"] == 9
    sent = json.loads(route.calls[0].request.content)
    assert sent["size"] == "1536x1024" and sent["quality"] == "low" and sent["model"] == "gpt-image-2.6-flare"
    assert route.calls[0].request.headers["authorization"] == "Bearer k"
    edit = respx.post("https://api.openai.com/v1/images/edits").respond(json={"data": [{"b64_json": B64}]})
    OpenAIAdapter().submit("k", request(OpenAIAdapter(), refs=2))
    assert edit.calls[0].request.content.count(b'name="image[]"') == 2


@respx.mock
def test_gemini_skips_thoughts_and_reports_blocks():
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.1-flash-image:generateContent"
    parts = [{"inlineData": {"data": base64.b64encode(b"draft").decode()}, "thought": True}, {"text": "Here"},
             {"inlineData": {"mimeType": "image/png", "data": B64}}]
    route = respx.post(url).respond(json={"candidates": [{"content": {"parts": parts}}]})
    assert GeminiAdapter().submit("k", request(GeminiAdapter(), refs=1, aspect_ratio="16:9")).images == [PNG]
    sent = json.loads(route.calls[0].request.content)
    assert sent["generationConfig"]["imageConfig"] == {"aspectRatio": "16:9", "imageSize": "1K"}
    assert sent["contents"][0]["parts"][1]["inline_data"]["mime_type"] == "image/png"
    respx.post(url).respond(json={"promptFeedback": {"blockReason": "SAFETY"}})
    with pytest.raises(ProviderError) as e:
        GeminiAdapter().submit("k", request(GeminiAdapter()))
    assert e.value.code == "moderated"


@respx.mock
def test_flux_submits_then_polls():
    respx.post("https://api.bfl.ai/v1/flux-2-pro").respond(json={"id": "t", "polling_url": "https://api.eu.bfl.ai/v1/get_result?id=t", "cost": 3})
    poll = respx.get("https://api.eu.bfl.ai/v1/get_result").mock(side_effect=[
        httpx.Response(200, json={"status": "Pending"}),
        httpx.Response(200, json={"status": "Ready", "result": {"sample": "https://delivery.eu.bfl.ai/x.png", "seed": 7}}),
    ])
    respx.get("https://delivery.eu.bfl.ai/x.png").respond(content=PNG)
    a = BFLAdapter()
    first = a.submit("k", request(a, seed=7))
    assert first.images is None and first.task.startswith("https://api.eu.bfl.ai")
    assert a.poll("k", first.task).images is None
    done = a.poll("k", first.task)
    assert done.images == [PNG] and done.meta["seed"] == 7 and poll.call_count == 2


@pytest.mark.parametrize("url", ["http://api.bfl.ai/x", "https://169.254.169.254/latest", "https://bfl.ai.evil.test/x", "https://evilbfl.ai/", ""])
def test_flux_never_follows_foreign_links(url):
    with pytest.raises(ProviderError) as e:
        BFLAdapter().poll("k", url)
    assert e.value.code == "malformed_response"


@respx.mock
@pytest.mark.parametrize("status,code,retryable", [
    (401, "invalid_credentials", False), (402, "provider_balance", False), (422, "rejected", False),
    (429, "rate_limited", True), (500, "provider_error", False), (503, "unavailable", True),
])
def test_http_errors_are_normalised(status, code, retryable):
    respx.post("https://api.bfl.ai/v1/flux-2-pro").respond(status, json={"detail": "why"})
    with pytest.raises(ProviderError) as e:
        BFLAdapter().submit("k", request(BFLAdapter()))
    assert (e.value.code, e.value.retryable) == (code, retryable) and "why" in e.value.message


@respx.mock
@pytest.mark.parametrize("body", [{}, {"data": []}, {"data": [{}]}, {"data": [{"b64_json": "%%%"}]}, {"data": None}, [1]])
def test_malformed_answers_are_errors(body):
    respx.post("https://api.openai.com/v1/images/generations").respond(json=body)
    with pytest.raises(ProviderError) as e:
        OpenAIAdapter().submit("k", request(OpenAIAdapter()))
    assert e.value.code == "malformed_response"


@respx.mock
def test_timeout_is_not_retryable_but_refused_connection_is():
    r = respx.post("https://api.openai.com/v1/images/generations")
    for error, retry in ((httpx.ReadTimeout("t"), False), (httpx.ConnectError("c"), True), (httpx.RemoteProtocolError("p"), False)):
        r.mock(side_effect=error)
        with pytest.raises(ProviderError) as e:
            OpenAIAdapter().submit("k", request(OpenAIAdapter()))
        assert e.value.retryable is retry


@pytest.mark.parametrize("params,refs", [
    ({"seed": 1}, 0), ({"aspect_ratio": "7:1"}, 0), ({"quality": "ultra"}, 0), ({"count": 0}, 0), ({"count": 99}, 0),
    ({"count": True}, 0), ({}, 99),
])
def test_unsupported_settings_are_refused(params, refs):
    with pytest.raises(Unsupported):
        clean_params(OpenAIAdapter().models()[0], params, refs)


def test_every_priced_model_covers_its_price_options():
    for m in all_models():
        if m.prices and m.price_param:
            assert set(m.prices) == set(m.params[m.price_param]["options"])
        assert m.prices is None or m.price_source and m.price_checked


def test_fixture_is_deterministic_and_marked():
    a = FixtureAdapter()
    assert a.submit("", request(a)).images == a.submit("", request(a)).images
    assert all(m.is_fixture for m in a.models())
