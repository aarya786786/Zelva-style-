"""CLI: python -m src.main --topic "..." --format short|long [--mock] [--out output]"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

from . import assemble, scenes as scenes_mod
from .config import ConfigError, get_format, load_config
from .providers import get_image_provider, get_llm, get_tts
from .providers._http import ProviderError
from .script_gen import ScriptError, generate_script, load_template, render_template


def slugify(text, limit=30):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:limit] or "video"


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Automated story video pipeline")
    p.add_argument("--topic", required=True)
    p.add_argument("--format", choices=["short", "long"], default="short")
    p.add_argument("--mock", action="store_true", help="use fake providers, no API keys needed")
    p.add_argument("--out", default="output", help="base output folder")
    p.add_argument("--captions", action="store_true", help="burn captions into the video")
    p.add_argument("--config", default=None, help="path to style.json")
    return p.parse_args(argv)


def run(args):
    cfg = load_config(args.config, mock=args.mock)
    fmt = get_format(cfg, args.format)
    run_dir = Path(args.out) / ("%s-%s" % (time.strftime("%Y%m%d-%H%M%S"), slugify(args.topic)))
    print("Run folder: %s" % run_dir)

    llm, tts, img = get_llm(cfg), get_tts(cfg), get_image_provider(cfg)
    print("Providers: llm=%s tts=%s image=%s" % (llm.name, tts.name, img.name))

    print("Step 1/4: writing script")
    script = generate_script(cfg, args.format, args.topic, llm, run_dir)

    wps = float(cfg["words_per_second"])
    max_s = fmt["max_seconds"] if args.format == "short" else None
    planned = scenes_mod.plan_scenes(script["scenes"], max_seconds=max_s, wps=wps)
    print("Planned %d scenes, about %.1f seconds" % (len(planned), scenes_mod.total_duration(planned)))

    img_template = load_template("image_prompt.txt")
    style = "%s. %s" % (cfg["visual_style"], cfg["image_style_prompt"])
    media = run_dir / "media"
    media.mkdir(parents=True, exist_ok=True)
    items = []
    print("Step 2/4: voice and Step 3/4: images")
    for i, sc in enumerate(planned):
        audio = media / ("scene_%03d%s" % (i, tts.extension))
        image = media / ("scene_%03d.png" % i)
        tts.synthesize(sc["narration"], audio, cfg["voice"], sc["duration"])
        prompt = render_template(img_template, topic=sc["image_prompt"], style=style, tone=cfg["tone"])
        img.generate(prompt, image, fmt["width"], fmt["height"], sc["narration"])
        items.append({"image": str(image), "audio": str(audio),
                      "duration": sc["duration"], "narration": sc["narration"]})

    video = run_dir / "video.mp4"
    status = "skipped"
    print("Step 4/4: assembling video")
    if assemble.ffmpeg_available():
        assemble.assemble_video(items, video, fmt["width"], fmt["height"], captions=args.captions)
        status = "rendered"
    elif args.mock:
        print("ffmpeg not found: skipping video assembly (mock mode).")
    else:
        raise assemble.AssemblyError("ffmpeg was not found. Install it (apt-get install ffmpeg).")

    manifest = {
        "topic": args.topic, "format": args.format, "mock": args.mock,
        "providers": cfg["providers"], "scenes": len(planned),
        "estimated_seconds": round(scenes_mod.total_duration(planned), 1),
        "video": str(video) if status == "rendered" else None,
        "assembly": status, "human_review_required": True,
        "files": {"script": "script.json", "fact_check": "fact_check.md"},
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Done. Review fact_check.md before any upload.")
    return run_dir


def main(argv=None):
    args = parse_args(argv)
    try:
        run(args)
    except (ConfigError, ScriptError, ProviderError, assemble.AssemblyError) as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
