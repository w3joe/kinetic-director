"""Compare two Kinetic output directories on disk, independent of the service."""

import argparse
import hashlib
import itertools
import json
from pathlib import Path


def sha(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(first, second, changed_shot):
    a, b = [json.loads((p / "take.json").read_text()) for p in (first, second)]
    if a["asset"] != b["asset"]:
        raise ValueError("The two takes use different assets")
    if [i for i, (x, y) in enumerate(zip(a["shots"], b["shots"]), 1) if x != y] != [
        changed_shot
    ]:
        raise ValueError(f"Expected an edit to shot {changed_shot} only")
    cuts = [0, 72, 120, 216, 288]
    identical = 0
    for i, (left, right) in enumerate(itertools.pairwise(cuts), 1):
        same = 0
        for frame in range(left + 1, right + 1):
            name = f"frames/{frame:04d}.png"
            if sha(first / name) == sha(second / name):
                same += 1
        print(f"Shot {i}  {same}/{right - left} identical PNGs")
        if i != changed_shot and same != right - left:
            raise ValueError(f"Unexpected change in shot {i}")
        if i == changed_shot and same == right - left:
            raise ValueError("The requested shot did not visually change")
        identical += same
    return identical


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("revision", type=Path)
    parser.add_argument("--shot", type=int, choices=[1, 2, 3, 4], default=3)
    args = parser.parse_args()
    print(f"{verify(args.original, args.revision, args.shot)}/288 identical frames")
