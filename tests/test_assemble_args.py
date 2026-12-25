import inspect
from src import assemble
from src.assemble import build_concat_args, build_scene_args


def test_scene_args_list_no_shell():
    args = build_scene_args("i.png", "a.wav", "o.mp4", 4.0, 1080, 1920)
    assert isinstance(args, list) and args[0] == "ffmpeg"
    vf = args[args.index("-vf") + 1]
    assert "zoompan" in vf and "1080x1920" in vf and "d=120" in vf
    assert "drawtext" not in vf
    assert args[-1] == "o.mp4"


def test_caption_adds_drawtext():
    args = build_scene_args("i.png", "a.wav", "o.mp4", 2, 1920, 1080, caption_file="c:/x.txt")
    assert "drawtext" in args[args.index("-vf") + 1]


def test_concat_args():
    args = build_concat_args("l.txt", "v.mp4")
    assert args[-1] == "v.mp4" and "concat" in args


def test_no_shell_true_in_source():
    assert "shell=True" not in inspect.getsource(assemble)


def test_missing_ffmpeg_error(monkeypatch):
    import pytest
    monkeypatch.setattr(assemble.shutil, "which", lambda n: None)
    with pytest.raises(assemble.AssemblyError):
        assemble.require_ffmpeg()
