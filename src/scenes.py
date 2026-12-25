"""Scene timing helpers."""
DEFAULT_WPS = 2.7
MIN_SCENE_SECONDS = 2.0


def estimate_duration(text, wps=DEFAULT_WPS):
    return len(text.split()) / float(wps)


def plan_scenes(scenes, max_seconds=None, wps=DEFAULT_WPS, min_seconds=MIN_SCENE_SECONDS):
    """Return scenes with 'duration'. Very short scenes are merged into the next one.
    If max_seconds is set, narration is trimmed (and later scenes dropped) to fit."""
    merged = []
    carry = None
    for s in scenes:
        cur = {"narration": s["narration"].strip(), "image_prompt": s["image_prompt"]}
        if carry:
            cur["narration"] = carry["narration"] + " " + cur["narration"]
            cur["image_prompt"] = carry["image_prompt"]
            carry = None
        if estimate_duration(cur["narration"], wps) < min_seconds:
            carry = cur
            continue
        merged.append(cur)
    if carry:
        if merged:
            merged[-1]["narration"] += " " + carry["narration"]
        else:
            merged.append(carry)

    if max_seconds is not None:
        budget = int(max_seconds * wps)
        kept = []
        for s in merged:
            if budget <= 0:
                break
            words = s["narration"].split()
            if len(words) > budget:
                words = words[:budget]
                text = " ".join(words)
                if not text.endswith((".", "!", "?")):
                    text += "."
                s = dict(s, narration=text)
            budget -= len(words)
            kept.append(s)
        merged = kept

    for s in merged:
        s["duration"] = round(estimate_duration(s["narration"], wps), 2)
    return merged


def total_duration(scenes):
    return sum(s["duration"] for s in scenes)
