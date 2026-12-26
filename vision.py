"""Local CPU CLIP pass. Semantic comparisons are review hints only."""

import json
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps
from tokenizers import Tokenizer


def features(kind, values):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.inter_op_num_threads = 1
    model = ort.InferenceSession(
        f"{kind}_model_quantized.onnx",
        sess_options=opts,
        providers=["CPUExecutionProvider"],
    )
    name = model.get_inputs()[0].name
    vectors = np.vstack([model.run(None, {name: v[None]})[0] for v in values])
    return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-9)


def pixels(path):
    with Image.open(path) as im:
        box = ImageOps.fit(
            im.convert("RGB"), (224, 224), method=Image.Resampling.BICUBIC
        )
    rgb = np.asarray(box) / 255
    return (
        (
            (rgb - [0.48145466, 0.4578275, 0.40821073])
            / [0.26862954, 0.26130258, 0.27577711]
        )
        .astype("f")
        .transpose(2, 0, 1)
    )


def inspect(folder):
    report = json.loads((folder / "review.json").read_text())
    shots = json.loads((folder / "job.json").read_text())["shots"]
    tokenizer = Tokenizer.from_file("tokenizer.json")
    tokenizer.enable_truncation(max_length=77)
    text = features(
        "text",
        [np.array(tokenizer.encode(s["beat"]).ids, dtype=np.int64) for s in shots],
    )
    frames = features(
        "vision", [pixels(folder / f"shot-{i + 1}.jpg") for i in range(len(shots))]
    )
    for i, (row, scores) in enumerate(
        zip(report["shots"], frames @ text.T, strict=True)
    ):
        match = int(np.argmax(scores))
        row["alignment"] = {
            "closest_beat": match + 1,
            "similarity": round(float(scores[i]), 3),
            "margin": round(float(scores[match] - scores[i]), 3),
        }
        if scores[match] - scores[i] > 0.07:
            row["issues"].append(
                f"Check staging. Image resembles the description of shot {match + 1} more closely."
            )
            report["issues"] += 1
    report["vision"] = "CLIP ViT-B/32 · CPU"
    (folder / "review.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    if sys.argv[1] == "rank":
        path = Path(sys.argv[2])
        data = json.loads(path.read_text())
        enc = Tokenizer.from_file("tokenizer.json")
        enc.enable_truncation(max_length=77)
        query = features(
            "text", [np.array(enc.encode(data["query"]).ids, dtype=np.int64)]
        )
        scores = features("vision", [pixels(p) for p in data["paths"]]) @ query.T
        path.write_text(json.dumps(scores[:, 0].tolist()))
    else:
        inspect(Path(sys.argv[1]))
