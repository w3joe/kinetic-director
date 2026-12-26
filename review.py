"""Loopback-only review service. Local UI and Portable share the same job queue."""

import json
import mimetypes
import os
import re
import shutil
import subprocess
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import art
import research
import studio
import visual_refs
from director import ASSETS, BRIEF, HOME, ROOT, SIGNAL_BRIEF
from render import binary

DIST = ROOT / "web" / "dist"


def telemetry():
    stats = {}
    try:
        lines = Path("/proc/meminfo").read_text().splitlines()
        mem = {l.split(":")[0]: int(l.split()[1]) for l in lines}
        stats["available"] = round(mem["MemAvailable"] / 1048576, 1)
        stats["total"] = round(mem["MemTotal"] / 1048576)
        fields = (
            subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=name,utilization.gpu",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
                timeout=2,
            )
            .splitlines()[0]
            .split(",")
        )
        stats.update(device=fields[0], gpu=int(fields[1]))
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        pass
    return stats


def snapshot():
    try:
        from film import BRIEF as film_brief
    except ImportError:
        film_brief = ""
    db = studio.state()
    last = studio.status(db["last"]) if db["last"] else None
    for take in db["takes"]:
        # Per-frame motion capture data is served separately on demand.
        if take.get("direction"):
            take["substitutions"] = (
                take.get("production", {}).get("art_report", {}).get("warnings", [])
            )
            take["direction"] = {
                "values": {},
                "title": "Custom",
                "brief": "",
                **take["direction"],
            }
        take.pop("production", None)
        if take["asset"]["name"] == "film":
            for output in take["outputs"].values():
                output["storyboardPdf"] = (
                    HOME / "outputs" / output["id"] / "storyboard.pdf"
                ).is_file()
    return dict(
        examples=[
            {"key": f.stem, "title": json.loads(f.read_text())["treatment"]["title"]}
            for f in sorted((ROOT / "examples").glob("*.json"))
            if not f.is_symlink() and re.fullmatch(r"[a-z0-9_-]+", f.stem)
        ],
        **db,
        job=last,
        defaultBrief=BRIEF,
        shortBrief=SIGNAL_BRIEF,
        filmBrief=film_brief,
        assets=["film", "umbra", "signal"]
        + [f.name for f in ASSETS.glob("*.glb") if f.is_file() and not f.is_symlink()],
        metrics=telemetry(),
    )


