"""ffmpeg assembly. Arg builders are pure functions; no shell is ever used."""
import math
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


DEFAULT_CAPTION = {"color": "#FFD400", "outline": 8, "words_per_chunk": 3}
LOCATION_SECONDS = 3.0
CAPTION_Y = "h*0.70"


def chunk_words(text, per=3):
    """Split text into chunks of 2-3 words, spread evenly (no lone trailing word)."""
    per = 2 if int(per) <= 2 else 3
    words = text.split()
    if not words:
        return []
    k = math.ceil(len(words) / per)
    base, extra = divmod(len(words), k)
    chunks, i = [], 0
    for n in range(k):
        size = base + (1 if n < extra else 0)
        chunks.append(" ".join(words[i:i + size]))
        i += size
    return chunks


def chunk_timings(chunks, duration):
    """(start, end) per chunk, proportional to text length, covering the full duration."""
    weights = [len(c) + 1 for c in chunks]
    total = float(sum(weights)) or 1.0
    out, t = [], 0.0
    for w in weights:
        end = t + duration * w / total
        out.append((round(t, 3), round(end, 3)))
        t = end
    if out:
        out[-1] = (out[-1][0], round(float(duration), 3))
    return out


def caption_fontsize(chunk, width, max_frac=0.9):
    """Big by default, shrunk so the longest line stays inside the frame."""
    size = width // 12
    fit = int(width * max_frac / (0.68 * max(1, len(chunk))))
    return max(24, min(size, fit))


def _color(c):
    c = str(c).strip()
    return "0x" + c[1:] if c.startswith("#") else c


def drawtext_filter(textfile, fontsize, color, y, enable=None, outline=0, outline_color="black"):
    """One drawtext filter reading literal text from a file. expansion=none makes % literal."""
    f = ("drawtext=fontfile='%s':textfile='%s':expansion=none:fontcolor=%s:fontsize=%d"
         ":x=(w-text_w)/2:y=%s"
         % (_escape_filter_path(FONT), _escape_filter_path(textfile), _color(color), fontsize, y))
    if outline:
        f += ":borderw=%d:bordercolor=%s" % (outline, outline_color)
    if enable:
        f += ":enable='between(t,%.3f,%.3f)'" % enable
    return f


def caption_filters(textfiles, chunks, duration, width, style=None):
    """Filters for yellow, black-outlined, bottom-center captions, one per chunk."""
    st = dict(DEFAULT_CAPTION, **(style or {}))
    return [drawtext_filter(tf, caption_fontsize(c, width), st["color"], CAPTION_Y,
                            enable=span, outline=int(st["outline"]))
            for tf, c, span in zip(textfiles, chunks, chunk_timings(chunks, duration))]


def location_filter(textfile, text, duration, width):
    """Small white place-name card, top-center, for the first ~3 seconds."""
    size = max(24, min(width // 22, int(width * 0.9 / (0.68 * max(1, len(text))))))
    return drawtext_filter(textfile, size, "white", "h*0.08",
                           enable=(0.0, min(LOCATION_SECONDS, float(duration))), outline=3)


def build_scene_args(image, audio, out, duration, width, height, caption_file=None, fps=FPS,
                     overlays=None):
    frames = max(1, int(round(duration * fps)))
    vf = ("scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,"
          "zoompan=z='min(zoom+0.0006,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          ":d=%d:s=%dx%d:fps=%d") % (width, height, width, height, frames, width, height, fps)
    if caption_file:
        vf += (",drawtext=fontfile='%s':textfile='%s':fontcolor=white:fontsize=%d"
               ":box=1:boxcolor=black@0.55:boxborderw=12:x=(w-text_w)/2:y=h*0.78"
               % (_escape_filter_path(FONT), _escape_filter_path(caption_file), max(24, width // 28)))
    for o in overlays or []:
        vf += "," + o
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


def _run(args, cwd=None):
    try:
        subprocess.run(args, check=True, capture_output=True, text=True, cwd=cwd)
    except subprocess.CalledProcessError as e:
        raise AssemblyError("ffmpeg failed: %s" % (e.stderr or "")[-500:])


def _write_text(path, text):
    text = "".join(ch for ch in text if ch == " " or ch.isprintable())
    Path(path).write_text(text, encoding="utf-8")


def assemble_video(items, out_path, width, height, captions=False, caption_style=None):
    """items: list of dicts with image, audio, duration, narration, optional location.
    Returns out_path. ffmpeg runs inside the clips folder so filter files use plain names."""
    require_ffmpeg()
    out_path = Path(out_path)
    work = out_path.parent / "clips"
    work.mkdir(parents=True, exist_ok=True)
    clips = []
    per = (caption_style or {}).get("words_per_chunk", DEFAULT_CAPTION["words_per_chunk"])
    for i, it in enumerate(items):
        clip = (work / ("clip_%03d.mp4" % i)).resolve()
        dur = probe_duration(it["audio"]) or it["duration"]
        overlays = []
        if captions:
            chunks = chunk_words(it["narration"], per)
            names = []
            for j, c in enumerate(chunks):
                name = "cap_%03d_%03d.txt" % (i, j)
                _write_text(work / name, c)
                names.append(name)
            overlays += caption_filters(names, chunks, dur, width, caption_style)
        if it.get("location"):
            name = "loc_%03d.txt" % i
            _write_text(work / name, it["location"])
            overlays.append(location_filter(name, it["location"], dur, width))
        args = build_scene_args(Path(it["image"]).resolve(), Path(it["audio"]).resolve(), clip,
                                dur, width, height, overlays=overlays)
        _run(args, cwd=str(work))
        clips.append(clip)
    list_file = work / "concat.txt"
    list_file.write_text("".join("file '%s'\n" % c for c in clips), encoding="utf-8")
    _run(build_concat_args(list_file.resolve(), out_path.resolve()))
    return out_path
