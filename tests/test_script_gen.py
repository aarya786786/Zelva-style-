import json
import pytest
from src.config import load_config
from src.providers import get_llm
from src.providers._http import ProviderError
from src.script_gen import ScriptError, generate_script, parse_json_text, validate_script

GOOD = {"title": "T", "description": "D", "hook": "H",
        "scenes": [{"narration": "a b c", "image_prompt": "p"}],
        "fact_check": {"sources": ["s"], "flagged_claims": [], "notes": "n"}}


class FakeLLM:
    def __init__(self, text):
        self.text = text

    def generate(self, prompt):
        return self.text


def test_mock_llm_end_to_end(tmp_path):
    cfg = load_config(mock=True)
    data = generate_script(cfg, "short", "Apollo 13", get_llm(cfg), tmp_path)
    assert (tmp_path / "script.json").exists()
    md = (tmp_path / "fact_check.md").read_text()
    assert "HUMAN REVIEW REQUIRED before upload" in md
    assert data["scenes"]


def test_fenced_json_parsed():
    assert parse_json_text("Here:\n```json\n%s\n```" % json.dumps(GOOD))["title"] == "T"


def test_prose_wrapped_json_parsed():
    assert parse_json_text("ok " + json.dumps(GOOD) + " bye")["hook"] == "H"


def test_invalid_json_rejected():
    with pytest.raises(ScriptError):
        parse_json_text("not json")


def test_missing_fact_check_rejected(tmp_path):
    bad = {k: v for k, v in GOOD.items() if k != "fact_check"}
    with pytest.raises(ScriptError):
        validate_script(bad)
    cfg = load_config(mock=True)
    with pytest.raises(ScriptError):
        generate_script(cfg, "short", "x", FakeLLM(json.dumps(bad)), tmp_path)


def test_unknown_llm_provider():
    cfg = load_config()
    cfg["providers"]["llm"] = "nope"
    with pytest.raises(ProviderError):
        get_llm(cfg)
