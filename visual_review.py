"""Frame inspection common to Blender and the review app. Pure Python, no model required."""

import itertools
import json
from math import log2
from pathlib import Path
from statistics import pstdev


def inspect_luma(rows):
    """Score display-referred 0..255 values inside the active 2.39:1 gate only."""
    h, w = len(rows), len(rows[0])
    edge = max(0, round((h - w / 2.39) * 0.5))
    area = rows[edge : h - edge]
    values = sorted(v for row in area for v in row)
    n = len(values)
    lo, mid, hi = [values[round((n - 1) * p)] for p in (0.05, 0.5, 0.95)]
    grad = sum(abs(a - b) for row in area for a, b in itertools.pairwise(row))
    return {
        "p05": round(lo, 1),
        "median": round(mid, 1),
        "p95": round(hi, 1),
        "near_white": round(sum(v >= 250 for v in values) / n, 4),
        "near_black": round(sum(v <= 5 for v in values) / n, 4),
        "contrast": round(pstdev(values), 2),
        "edge_energy": round(grad / n, 2),
    }


def warnings(metrics):
    issues = []
    if metrics["contrast"] < 1:
        return ["Blank or nearly uniform active image"]
    if metrics["contrast"] < 7:
        issues.append("Little separation between tones")
    if metrics["near_white"] > 0.18:
        issues.append("Large areas near white")
    if metrics["near_black"] > 0.63 or metrics["p95"] < 43:
        issues.append("Very little visible shadow detail")
    if metrics["edge_energy"] < 0.8:
        issues.append("Few visible edges, check focus")
    return issues


def adjustment(metrics, spec):
    """One conservative adjustment per shot, never per frame. Avoid pumping in motion."""
    if not spec["cinema"]["auto"] or metrics["contrast"] < 1:
        return 0.0
    p95 = metrics["p95"]
    target = (
        40 if spec.get("time") == "night" or spec.get("location") == "space" else 68
    )
    if p95 < target and metrics["near_white"] < 0.005:
        return round(min(1.0, 1.5 * log2(target / max(1, p95))), 2)
    if metrics["near_white"] >= 0.18 and metrics["median"] > 138:
        return -0.75
    return 0.0


def report(folder, job):
    """Gather per-cache reviews and sample the head and tail of animated shots."""
    from PIL import Image, ImageChops, ImageStat

    summary = {"shots": [], "issues": 0, "corrections": 0}
    previous = None
    for render in job["renders"]:
        index = render["index"]
        spec = job["shots"][index]
        if not spec.get("cinema"):
            continue
        directory = Path(render["directory"])
        camera = json.loads((directory / "inspection.json").read_text())
        row = {"shot": index + 1, **camera}
        row["samples"] = []
        frames = render["frames"]
        if frames:
            board = job["board"][index]
            for frame in sorted({frames[0], board, frames[-1]}):
                with Image.open(directory / f"{frame:04}.png") as image:
                    thumb = image.convert("L").resize((160, 90), Image.Resampling.BOX)
                if frame == board:
                    if previous is not None:
                        diff = ImageStat.Stat(
                            ImageChops.difference(previous, thumb)
                        ).mean[0]
                        if diff < 0.65:
                            row["issues"].append(
                                "Nearly identical to the preceding board frame"
                            )
                    previous = thumb
                else:
                    data = thumb.tobytes()
                    result = inspect_luma(
                        [data[x : x + 160] for x in range(0, len(data), 160)]
                    )
                    row["issues"].extend(
                        f"Frame {frame}: {msg}" for msg in warnings(result)
                    )
                row["samples"].append(frame)
        if spec.get("stand_in"):
            row["issues"].append("Planned stand-in: " + spec["stand_in"])
        summary["issues"] += len(row["issues"])
        summary["corrections"] += len(row["corrections"])
        summary["shots"].append(row)
    if summary["shots"]:
        (Path(folder) / "review.json").write_text(json.dumps(summary, indent=2))
    return summary
