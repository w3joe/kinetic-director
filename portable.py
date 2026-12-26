"""Portable Computer entry point. stdout is reserved for MCP."""

from typing import Literal

from mcp.server.fastmcp import FastMCP

import studio
from director import ASSETS, HOME
from director import inspect_asset as describe

Style = Literal["original", "natural", "noir", "neon", "paper"]
PlanStyle = Literal["auto", "original", "natural", "noir", "neon", "paper"]

mcp = FastMCP(
    "Kinetic",
    instructions="""Default to Story mode. When asked only for a story or treatment, use write_story. Keep the user's format, audience, cast and setting. Allow Kinetic to select the preview style unless one is requested. Flag stand-ins in validate_cut before rendering. Use plan_storyboard with the user's idea and target seconds. For a new look on the current film, use restyle_storyboard after confirming all shots are unlocked. Kinetic plans chapters and shots using local Qwen4. Check job_status and validate_cut, then let the user review the storyboard. Only render or lock shots when requested. Use generate_shot with asset signal for the special radio observatory film or umbra for a lens commercial. Never substitute a different asset. Never claim a render is complete before job_status reports complete.""",
)


@mcp.tool()
def write_story(brief: str, seconds: int = 180, style: PlanStyle = "auto") -> dict:
    """Write a new treatment, continuity notes and chapter outline without changing the active take or rendering."""
    from film import develop

    return develop(brief, seconds, style)


@mcp.tool()
def plan_storyboard(
    brief: str, seconds: int = 180, style: PlanStyle = "auto", draft: str | None = None
) -> dict:
    """Plan a story and render one still per shot. Pass approved story prose in draft to preserve its exact text. Use 6–300 seconds, 180 for three minutes. Returns a job ID. Wait for approval before rendering a movie."""
    return studio.start(
        "create",
        note=brief,
        asset="film",
        draft=draft,
        seconds=seconds,
        style=style,
        quality="board",
        origin="MCP",
    )


@mcp.tool()
def inspect_asset(asset: str = "film") -> dict:
    """Inspect supported parts and available local, embedded GLBs before planning."""
    return {
        "asset": describe(asset),
        "available": ["film", "umbra", "signal"]
        + [p.name for p in ASSETS.glob("*.glb")],
        "frames": []
        if asset == "film"
        else [168, 144, 216, 192]
        if asset == "signal"
        else [72, 48, 96, 72],
        "fps": 24,
    }


@mcp.tool()
def generate_shot(
    brief: str,
    asset: str = "film",
    quality: str = "board",
    seconds: int = 180,
    style: PlanStyle | None = None,
) -> dict:
    """Direct a film with local Qwen4. Default film supports 6-300 seconds. Set asset=signal for a cinematic observatory short, umbra for the lens. Include visual instructions for each shot. quality: board, preview, project or final. Returns job ID."""
    if asset == "umbra" and (
        "observatory" in brief.lower() or "radio telescope" in brief.lower()
    ):
        raise ValueError(
            "The observatory requires asset=signal. Retry without substituting the lens."
        )
    return studio.start(
        "create",
        note=brief,
        asset=asset,
        quality=quality,
        origin="MCP",
        seconds=seconds,
        style=style,
    )


@mcp.tool()
def restyle_storyboard(take: str, style: Style) -> dict:
    """Rerender the current unlocked Story board in a different style. Keep its shots, timing and note without invoking Qwen4."""
    return studio.start(
        "restyle", base=take, style=style, quality="board", origin="MCP"
    )


@mcp.tool()
def revise_shot(take: str, shot: int, note: str, quality: str = "board") -> dict:
    """Revise one unlocked shot by its one-based number in the current take through local Qwen4."""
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
