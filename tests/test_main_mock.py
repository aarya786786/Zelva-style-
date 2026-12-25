import json
from src import assemble, main


def test_mock_run_without_ffmpeg(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(assemble, "ffmpeg_available", lambda: False)
    code = main.main(["--topic", "Test story", "--format", "short", "--mock", "--out", str(tmp_path)])
    assert code == 0
    run = next(tmp_path.iterdir())
    assert (run / "script.json").exists() and (run / "fact_check.md").exists()
    manifest = json.loads((run / "manifest.json").read_text())
    assert manifest["assembly"] == "skipped" and manifest["human_review_required"]
    assert "skipping video assembly" in capsys.readouterr().out
    assert (run / "media" / "scene_000.wav").exists()


def test_long_mock_run(tmp_path, monkeypatch):
    monkeypatch.setattr(assemble, "ffmpeg_available", lambda: False)
    assert main.main(["--topic", "x", "--format", "long", "--mock", "--out", str(tmp_path)]) == 0


def test_real_mode_without_key_fails_cleanly(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert main.main(["--topic", "x", "--out", str(tmp_path)]) == 1
