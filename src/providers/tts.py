"""TTS providers. synthesize(text, out_path, voice, duration) writes audio and returns the path.
Each provider has an `extension` attribute for the file type it writes."""
import struct
import wave

from ..config import get_api_key
from ._http import ProviderError, post_json


class MockTTS:
    """Writes silent 16-bit mono WAV using only the stdlib."""
    name = "mock"
    extension = ".wav"
    RATE = 8000

    def synthesize(self, text, out_path, voice=None, duration=None):
        duration = duration if duration else max(1.0, len(text.split()) / 2.7)
        frames = int(self.RATE * duration)
        with wave.open(str(out_path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.RATE)
            w.writeframes(struct.pack("<h", 0) * frames)
        return out_path


class EdgeTTS:
    name = "edge"
    extension = ".mp3"

    def synthesize(self, text, out_path, voice=None, duration=None):
        try:
            import asyncio
            import edge_tts
        except ImportError:
            raise ProviderError("edge-tts is not installed. Run: pip install edge-tts")
        voice = voice or "en-US-GuyNeural"

        async def run():
            await edge_tts.Communicate(text, voice).save(str(out_path))

        asyncio.run(run())
        return out_path


class OpenAITTS:
    name = "openai"
    extension = ".mp3"

    def __init__(self, model, voice):
        self.model = model
        self.voice = voice

    def synthesize(self, text, out_path, voice=None, duration=None):
        key = get_api_key("OPENAI_API_KEY")
        audio = post_json(
            "https://api.openai.com/v1/audio/speech",
            {"Authorization": "Bearer " + key},
            {"model": self.model, "voice": self.voice, "input": text, "response_format": "mp3"},
        )
        with open(out_path, "wb") as f:
            f.write(audio)
        return out_path


class ElevenLabsTTS:
    name = "elevenlabs"
    extension = ".mp3"

    def __init__(self, voice_id):
        self.voice_id = voice_id

    def synthesize(self, text, out_path, voice=None, duration=None):
        key = get_api_key("ELEVENLABS_API_KEY")
        audio = post_json(
            "https://api.elevenlabs.io/v1/text-to-speech/%s" % self.voice_id,
            {"xi-api-key": key, "Accept": "audio/mpeg"},
            {"text": text, "model_id": "eleven_multilingual_v2"},
        )
        with open(out_path, "wb") as f:
            f.write(audio)
        return out_path


def get_tts(cfg):
    name = cfg["providers"]["tts"]
    models = cfg.get("models", {})
    if name == "mock":
        return MockTTS()
    if name == "edge":
        return EdgeTTS()
    if name == "openai":
        return OpenAITTS(models.get("openai_tts", "gpt-4o-mini-tts"),
                         models.get("openai_tts_voice", "alloy"))
    if name == "elevenlabs":
        return ElevenLabsTTS(models.get("elevenlabs_voice_id", "21m00Tcm4TlvDq8ikWAM"))
    raise ProviderError("Unknown tts provider '%s'. Use: edge, openai, elevenlabs, mock" % name)
