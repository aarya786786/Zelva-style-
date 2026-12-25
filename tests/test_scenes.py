from src.scenes import estimate_duration, plan_scenes, total_duration


def _scene(n):
    return {"narration": " ".join(["word"] * n), "image_prompt": "p"}


def test_short_trimmed_to_58s():
    planned = plan_scenes([_scene(100) for _ in range(5)], max_seconds=58)
    assert total_duration(planned) <= 58


def test_short_scenes_merged():
    planned = plan_scenes([_scene(2), _scene(2), _scene(30)])
    assert len(planned) == 1
    assert planned[0]["duration"] > 2


def test_no_trim_without_limit():
    planned = plan_scenes([_scene(100)])
    assert abs(planned[0]["duration"] - estimate_duration(planned[0]["narration"])) < 0.01
    assert len(planned[0]["narration"].split()) == 100


def test_mock_short_script_fits():
    from src.config import load_config
    from src.providers import get_llm
    from src.script_gen import build_prompt, parse_json_text
    cfg = load_config(mock=True)
    data = parse_json_text(get_llm(cfg).generate(build_prompt(cfg, "short", "x")))
    assert total_duration(plan_scenes(data["scenes"], 58)) <= 58
