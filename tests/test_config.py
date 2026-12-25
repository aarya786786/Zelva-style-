import json
import pytest
from src.config import ConfigError, get_api_key, get_format, load_config


def test_default_config_loads():
    cfg = load_config()
    assert cfg["formats"]["short"]["width"] == 1080
    assert (cfg["providers"]["llm"], cfg["providers"]["tts"], cfg["providers"]["image"]) == \
        ("openai", "edge", "placeholder")


def test_mock_forces_mock_providers():
    assert load_config(mock=True)["providers"] == {"llm": "mock", "tts": "mock", "image": "mock"}


def test_missing_key_rejected(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"channel_name": "x"}))
    with pytest.raises(ConfigError):
        load_config(p)


def test_bad_json_rejected(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("{nope")
    with pytest.raises(ConfigError):
        load_config(p)


def test_unknown_format():
    with pytest.raises(ConfigError):
        get_format(load_config(), "medium")


def test_api_key_only_from_env(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(ConfigError):
        get_api_key("OPENAI_API_KEY")
    monkeypatch.setenv("OPENAI_API_KEY", "abc")
    assert get_api_key("OPENAI_API_KEY") == "abc"
