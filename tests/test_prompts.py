import re
from src.config import PROMPTS_DIR, load_config
from src.script_gen import build_prompt, graphic_rule, load_template, render_template

PLACEHOLDER = re.compile(r"\{[a-z_]+\}")


def test_script_prompt_has_no_leftover_placeholders():
    out = build_prompt(load_config(), "short", "A true story")
    assert not PLACEHOLDER.findall(out)
    assert "A true story" in out and "130" in out and "location" in out


def test_image_prompt_has_no_leftover_placeholders():
    cfg = load_config()
    out = render_template(load_template("image_prompt.txt"), topic="a lone climber", style=cfg["visual_style"],
                          tone=cfg["tone"], graphic_rule=graphic_rule(cfg))
    assert not PLACEHOLDER.findall(out)
    assert "No gore" in out and "no watermarks" in out


def test_no_long_template_and_no_reference_channel():
    assert not (PROMPTS_DIR / "script_long.txt").exists()
