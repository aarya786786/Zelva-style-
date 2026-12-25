import json
import pytest

from src import assemble, main, scenes
from src.script_gen import graphic_rule, render_template


def test_chunk_words_sizes():
    for n in range(1, 30):
        chunks = assemble.chunk_words(" ".join("w%d" % i for i in range(n)), 3)
        sizes = [len(c.split()) for c in chunks]
        assert sum(sizes) == n
        if n >= 2:
            assert all(2 <= s <= 3 for s in sizes), (n, sizes)
    assert assemble.chunk_words("   ") == []
    assert all(len(c.split()) <= 2 for c in assemble.chunk_words("a b c d e f g", 2))


def test_chunk_timings_cover_duration_and_weight():
    chunks = ["a b", "long words here"]
    t = assemble.chunk_timings(chunks, 10.0)
    assert t[0][0] == 0 and t[-1][1] == 10.0 and t[0][1] == t[1][0]
    assert (t[1][1] - t[1][0]) > (t[0][1] - t[0][0])


def test_fontsize_shrinks_for_long_chunk():
    assert assemble.caption_fontsize("hi there", 1080) == 90
    long = assemble.caption_fontsize("internationalization misunderstanding extraordinarily", 1080)
    assert 24 <= long < 90


def test_caption_filter_style_and_safe_text():
    text = "100% it's a:b \\ done"
    f = assemble.caption_filters(["cap_000_000.txt"], [text], 4.0, 1080)[0]
    assert "expansion=none" in f
    assert "fontcolor=0xFFD400" in f and "borderw=8" in f and "bordercolor=black" in f
    assert "enable='between(t,0.000,4.000)'" in f
    assert "textfile='cap_000_000.txt'" in f
    assert text not in f and "100%" not in f  # text lives in the file, never in the filter


def test_escape_path_special_chars():
    assert assemble._escape_filter_path("a:b\\c") == "a\\:b\\\\c"


def test_write_text_literal(tmp_path):
    p = tmp_path / "c.txt"
    assemble._write_text(p, "50% off: it's \\ ok\n")
    assert p.read_text() == "50% off: it's \\ ok"


def test_location_filter_first_seconds():
    f = assemble.location_filter("loc_000.txt", "Paris", 10, 1080)
    assert "fontcolor=white" in f and "between(t,0.000,3.000)" in f and "expansion=none" in f
    short = assemble.location_filter("loc.txt", "Paris", 2, 1080)
    assert "between(t,0.000,2.000)" in short


def test_scene_args_overlays():
    args = assemble.build_scene_args("i.png", "a.mp3", "o.mp4", 4, 1080, 1920,
                                     overlays=["drawtext=a", "drawtext=b"])
    vf = args[args.index("-vf") + 1]
    assert vf.endswith(",drawtext=a,drawtext=b")


def test_location_passes_through_plan():
    sc = [{"narration": " ".join(["word"] * 20), "image_prompt": "p", "location": " Rome "},
          {"narration": " ".join(["word"] * 20), "image_prompt": "p"}]
    out = scenes.plan_scenes(sc)
    assert out[0]["location"] == "Rome" and "location" not in out[1]


def test_length_helpers():
    d, real = scenes.measure_durations(["a", "b"], [3.0, 4.0], lambda p: 5.5 if p == "a" else None)
    assert d == [5.5, 4.0] and real is False
    assert scenes.check_length(58, 58) and not scenes.check_length(58.1, 58)
    assert scenes.check_length(9999, None)
    new = scenes.reduced_word_target(150, 70, 58)
    assert 20 <= new < 150 * 58 / 70


def test_graphic_rule_and_template_vars():
    assert "implication" in graphic_rule({})
    assert "gratuitously" in graphic_rule({"graphic_content": "allowed"})
    old = "{style}. Scene: {topic}. Mood: {tone}."
    assert render_template(old, style="s", topic="t", tone="m", graphic_rule="R") == "s. Scene: t. Mood: m."
    assert render_template("{graphic_rule}", graphic_rule="R") == "R"


def _run_main(tmp_path, monkeypatch, probe):
    monkeypatch.setattr(assemble, "ffmpeg_available", lambda: False)
    monkeypatch.setattr(assemble, "probe_duration", probe)
    return main.main(["--topic", "t", "--format", "short", "--mock", "--out", str(tmp_path)])


def test_main_regenerates_once_when_too_long(tmp_path, monkeypatch, capsys):
    calls = []

    def probe(path):
        calls.append(path)
        return 12.0 if len(calls) <= 6 else 5.0  # first pass 72 s, second 30 s

    assert _run_main(tmp_path, monkeypatch, probe) == 0
    out = capsys.readouterr().out
    assert "Rewriting shorter" in out
    manifest = json.loads((next(tmp_path.iterdir()) / "manifest.json").read_text())
    assert manifest["real_seconds"] == 30.0


def test_main_fails_if_still_too_long(tmp_path, monkeypatch, capsys):
    assert _run_main(tmp_path, monkeypatch, lambda p: 15.0) == 1
    assert "over the 58 s limit" in capsys.readouterr().err


def test_main_image_style_suffix_and_graphic_rule(tmp_path, monkeypatch):
    import src.main as m
    prompts = []

    class Img:
        name = "x"

        def generate(self, prompt, out, w, h, caption=None):
            prompts.append(prompt)
            out.write_bytes(b"x")

    monkeypatch.setattr(m, "get_image_provider", lambda cfg: Img())
    monkeypatch.setattr(assemble, "ffmpeg_available", lambda: False)
    cfg = tmp_path / "c.json"
    base = json.loads(open("config/style.json").read())
    base["image_style_suffix"] = "SUFFIX_MARK"
    cfg.write_text(json.dumps(base))
    assert m.main(["--topic", "t", "--mock", "--out", str(tmp_path / "o"), "--config", str(cfg)]) == 0
    assert prompts and all(p.endswith("SUFFIX_MARK") for p in prompts)


def test_no_captions_flag(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(assemble, "ffmpeg_available", lambda: True)
    monkeypatch.setattr(assemble, "assemble_video",
                        lambda items, out, w, h, captions=False, caption_style=None: seen.update(c=captions))
    main.main(["--topic", "t", "--mock", "--out", str(tmp_path)])
    assert seen["c"] is True
    main.main(["--topic", "t", "--mock", "--out", str(tmp_path), "--no-captions"])
    assert seen["c"] is False
