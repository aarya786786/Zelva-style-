"""Load and validate config/style.json. API keys are read only from os.environ."""
import copy
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = ROOT / "config" / "style.json"
PROMPTS_DIR = ROOT / "prompts"

DEFAULTS = {
    "language": "en-US",
    "audience": "USA",
    "words_per_second": 2.7,
    "providers": {"llm": "openai", "tts": "edge", "image": "placeholder",
                  "image_fallback": True, "tts_fallback": "edge"},
    "models": {
        "gemini": "gemini-2.5-flash",
        "gemini_image": "gemini-2.5-flash-image",
        "elevenlabs_model": "eleven_multilingual_v2",
        "elevenlabs_voice_id": "21m00Tcm4TlvDq8ikWAM",
        "elevenlabs_voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
    },
    "image_style_suffix": "",
    "graphic_content": "implied",
    "caption": {"color": "#FFD400", "outline": 8, "words_per_chunk": 3},
}

REQUIRED_KEYS = [
    "channel_name", "language", "audience", "visual_style", "tone",
    "voice", "image_style_prompt", "formats", "providers",
]
REQUIRED_FORMAT_KEYS = ["width", "height", "max_seconds", "word_target"]
REQUIRED_PROVIDERS = ["llm", "tts", "image"]
MOCK_PROVIDERS = {"llm": "mock", "tts": "mock", "image": "mock"}


class ConfigError(Exception):
    pass


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def validate(cfg):
    for key in REQUIRED_KEYS:
        if key not in cfg:
            raise ConfigError("Missing required config key: %s" % key)
    if not isinstance(cfg["formats"], dict) or not cfg["formats"]:
        raise ConfigError("'formats' must be a non-empty object")
    for name, fmt in cfg["formats"].items():
        for k in REQUIRED_FORMAT_KEYS:
            if k not in fmt:
                raise ConfigError("Format '%s' is missing key: %s" % (name, k))
    for p in REQUIRED_PROVIDERS:
        if p not in cfg["providers"]:
            raise ConfigError("Missing provider setting: providers.%s" % p)
    return cfg


def load_config(path=None, mock=False):
    path = Path(path) if path else DEFAULT_CONFIG_PATH
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise ConfigError("Config file not found: %s" % path)
    except json.JSONDecodeError as e:
        raise ConfigError("Config file is not valid JSON (%s): %s" % (path, e))
    cfg = validate(_merge(DEFAULTS, data))
    if mock:
        cfg["providers"] = dict(MOCK_PROVIDERS)
    return cfg


def get_format(cfg, name):
    if name not in cfg["formats"]:
        raise ConfigError("Unknown format '%s'. Choose from: %s"
                          % (name, ", ".join(sorted(cfg["formats"]))))
    return cfg["formats"][name]


def get_api_key(env_name):
    """Return the key from the environment. Never logs the value."""
    value = os.environ.get(env_name, "").strip()
    if not value:
        raise ConfigError("Environment variable %s is not set. Add it as a "
                          "GitHub secret or use --mock." % env_name)
    return value