class Server(BaseHTTPRequestHandler):
    def valid(self):
        return self.headers.get("Host") in {
            f"{h}:{self.server.server_port}" for h in ["localhost", "127.0.0.1"]
        }

    def reply(self, obj, code=200):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if (
            not self.valid()
            or self.headers.get("Origin") != "http://" + self.headers["Host"]
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.send_error(403)
        try:
            n = int(self.headers["Content-Length"])
            if not 0 < n < (12000000 if self.path == "/api/visual/upload" else 524288):
                raise ValueError("Invalid request size")
            args = json.loads(self.rfile.read(n))
            if self.path == "/api/visual/upload":
                result = visual_refs.upload(args["data"], args.get("title", "Upload"))
            elif self.path == "/api/visual/search":
                result = visual_refs.search(args["topic"])
            elif self.path == "/api/visual/library":
                result = visual_refs.library(args.get("query", ""))
            elif self.path == "/api/visual/validate":
                result = art.validate(args)
                if result.get("references"):
                    result["references"] = [
                        visual_refs.Study.model_validate(v).model_dump()
                        for v in result["references"]
                    ]
                if not result:
                    raise ValueError("Empty direction")
                result = {"title": "Custom", "values": {}, "brief": "", **result}
            elif self.path == "/api/visual/topics":
                result = art.subjects(args["brief"], args["story"])
            elif self.path == "/api/visual/preview":
                result = art.preview(args["base"], args["direction"])
            elif self.path == "/api/visual/propose":
                result = art.propose(
                    args["brief"],
                    args.get("references"),
                    args.get("story", ""),
                    args.get("count", 2),
                )
            elif self.path == "/api/visual/measure":
                result = visual_refs.resolve(args)
            elif self.path == "/api/locks":
                result = studio.locks(args["numbers"])
            elif self.path == "/api/research":
                result = research.research_story(args["topic"])
            elif self.path == "/api/research/get":
                result = {
                    "research_id": args["research_id"],
                    **research.get(args["research_id"]),
                }
            elif self.path == "/api/write":
                from film import develop

                result = develop(
                    args["note"],
                    args["seconds"],
                    args.get("style", "auto"),
                    direction=art.validate(args["direction"])
                    if args.get("direction")
                    else None,
                    packet=research.select(args.get("research_id"), args.get("idea")),
                )
            elif self.path == "/api/example":
                name = args["key"]
                if not isinstance(name, str) or not re.fullmatch(
                    r"[a-z0-9_-]{1,48}", name
                ):
                    raise ValueError("Select an example")
                example = ROOT / "examples" / (name + ".json")
                if example.is_symlink() or not example.is_file():
                    raise ValueError("Unknown example")
                result = studio.start(
                    "stage", controls=json.loads(example.read_text()), origin="Review"
                )
            elif self.path == "/api/start":
                result = studio.start(**args, origin="Review")
            elif self.path == "/api/open":
                key = args["id"]
                if studio.status(key)["state"] != "complete":
                    raise ValueError("Export is incomplete")
                export = HOME / "outputs" / key
                edits = HOME / "edits"
                edits.mkdir(exist_ok=True)
                copy = edits / f"{key}-{uuid.uuid4().hex[:8]}.blend"
                shutil.copyfile(export / "First-Light.blend", copy)
                desktop = Path.home() / ".local/share/kinetic-tools/blender"
                viewer = os.getenv("KINETIC_VIEWER") or (
                    str(desktop) if desktop.is_file() else binary()
                )
                subprocess.Popen(
                    [
                        viewer,
                        "--disable-autoexec",
                        str(copy),
                    ],
                    start_new_session=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                result = {"opened": key}
            else:
                return self.send_error(404)
            self.reply(result)
        except (
            ValueError,
            TypeError,
            KeyError,
            OSError,
            RuntimeError,
            subprocess.SubprocessError,
        ) as e:
            self.reply({"error": str(e)}, 400)

    def do_GET(self):
        if not self.valid():
            return self.send_error(403)
        path = urlsplit(self.path).path
        if path == "/api/visual/controls":
            return self.reply(art.MANIFEST)
        if re.fullmatch(r"/api/visual/[0-9a-f]{32}\.png", path):
            file = visual_refs.root() / path.split("/")[-1]
        elif path == "/api/state":
            return self.reply(snapshot())
        elif re.fullmatch(
            r"/media/[a-f0-9]{12}/(First-Light\.(mp4|blend|wav)|board\.jpg|story\.txt|review\.json|production\.json|speech\.json|dialogue\.srt|storyboard\.pdf|shot-(?:[1-9]|[1-3][0-9]|40)\.jpg|frames/[0-9]{4}\.png)",
            path,
        ):
            file = HOME / "outputs" / path[7:]
        elif path == "/":
            file = DIST / "index.html"
        elif re.fullmatch(r"/assets/[\w-]+\.(js|css|woff2)", path):
            file = DIST / path[1:]
        else:
            return self.send_error(404)
        if not file.is_file():
            return self.send_error(404)
        size = file.stat().st_size
        lo = 0
        hi = size - 1
        r = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        if r:
            lo = int(r[1])
            hi = min(hi, int(r[2] or hi))
            if lo > hi:
                return self.send_error(416)
        self.send_response(206 if r else 200)
        if r:
            self.send_header("Content-Range", f"bytes {lo}-{hi}/{size}")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header(
            "Content-Type",
            mimetypes.guess_type(file.name)[0] or "application/octet-stream",
        )
        self.send_header("Content-Length", str(hi - lo + 1))
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'",
        )
        self.end_headers()
        try:
            with file.open("rb") as f:
                f.seek(lo)
                remain = hi - lo + 1
                while remain:
                    data = f.read(min(1024 * 256, remain))
                    if not data:
                        break
                    self.wfile.write(data)
                    remain -= len(data)
        except (ConnectionResetError, BrokenPipeError):
            pass


if __name__ == "__main__":
    port = int(os.getenv("KINETIC_REVIEW_PORT", "7480"))
    if not (DIST / "index.html").exists():
        raise SystemExit(
            "Build the review app first. Run npm --prefix web ci && npm --prefix web run build"
        )
    print(f"Review on http://127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Server).serve_forever()
