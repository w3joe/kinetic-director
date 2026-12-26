"""Compare two Kinetic output directories on disk, independent of the service."""

import argparse
import hashlib
import json
from pathlib import Path


def sha(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(first, second, changed_shot):
    a, b = [json.loads((p / "take.json").read_text()) for p in (first, second)]
    if a["asset"] != b["asset"]:
        raise ValueError("The two takes use different assets")
    if [
        i
        for i, (x, y) in enumerate(zip(a["shots"], b["shots"], strict=True), 1)
        if x != y
    ] != [changed_shot]:
        raise ValueError(f"Expected an edit to shot {changed_shot} only")
    identical = 0
    old_start = new_start = 1
    for i, (old, new) in enumerate(zip(a["shots"], b["shots"], strict=True), 1):
        n_old = (
            old["seconds"] * 24 if a["asset"].get("story") else [72, 48, 96, 72][i - 1]
        )
        n_new = (
            new["seconds"] * 24 if b["asset"].get("story") else [72, 48, 96, 72][i - 1]
        )
        same = 0
        for offset in range(min(n_old, n_new)):
            left = first / f"frames/{old_start + offset:04d}.png"
            right = second / f"frames/{new_start + offset:04d}.png"
            if sha(left) == sha(right):
                same += 1
        print(f"Shot {i}  {same} identical PNGs ({n_old} to {n_new} frames)")
        if i != changed_shot and same != n_old:
            raise ValueError(f"Unexpected change in shot {i}")
        if i == changed_shot and same == n_old == n_new:
            raise ValueError("The requested shot did not visually change")
        identical += same
        old_start += n_old
        new_start += n_new
    return identical


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("revision", type=Path)
    parser.add_argument("--shot", type=int, choices=range(1, 41), default=3)
    args = parser.parse_args()
    print(f"{verify(args.original, args.revision, args.shot)} identical frames")
