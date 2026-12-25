"""ffmpeg assembly. Arg builders are pure functions; no shell is ever used."""
import shutil
import subprocess
from pathlib import Path

FPS = 30
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


class AssemblyError(Exception):
    pass


def ffmpeg_available():
    return shutil.which("ffmpeg") is not None


def require_ffmpeg():
    if not ffmpeg_available():
        raise AssemblyError("ffmpeg was not found. Install it (apt-get install ffmpeg) "
                            "or run with --mock to skip video assembly.")


def _escape_filter_path(p):
    return str(p).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def build_scene_args(image, audio, out, duration, width, height, caption_file=None, fps=FPS):
    frames = max(1, int(round(duration * fps)))
    vf = ("scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,"
          "zoompan=z='min(zoom+0.0006,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          ":d=%d:s=%dx%d:fps=%d") % (width, height, width, height, frames, width, height, fps)
    if caption_file:
        vf += (",drawtext=fontfile='%s':textfile='%s':fontcolor=white:fontsize=%d"
               ":box=1:boxcolor=black@0.55:boxborderw=12:x=(w-text_w)/2:y=h*0.78"
               % (_escape_filter_path(FONT), _escape_filter_path(caption_file), max(24, width // 28)))
    return ["ffmpeg", "-y", "-loglevel", "error",
            "-loop", "1", "-framerate", str(fps), "-i", str(image),
            "-i", str(audio),
            "-vf", vf, "-t", "%.3f" % duration,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps),
            "-c:a", "aac", "-ar", "44100", "-ac", "2", "-shortest", str(out)]


def build_concat_args(list_file, out):
    return ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
            "-i", str(list_file), "-c", "copy", str(out)]


def probe_duration(path):
    """Audio length in seconds via ffprobe, or None if unavailable."""
    if not shutil.which("ffprobe"):
        return None
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", str(path)],
                           capture_output=True, text=True, check=True)
        return float(r.stdout.strip())
    except (subprocess.CalledProcessError, ValueError):
        return None


def _run(args):
    try:
        subprocess.run(args, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as e:
        raise AssemblyError("ffmpeg failed: %s" % (e.stderr or "")[-500:])


def assemble_video(items, out_path, width, height, captions=False):
    """items: list of dicts with image, audio, duration, narration. Returns out_path."""
    require_ffmpeg()
    out_path = Path(out_path)
    work = out_path.parent / "clips"
    work.mkdir(parents=True, exist_ok=True)
    clips = []
    for i, it in enumerate(items):
        clip = work / ("clip_%03d.mp4" % i)
        cap = None
        if captions:
            cap = work / ("caption_%03d.txt" % i)
            cap.write_text(it["narration"], encoding="utf-8")
        dur = probe_duration(it["audio"]) or it["duration"]
        _run(build_scene_args(it["image"], it["audio"], clip, dur, width, height, cap))
        clips.append(clip)
    list_file = work / "concat.txt"
    list_file.write_text("".join("file '%s'\n" % c.resolve() for c in clips), encoding="utf-8")
    _run(build_concat_args(list_file, out_path))
    return out_path
