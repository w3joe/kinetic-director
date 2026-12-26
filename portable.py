"""Portable Computer entry point. stdout is reserved for MCP."""

from mcp.server.fastmcp import FastMCP

import studio
from director import ASSETS, HOME
from director import inspect_asset as describe

mcp = FastMCP(
    "Kinetic",
    instructions="""Direct editable Blender films. For cinematic shorts use asset signal, a night observatory, a transmission, a dish turning and a celestial reply, each 3-12 seconds at 24fps. For 12-second product films use umbra or a GLB. Inspect the product, decide the mood, camera, light and timing for four shots, then ask the Qwen4 worker to design them. Use job_status before the next action. Review validate_cut, only lock shots the user explicitly approves and send shot-specific notes. Never claim a render is complete before job_status reports complete.""",
)


@mcp.tool()
def inspect_asset(asset: str = "umbra") -> dict:
    """Inspect supported parts and available local, embedded GLBs before planning."""
    return {
        "asset": describe(asset),
        "available": ["umbra", "signal"] + [p.name for p in ASSETS.glob("*.glb")],
        "frames": [168, 144, 216, 192] if asset == "signal" else [72, 48, 96, 72],
        "fps": 24,
    }


@mcp.tool()
def generate_shot(brief: str, asset: str = "umbra", quality: str = "board") -> dict:
    """Direct four linked shots through local Qwen4. Set asset=signal for a cinematic observatory short, umbra for the lens. Include visual instructions for each shot. quality: board, preview, project or final. Returns job ID."""
    if asset == "umbra" and (
        "observatory" in brief.lower() or "radio telescope" in brief.lower()
    ):
        raise ValueError(
            "The observatory requires asset=signal. Retry without substituting the lens."
        )
    return studio.start(
        "create", note=brief, asset=asset, quality=quality, origin="MCP"
    )


@mcp.tool()
def revise_shot(take: str, shot: int, note: str, quality: str = "preview") -> dict:
    """Revise one unlocked shot numbered 1-4 in current take through local Qwen4."""
    return studio.start(
        "revise", note=note, shot=shot, base=take, quality=quality, origin="MCP"
    )


@mcp.tool()
def lock_shots(numbers: list[int]) -> list[int]:
    """Replace all locks with the supplied approved shot numbers. Use [] to clear."""
    return studio.locks(numbers)


@mcp.tool()
def validate_cut() -> dict:
    """Read current take, validated designs, frame cache keys, changed shot IDs and approvals."""
    return studio.check()


@mcp.tool()
def render_preview(take: str) -> dict:
    """Render the approved take at its planned duration. Poll job_status using the returned id."""
    return studio.start("render", base=take, origin="MCP")


@mcp.tool()
def export_cut(take: str, quality: str = "final") -> dict:
    """Export project for editable Blender only or final for 1080p, PNGs and H.264."""
    return studio.start("render", base=take, quality=quality, origin="MCP")


@mcp.tool()
def job_status(job_id: str) -> dict:
    """Return progress, validation errors or output folder for a completed job."""
    data = studio.status(job_id)
    if data["state"] == "complete":
        data["folder"] = str(HOME / "outputs" / job_id)
    return data


if __name__ == "__main__":
    mcp.run(transport="stdio")
