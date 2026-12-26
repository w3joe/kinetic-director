import json
import os
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cinema_scene

job = json.loads(Path(sys.argv[-2]).read_text())
i = int(sys.argv[-1])
sc = next(s for s in bpy.data.scenes if s.name.startswith(f"{i + 1:02} •"))
bpy.context.window.scene = sc
for s in list(bpy.data.scenes):
    if s != sc:
        bpy.data.scenes.remove(s)
bpy.data.orphans_purge(do_recursive=True)
if os.getenv("KINETIC_DEVICE", "CUDA") != "CPU":
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "CUDA"
    prefs.refresh_devices()
    for d in prefs.devices:
        d.use = d.type == "CUDA"
    assert any(d.use for d in prefs.devices)
    sc.cycles.device = "GPU"
else:
    sc.cycles.device = "CPU"
r = job["renders"][i]
sc.render.resolution_x = r["width"]
sc.render.resolution_y = r["width"] * 9 // 16
sc.cycles.samples = r["samples"]
sc.render.use_persistent_data = True
if r["width"] in (512, 896):
    cinema_scene._draft(sc, True)
import resource
import time

start = time.monotonic()
rendered = 0
for n in r["frames"]:
    dst = Path(r["directory"]) / f"{n:04d}.png"
    if dst.exists():
        continue
    sc.frame_set(n)
    sc.render.filepath = str(dst.with_suffix(".tmp.png"))
    bpy.ops.render.render(write_still=True, scene=sc.name)
    dst.with_suffix(".tmp.png").replace(dst)
    rendered += 1
    print("FRAME", i + 1, n, flush=True)
    metrics = {
        "shot": i + 1,
        "frames": rendered,
        "seconds_per_frame": (time.monotonic() - start) / rendered,
        "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "device": sc.cycles.device,
    }
    Path(r["directory"], "performance.json").write_text(json.dumps(metrics))
