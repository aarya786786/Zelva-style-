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
from .script_gen import (ScriptError, generate_script, graphic_rule, load_template,
                         render_template)


def slugify(text, limit=30):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:limit] or "video"


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Automated story video pipeline")
    p.add_argument("--topic", required=True)
    p.add_argument("--format", choices=["short", "long"], default="short")
    p.add_argument("--mock", action="store_true", help="use fake providers, no API keys needed")
    p.add_argument("--out", default="output", help="base output folder")
    p.add_argument("--captions", action="store_true",
                   help="no-op, captions are on by default for shorts (kept for old workflows)")
    p.add_argument("--no-captions", action="store_true", help="do not burn captions into the video")
    p.add_argument("--config", default=None, help="path to style.json")
    return p.parse_args(argv)


def run(args):
    cfg = load_config(args.config, mock=args.mock)
    fmt = get_format(cfg, args.format)
    run_dir = Path(args.out) / ("%s-%s" % (time.strftime("%Y%m%d-%H%M%S"), slugify(args.topic)))
    print("Run folder: %s" % run_dir)

    llm, tts, img = get_llm(cfg), get_tts(cfg), get_image_provider(cfg)
    print("Providers: llm=%s tts=%s image=%s" % (llm.name, tts.name, img.name))

    wps = float(cfg["words_per_second"])
    max_s = fmt["max_seconds"] if args.format == "short" else None
    media = run_dir / "media"
    media.mkdir(parents=True, exist_ok=True)

    word_target = fmt["word_target"]
    attempt = 0
    while True:
        print("Step 1/4: writing script (word target %d)" % word_target)
        script = generate_script(cfg, args.format, args.topic, llm, run_dir, word_target=word_target)
        planned = scenes_mod.plan_scenes(script["scenes"], wps=wps)
        print("Planned %d scenes, about %.1f seconds" % (len(planned), scenes_mod.total_duration(planned)))

        print("Step 2/4: voice")
        audio_paths = []
        for i, sc in enumerate(planned):
            audio = media / ("scene_%03d%s" % (i, tts.extension))
            tts.synthesize(sc["narration"], audio, cfg["voice"], sc["duration"])
            audio_paths.append(audio)
        durations, all_real = scenes_mod.measure_durations(
            audio_paths, [sc["duration"] for sc in planned], assemble.probe_duration)
        total = sum(durations)
        if not all_real:
            print("WARNING: ffprobe not available, using estimated durations.")
        if scenes_mod.check_length(total, max_s):
            break
        if attempt >= 1:
            raise scenes_mod.LengthError(
                "Narration is %.1f s, over the %s s limit, even after shortening the script. "
                "Lower word_target in config or pick a narrower topic." % (total, max_s))
        attempt += 1
        word_target = scenes_mod.reduced_word_target(word_target, total, max_s)
        print("WARNING: narration is %.1f s (limit %s s). Rewriting shorter." % (total, max_s))

    img_template = load_template("image_prompt.txt")
    style = "%s. %s" % (cfg["visual_style"], cfg["image_style_prompt"])
    suffix = str(cfg.get("image_style_suffix", "")).strip()
    rule = graphic_rule(cfg)
    items = []
    print("Step 3/4: images")
    for i, sc in enumerate(planned):
        image = media / ("scene_%03d.png" % i)
        prompt = render_template(img_template, topic=sc["image_prompt"], style=style,
                                 tone=cfg["tone"], graphic_rule=rule)
        if suffix:
            prompt = "%s %s" % (prompt.strip(), suffix)
        img.generate(prompt, image, fmt["width"], fmt["height"], sc["narration"])
        item = {"image": str(image), "audio": str(audio_paths[i]),
                "duration": round(durations[i], 2), "narration": sc["narration"]}
        if sc.get("location"):
            item["location"] = sc["location"]
        items.append(item)

    captions = (args.format == "short" and not args.no_captions) or args.captions
    if args.no_captions:
        captions = False

    video = run_dir / "video.mp4"
    status = "skipped"
    print("Step 4/4: assembling video")
    if assemble.ffmpeg_available():
        assemble.assemble_video(items, video, fmt["width"], fmt["height"], captions=captions,
                                caption_style=cfg.get("caption"))
        status = "rendered"
    elif args.mock:
        print("ffmpeg not found: skipping video assembly (mock mode).")
    else:
        raise assemble.AssemblyError("ffmpeg was not found. Install it (apt-get install ffmpeg).")

    manifest = {
        "topic": args.topic, "format": args.format, "mock": args.mock,
        "providers": cfg["providers"], "scenes": len(planned),
        "estimated_seconds": round(scenes_mod.total_duration(planned), 1),
        "real_seconds": round(total, 1) if all_real else None,
        "image_fallbacks": getattr(img, "fallback_count", 0),
        "tts_used": getattr(tts, "used", None) or {tts.name: len(planned)},
        "captions": captions,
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
    except (ConfigError, ScriptError, ProviderError, assemble.AssemblyError,
            scenes_mod.LengthError) as e:
        print("ERROR: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
