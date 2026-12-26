"""Reproducible prompts, each passed through the ordinary local Story pipeline."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import director
import film

BRIEFS = {
    "hours": (
        180,
        "natural",
        "An emotional short film about an elderly watchmaker who discovers that the clocks in his workshop are counting backwards. No dialogue. A single elderly man, grey hair, ink blue work coat. Follow his reactions in the clock workshop. Intercut his memories on a windswept coast, the forest and a railway station. Give him a meaningful choice. Vary the light, framing and camera motion. Use 18 shots.",
    ),
    "platform": (
        60,
        "paper",
        "A playful cut-paper comedy in 9 shots. Two adult strangers in saffron and teal raincoats at a railway station each pretend to be the conductor of the very late train. The station clock has stopped. They start conducting each other's movements instead. They end with a bow. Show the pair, singles and reactions. One very short English exchange only. One stable railway platform, bold graphic shapes, playful rhythm. No train appears.",
    ),
    "orbit": (
        30,
        "natural",
        "A luxury launch commercial for a sculptural orbital listening device. Use the supplied product named halo.glb in every shot. It turns slowly in a bare product studio with a rich ink blue backdrop and copper edge light. No people, no dialogue. Vary angle, lens and distance, from intimate material details to a complete silhouette. Use 5 shots. End with title HALO.",
    ),
}


def design(key):
    seconds, style, note = BRIEFS[key]
    shots, stats = film.design(
        note, seconds=seconds, style=style, progress=lambda **x: print(x, flush=True)
    )
    treatment = stats.pop("treatment")
    return {
        "asset": director.inspect_asset("film"),
        "shots": shots,
        "style": style,
        "treatment": treatment,
        "stats": stats,
        "note": note,
        "imports": {
            s["subject"]: director.inspect_asset(s["subject"])["sha256"]
            for s in shots
            if s["subject"].endswith(".glb")
        },
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("key", choices=list(BRIEFS))
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(design(args.key), indent=2))
