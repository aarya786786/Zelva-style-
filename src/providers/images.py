"""Image providers. generate(prompt, out_path, width, height, caption) writes a PNG."""
import base64
import struct
import zlib

from ..config import get_api_key
from ._http import ProviderError, post_json_obj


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


def get_image_provider(cfg):
    name = cfg["providers"]["image"]
    if name == "mock":
        return MockImages()
    if name == "placeholder":
        return PlaceholderImages()
    if name == "openai":
        return OpenAIImages(cfg.get("models", {}).get("openai_image", "gpt-image-1"))
    raise ProviderError("Unknown image provider '%s'. Use: openai, placeholder, mock" % name)
