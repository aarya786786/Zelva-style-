"""Script generation: prompt -> LLM -> validated JSON -> script.json + fact_check.md."""
import json
import re
from pathlib import Path

from .config import PROMPTS_DIR, get_format


class ScriptError(Exception):
    pass


def render_template(text, **values):
    """Plain replace (not str.format) so JSON braces in templates are safe."""
    for k, v in values.items():
        text = text.replace("{%s}" % k, str(v))
    return text


def load_template(name, prompts_dir=None):
    path = Path(prompts_dir or PROMPTS_DIR) / name
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ScriptError("Prompt template not found: %s" % path)


GRAPHIC_RULES = {
    "implied": ("Show violence, death or tragedy only by implication (shadows, silhouettes, "
                "aftermath, symbols). No gore, no blood, no graphic injury."),
    "allowed": ("Serious events may be shown directly, but never gratuitously. "
                "No gore close-ups."),
}


def graphic_rule(cfg):
    mode = str(cfg.get("graphic_content", "implied")).lower()
    return GRAPHIC_RULES.get(mode, GRAPHIC_RULES["implied"])


def build_prompt(cfg, fmt_name, topic, prompts_dir=None, word_target=None):
    fmt = get_format(cfg, fmt_name)
    template = load_template("script_%s.txt" % fmt_name, prompts_dir)
    style = "%s. %s" % (cfg["visual_style"], cfg["image_style_prompt"])
    return render_template(template, topic=topic, style=style,
                           word_target=word_target or fmt["word_target"], tone=cfg["tone"],
                           graphic_rule=graphic_rule(cfg))


def parse_json_text(text):
    """Parse model output, tolerating ```json fences and surrounding prose."""
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S | re.I)
    if m:
        text = m.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                pass
    raise ScriptError("Model output was not valid JSON")


def validate_script(data):
    if not isinstance(data, dict):
        raise ScriptError("Script must be a JSON object")
    for key in ("title", "description", "hook"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ScriptError("Script is missing text field: %s" % key)
    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ScriptError("Script must have a non-empty 'scenes' list")
    for i, s in enumerate(scenes):
        if not isinstance(s, dict) or not str(s.get("narration", "")).strip() \
                or not str(s.get("image_prompt", "")).strip():
            raise ScriptError("Scene %d needs 'narration' and 'image_prompt'" % (i + 1))
    fc = data.get("fact_check")
    if not isinstance(fc, dict):
        raise ScriptError("Script is missing the 'fact_check' section")
    if not isinstance(fc.get("sources"), list) or not isinstance(fc.get("flagged_claims"), list):
        raise ScriptError("fact_check needs 'sources' and 'flagged_claims' lists")
    fc.setdefault("notes", "")
    return data


def fact_check_markdown(data):
    fc = data["fact_check"]
    lines = ["# Fact check: %s" % data["title"], "",
             "**HUMAN REVIEW REQUIRED before upload**", "", "## Sources"]
    lines += ["- %s" % s for s in fc["sources"]] or ["- (none listed)"]
    lines += ["", "## Flagged claims (uncertain, verify these)"]
    lines += ["- %s" % c for c in fc["flagged_claims"]] or ["- (none flagged)"]
    lines += ["", "## Notes", str(fc.get("notes", "")) or "(none)", ""]
    return "\n".join(lines)


def generate_script(cfg, fmt_name, topic, llm, run_dir, prompts_dir=None, word_target=None):
    prompt = build_prompt(cfg, fmt_name, topic, prompts_dir, word_target)
    data = validate_script(parse_json_text(llm.generate(prompt)))
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "script.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    (run_dir / "fact_check.md").write_text(fact_check_markdown(data), encoding="utf-8")
    return data
