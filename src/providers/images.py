"""Image providers. generate(prompt, out_path, width, height, caption) writes a PNG."""
import base64
import io
import struct
import urllib.parse
import zlib

from ..config import get_api_key
from ._http import ProviderError, get_bytes, post_json_obj, retry


def _png_chunk(tag, data):
    body = tag + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def write_solid_png(path, width, height, rgb):
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    png = (b"\x89PNG\r\n\x1a\n"
           + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
           + _png_chunk(b"IDAT", zlib.compress(raw))
           + _png_chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


class MockImages:
    """Tiny valid PNG without Pillow. ffmpeg scales it to the video size."""
    name = "mock"

    def generate(self, prompt, out_path, width, height, caption=None):
        write_solid_png(out_path, 16, 9, (40, 60, 110))
        return out_path


class PlaceholderImages:
    """Solid colour card with caption text, drawn with Pillow."""
    name = "placeholder"
    COLORS = [(30, 50, 90), (80, 40, 90), (20, 80, 80), (90, 60, 30)]

    def __init__(self):
        self.count = 0

    def generate(self, prompt, out_path, width, height, caption=None):
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            raise ProviderError("Pillow is not installed. Run: pip install Pillow")
        color = self.COLORS[self.count % len(self.COLORS)]
        self.count += 1
        img = Image.new("RGB", (width, height), color)
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", max(24, width // 24))
        except OSError:
            font = ImageFont.load_default()
        text = (caption or prompt or "")[:140]
        lines, line = [], ""
        for word in text.split():
            trial = (line + " " + word).strip()
            if draw.textlength(trial, font=font) > width * 0.8 and line:
                lines.append(line)
                line = word
            else:
                line = trial
        if line:
            lines.append(line)
        y = height // 3
        for ln in lines[:8]:
            w = draw.textlength(ln, font=font)
            draw.text(((width - w) / 2, y), ln, fill=(255, 255, 255), font=font)
            y += int(font.size * 1.4) if hasattr(font, "size") else 20
        img.save(str(out_path), "PNG")
        return out_path


class OpenAIImages:
    name = "openai"

    def __init__(self, model):
        self.model = model

    def generate(self, prompt, out_path, width, height, caption=None):
        key = get_api_key("OPENAI_API_KEY")
        size = "1024x1536" if height > width else "1536x1024"
        r = post_json_obj(
            "https://api.openai.com/v1/images/generations",
            {"Authorization": "Bearer " + key},
            {"model": self.model, "prompt": prompt, "size": size, "n": 1},
        )
        try:
            data = base64.b64decode(r["data"][0]["b64_json"])
        except (KeyError, IndexError):
            raise ProviderError("Unexpected OpenAI image response shape")
        with open(out_path, "wb") as f:
            f.write(data)
        return out_path


def sniff_image(data):
    """Return 'png', 'jpeg' or None based on magic bytes."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    return None


def save_image_bytes(data, out_path):
    """Validate image bytes and save as PNG (via Pillow if available, else raw bytes)."""
    kind = sniff_image(data)
    if kind is None:
        raise ProviderError("Provider did not return a PNG or JPEG image")
    if kind == "jpeg":
        try:
            from PIL import Image
            Image.open(io.BytesIO(data)).convert("RGB").save(str(out_path), "PNG")
            return out_path
        except ImportError:
            pass
        except Exception:
            raise ProviderError("Provider returned a corrupt JPEG image")
    with open(out_path, "wb") as f:
        f.write(data)
    return out_path


class GeminiImages:
    """Gemini image generation. May be unavailable on the free tier (HTTP 4xx/429)."""
    name = "gemini"

    def __init__(self, model):
        self.model = model

    def generate(self, prompt, out_path, width, height, caption=None):
        key = get_api_key("GEMINI_API_KEY")
        url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % self.model
        r = post_json_obj(
            url, {"x-goog-api-key": key},
            {"contents": [{"parts": [{"text": prompt}]}],
             "generationConfig": {"responseModalities": ["IMAGE"]}},
        )
        block = (r.get("promptFeedback") or {}).get("blockReason")
        if block:
            raise ProviderError("Gemini blocked the image prompt (%s)" % block)
        cands = r.get("candidates") or []
        parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
        for part in parts:
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                try:
                    data = base64.b64decode(inline["data"])
                except ValueError:
                    raise ProviderError("Gemini returned invalid base64 image data")
                return save_image_bytes(data, out_path)
        reason = cands[0].get("finishReason", "unknown") if cands else "no candidates"
        raise ProviderError("Gemini returned no image (%s)" % reason)


class PollinationsImages:
    """Free, keyless image endpoint. Quality and uptime vary; wrap in FallbackImages."""
    name = "pollinations"
    BASE = "https://image.pollinations.ai/prompt/"
    MAX_PROMPT_CHARS = 800

    def __init__(self, model="flux"):
        self.model = model
        self.count = 0

    def build_url(self, prompt, width, height, seed):
        q = urllib.parse.urlencode({"width": width, "height": height, "nologo": "true",
                                    "model": self.model, "seed": seed})
        return self.BASE + urllib.parse.quote(prompt[: self.MAX_PROMPT_CHARS], safe="") + "?" + q

    def generate(self, prompt, out_path, width, height, caption=None):
        seed = self.count
        self.count += 1
        url = self.build_url(prompt, width, height, seed)

        def fetch():
            data = get_bytes(url, timeout=120, attempts=1)
            if sniff_image(data) is None:
                raise ProviderError("Pollinations did not return an image", transient=True)
            return data

        return save_image_bytes(retry(fetch), out_path)


class FallbackImages:
    """Use the primary provider; on ProviderError warn and draw a placeholder card instead."""

    def __init__(self, primary, fallback=None):
        self.primary = primary
        self.fallback = fallback or PlaceholderImages()
        self.name = primary.name
        self.fallback_count = 0

    def generate(self, prompt, out_path, width, height, caption=None):
        try:
            return self.primary.generate(prompt, out_path, width, height, caption)
        except ProviderError as e:
            self.fallback_count += 1
            print("WARNING: image provider '%s' failed (%s). Using placeholder image."
                  % (self.primary.name, str(e)[:200]))
            return self.fallback.generate(prompt, out_path, width, height, caption)


IMAGE_PROVIDER_NAMES = "gemini, pollinations, openai, placeholder, mock"


def get_image_provider(cfg):
    providers = cfg["providers"]
    name = providers["image"]
    models = cfg.get("models", {})
    if name == "mock":
        return MockImages()
    if name == "placeholder":
        return PlaceholderImages()
    if name == "gemini":
        primary = GeminiImages(models.get("gemini_image", "gemini-2.5-flash-image"))
    elif name == "pollinations":
        primary = PollinationsImages(models.get("pollinations", "flux"))
    elif name == "openai":
        primary = OpenAIImages(models.get("openai_image", "gpt-image-1"))
    else:
        raise ProviderError("Unknown image provider '%s'. Use: %s" % (name, IMAGE_PROVIDER_NAMES))
    if providers.get("image_fallback", True):
        return FallbackImages(primary)
    return primary
