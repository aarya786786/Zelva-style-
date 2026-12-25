import base64
import io
import json
import urllib.error

import pytest

from src.providers import _http, images, llm, tts
from src.providers._http import ProviderError, retry


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    sleeps = []
    monkeypatch.setattr("time.sleep", lambda s: sleeps.append(s))
    return sleeps


@pytest.fixture
def keys(monkeypatch):
    for k in ("GEMINI_API_KEY", "ELEVENLABS_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.setenv(k, "test-key")


def test_retry_backoff_then_success(no_sleep):
    calls = []

    def fn():
        calls.append(1)
        if len(calls) < 3:
            raise ProviderError("boom", transient=True)
        return "ok"

    assert retry(fn, attempts=3, base_delay=1.0) == "ok"
    assert no_sleep == [1.0, 2.0]


def test_retry_gives_up_after_attempts(no_sleep):
    def fn():
        raise ProviderError("down", transient=True)

    with pytest.raises(ProviderError):
        retry(fn, attempts=3)
    assert len(no_sleep) == 2


def test_retry_skips_non_transient(no_sleep):
    calls = []

    def fn():
        calls.append(1)
        raise ProviderError("auth", transient=False)

    with pytest.raises(ProviderError):
        retry(fn)
    assert len(calls) == 1 and no_sleep == []


def _http_error(code):
    return urllib.error.HTTPError("https://x/y", code, "m", {}, io.BytesIO(b"body"))


def test_post_json_retries_429_and_5xx_not_401(monkeypatch, no_sleep):
    seq = [_http_error(429), _http_error(503)]

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"{}"

    def fake(req, timeout=None):
        if seq:
            raise seq.pop(0)
        return Resp()

    monkeypatch.setattr(_http.urllib.request, "urlopen", fake)
    assert _http.post_json("https://x/y", {}, {}) == b"{}"
    assert len(no_sleep) == 2

    monkeypatch.setattr(_http.urllib.request, "urlopen",
                        lambda req, timeout=None: (_ for _ in ()).throw(_http_error(401)))
    no_sleep.clear()
    with pytest.raises(ProviderError) as e:
        _http.post_json("https://x/y", {}, {})
    assert not e.value.transient and no_sleep == []


def test_network_error_is_transient(monkeypatch, no_sleep):
    def fake(req, timeout=None):
        raise urllib.error.URLError("dns")

    monkeypatch.setattr(_http.urllib.request, "urlopen", fake)
    with pytest.raises(ProviderError) as e:
        _http.get_bytes("https://x/y?k=v")
    assert e.value.transient and len(no_sleep) == 2
    assert "k=v" not in str(e.value)


def test_gemini_llm_request_and_parse(monkeypatch, keys):
    seen = {}

    def fake(url, headers, payload, timeout=180):
        seen.update(url=url, headers=headers, payload=payload)
        return {"candidates": [{"content": {"parts": [{"text": '{"a": 1}'}]}}]}

    monkeypatch.setattr(llm, "post_json_obj", fake)
    out = llm.GeminiLLM("gemini-2.5-flash").generate("hi")
    assert out == '{"a": 1}'
    assert seen["url"].endswith("/models/gemini-2.5-flash:generateContent")
    assert seen["headers"] == {"x-goog-api-key": "test-key"}
    assert seen["payload"]["generationConfig"]["responseMimeType"] == "application/json"
    assert "test-key" not in seen["url"]


def test_gemini_blocked_and_empty():
    with pytest.raises(ProviderError, match="blocked"):
        llm.parse_gemini_text({"promptFeedback": {"blockReason": "SAFETY"}})
    with pytest.raises(ProviderError, match="no candidates"):
        llm.parse_gemini_text({})
    with pytest.raises(ProviderError, match="MAX_TOKENS"):
        llm.parse_gemini_text({"candidates": [{"finishReason": "MAX_TOKENS", "content": {}}]})


def test_gemini_default_model_from_config():
    from src.config import DEFAULTS
    p = llm.get_llm({"providers": {"llm": "gemini"}, "models": DEFAULTS["models"]})
    assert p.model == "gemini-2.5-flash"


def test_gemini_images_request_and_parse(monkeypatch, keys, tmp_path):
    png = tmp_path / "ref.png"
    images.write_solid_png(png, 4, 4, (1, 2, 3))
    b64 = base64.b64encode(png.read_bytes()).decode()
    seen = {}

    def fake(url, headers, payload, timeout=180):
        seen.update(url=url, payload=payload)
        return {"candidates": [{"content": {"parts": [
            {"text": "note"}, {"inlineData": {"mimeType": "image/png", "data": b64}}]}}]}

    monkeypatch.setattr(images, "post_json_obj", fake)
    out = tmp_path / "o.png"
    images.GeminiImages("gemini-2.5-flash-image").generate("a cat", out, 1080, 1920)
    assert out.read_bytes() == png.read_bytes()
    assert "gemini-2.5-flash-image" in seen["url"]
    assert seen["payload"]["generationConfig"]["responseModalities"] == ["IMAGE"]


def test_gemini_images_no_image_error(monkeypatch, keys, tmp_path):
    monkeypatch.setattr(images, "post_json_obj",
                        lambda *a, **k: {"candidates": [{"content": {"parts": [{"text": "no"}]}}]})
    with pytest.raises(ProviderError, match="no image"):
        images.GeminiImages("m").generate("p", tmp_path / "o.png", 10, 10)


def test_pollinations_url_and_seed(monkeypatch, tmp_path):
    png = tmp_path / "ref.png"
    images.write_solid_png(png, 4, 4, (1, 2, 3))
    urls = []
    monkeypatch.setattr(images, "get_bytes", lambda url, **k: urls.append(url) or png.read_bytes())
    p = images.PollinationsImages()
    p.generate("a boy/with? spaces", tmp_path / "a.png", 1080, 1920)
    p.generate("a boy/with? spaces", tmp_path / "b.png", 1080, 1920)
    assert urls[0].startswith("https://image.pollinations.ai/prompt/a%20boy%2Fwith%3F%20spaces?")
    for part in ("width=1080", "height=1920", "nologo=true", "model=flux", "seed=0"):
        assert part in urls[0]
    assert "seed=1" in urls[1]
    assert (tmp_path / "a.png").read_bytes() == png.read_bytes()


def test_pollinations_rejects_non_image_and_retries(monkeypatch, tmp_path, no_sleep):
    calls = []
    monkeypatch.setattr(images, "get_bytes", lambda url, **k: calls.append(1) or b"<html>error")
    with pytest.raises(ProviderError):
        images.PollinationsImages().generate("p", tmp_path / "a.png", 10, 10)
    assert len(calls) == 3


def test_fallback_to_placeholder_on_provider_error(tmp_path, capsys):
    class Bad:
        name = "pollinations"

        def generate(self, *a, **k):
            raise ProviderError("HTTP 500 secret-ish body")

    class Ph:
        name = "placeholder"

        def generate(self, prompt, out_path, w, h, caption=None):
            out_path.write_bytes(b"x")
            return out_path

    fb = images.FallbackImages(Bad(), Ph())
    out = tmp_path / "o.png"
    assert fb.generate("p", out, 10, 10) == out and out.exists()
    assert fb.fallback_count == 1
    assert "WARNING" in capsys.readouterr().out


def test_image_factory_names_and_fallback_flag():
    def cfg(name, fb=True):
        return {"providers": {"image": name, "image_fallback": fb}, "models": {}}

    assert images.get_image_provider(cfg("mock")).name == "mock"
    assert images.get_image_provider(cfg("placeholder")).name == "placeholder"
    g = images.get_image_provider(cfg("gemini"))
    assert isinstance(g, images.FallbackImages) and g.name == "gemini"
    assert isinstance(images.get_image_provider(cfg("pollinations", False)), images.PollinationsImages)
    assert images.get_image_provider(cfg("openai", False)).name == "openai"
    with pytest.raises(ProviderError) as e:
        images.get_image_provider(cfg("nope"))
    for n in ("gemini", "pollinations", "openai", "placeholder", "mock"):
        assert n in str(e.value)


def test_elevenlabs_request(monkeypatch, keys, tmp_path):
    seen = {}

    def fake(url, headers, payload, **k):
        seen.update(url=url, headers=headers, payload=payload)
        return b"ID3" + b"\x00" * 200

    monkeypatch.setattr(tts, "post_json", fake)
    t = tts.ElevenLabsTTS("vid", "eleven_turbo_v2_5", {"stability": 0.4})
    out = tmp_path / "a.mp3"
    t.synthesize("hello", out)
    assert seen["url"] == "https://api.elevenlabs.io/v1/text-to-speech/vid?output_format=mp3_44100_128"
    assert seen["headers"]["xi-api-key"] == "test-key"
    assert seen["payload"] == {"text": "hello", "model_id": "eleven_turbo_v2_5",
                               "voice_settings": {"stability": 0.4}}
    assert out.exists()


def test_tts_falls_back_to_edge(monkeypatch, keys, tmp_path, capsys):
    def boom(*a, **k):
        raise ProviderError("HTTP 401")

    monkeypatch.setattr(tts, "post_json", boom)

    class FakeEdge:
        name = "edge"
        extension = ".mp3"

        def synthesize(self, text, out_path, voice=None, duration=None):
            out_path.write_bytes(b"edge")
            return out_path

    t = tts.FallbackTTS(tts.ElevenLabsTTS("v"), FakeEdge())
    out = tmp_path / "a.mp3"
    t.synthesize("hi", out, "en-US-GuyNeural")
    assert out.read_bytes() == b"edge" and t.used == {"edge": 1}
    assert "WARNING" in capsys.readouterr().out


def test_tts_factory():
    cfg = {"providers": {"tts": "elevenlabs", "tts_fallback": "edge"},
           "models": {"elevenlabs_model": "m", "elevenlabs_voice_id": "v"}}
    t = tts.get_tts(cfg)
    assert isinstance(t, tts.FallbackTTS) and t.name == "elevenlabs" and t.extension == ".mp3"
    cfg["providers"]["tts_fallback"] = "none"
    assert isinstance(tts.get_tts(cfg), tts.ElevenLabsTTS)
