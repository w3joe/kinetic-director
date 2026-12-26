"""Portable Computer entry point. stdout is reserved for MCP."""

from typing import Literal

from mcp.server.fastmcp import FastMCP

import art
import research
import studio
import visual_refs
from director import ASSETS, HOME
from director import inspect_asset as describe

Style = Literal["original", "natural", "noir", "neon", "paper"]
PlanStyle = Literal["auto", "original", "natural", "noir", "neon", "paper"]

mcp = FastMCP(
    "Kinetic",
    instructions="""Default to Story mode. For custom art direction, use find_visual_studies with a separate public topic only if online research was requested. Otherwise search the local image library. Use design_visuals to turn selected study keys, roles, crop rectangles and notes into directions. Supply a chosen direction to plan_storyboard or apply_visuals. Inspect substitutions. Never send the story or uploaded image to search. When asked to research a story or find inspiration online, act as its development producer. Never share the project or script as a search query. Use a separate public topic. With approval, use Perplexity Search or Deep Research and compare credible references. Distinguish evidence from fiction. Save concise paraphrases, links and three original pitches with save_research. If using public indexes and the local model, call research_story with the public topic instead. Show the three ideas and their citations, then pass research_id and the selected one-based idea to write_story or plan_storyboard. Preserve the chosen direction in revisions. Without a request for online research keep writing offline. When asked only for a story or treatment, use write_story. Keep the user's format, audience, cast and setting. Allow Kinetic to select the preview style unless one is requested. Flag stand-ins in validate_cut before rendering. Use plan_storyboard with the user's idea and target seconds. For a new look on the current film, use restyle_storyboard after confirming all shots are unlocked. Kinetic plans chapters and shots using local Qwen4. Check job_status and validate_cut, then let the user review the storyboard. Only render or lock shots when requested. Use generate_shot with asset signal for the special radio observatory film or umbra for a lens commercial. Never substitute a different asset. Never claim a render is complete before job_status reports complete.""",
)


@mcp.tool()
def find_visual_studies(query: str = "", online: bool = False) -> list:
    """Rank local studies, or explicitly search Openverse using only a public topic."""
    return visual_refs.search(query) if online else visual_refs.library(query)


@mcp.tool()
def visual_research_topics(brief: str, story: str = "") -> dict:
    """Extract private visual research suggestions locally and review before searching online."""
    return art.subjects(brief, story)


@mcp.tool()
def visual_controls() -> dict:
    """Discover renderer controls with groups, ranges and neutral values."""
    return art.MANIFEST


@mcp.tool()
def design_visuals(
    brief: str, references: list[dict] | None = None, story: str = "", count: int = 2
) -> dict:
    """Use local PPLX and Qwen4. Each reference takes key, role, note, exclude, weight and normalised crop [x,y,width,height]."""
    return art.propose(brief, references, story, count)


@mcp.tool()
def apply_visuals(take: str, direction: dict) -> dict:
    """Apply a custom direction to the current Story and render a new board."""
    return studio.start(
        "restyle",
        base=take,
        style="natural",
        direction=direction,
        quality="board",
        origin="MCP",
    )


@mcp.tool()
def research_story(topic: str) -> dict:
    """Explicit online lookup. Send only a user-approved public topic to Wikipedia and OpenAlex. Local PPLX 27B returns three cited film ideas and a research_id."""
    return research.research_story(topic)


@mcp.tool()
def save_research(
    topic: str, sources: list[research.Source], ideas: list[research.Pitch]
) -> dict:
    """Save cited findings already gathered by Portable with three original story ideas. Source numbers begin at 1. No web calls. Give the user the research_id."""
    return research.save(
        topic, [s.model_dump() for s in sources], [p.model_dump() for p in ideas]
    )


@mcp.tool()
def read_research(research_id: str) -> dict:
    """Read saved sources and ideas from the local development archive."""
    return research.get(research_id)


@mcp.tool()
def write_story(
    brief: str,
    seconds: int = 180,
    style: PlanStyle = "auto",
    research_id: str | None = None,
    idea: int | None = None,
    direction: dict | None = None,
) -> dict:
    """Write a new treatment, continuity notes and chapter outline without changing the active take or rendering."""
    from film import develop

    return develop(
        brief,
        seconds,
        style,
        packet=research.select(research_id, idea),
        **({"direction": art.validate(direction)} if direction else {}),
    )


@mcp.tool()
def plan_storyboard(
    brief: str,
    seconds: int = 180,
    style: PlanStyle = "auto",
    draft: str | None = None,
    direction: dict | None = None,
    research_id: str | None = None,
    idea: int | None = None,
) -> dict:
    """Plan a story and render one still per shot. Pass approved story prose in draft to preserve its exact text. Use 6–300 seconds, 180 for three minutes. Returns a job ID. Wait for approval before rendering a movie."""
    return studio.start(
        "create",
        note=brief,
        asset="film",
        draft=draft,
        direction=direction,
        research_id=research_id,
        idea=idea,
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
    """Direct a film with local Qwen4. Default film supports 6-300 seconds. Set asset=signal for a cinematic observatory short, umbra for the lens. Include visual instructions for each shot. quality: board, animatic (6 sampled poses/s), draft (24 fps at 288p), preview, project or final. Returns job ID."""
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
def stage_production(document: dict) -> dict:
    """Load a user-approved production JSON with brief, treatment, style and shots into a new board. This rebuilds local sets and rigs."""
    return studio.start("stage", controls=document, origin="MCP")


@mcp.tool()
def edit_production(take: str, controls: dict) -> dict:
    """Apply an order list of one-based shot numbers, or replace cast designs using a cast list with unchanged names. Requires an unlocked story."""
    return studio.start("edit", base=take, controls=controls, origin="MCP")


@mcp.tool()
def direct_shot(take: str, shot: int, controls: dict) -> dict:
    """Apply exact validated controls, e.g. set_design, camera_overrides, emotion, speaker, dialogue, sound or capture. Preserve other shots."""
    return studio.start(
        "revise",
        note="Portable controls",
        base=take,
        shot=shot,
        controls=controls,
        quality="board",
        origin="MCP",
    )


@mcp.tool()
def inspect_production(job_id: str) -> dict:
    """Read the production bible, actual shot inspection findings and corrections from a completed render."""
    from render import read

    if studio.status(job_id)["state"] != "complete":
        raise ValueError("Wait for a completed job")
    folder = HOME / "outputs" / job_id
    return {
        "production": read(folder / "production.json"),
        "inspection": read(folder / "review.json"),
    }


@mcp.tool()
def find_props(query: str) -> list:
    """Search the local set dressing catalogue by name or subject before directing a scene."""
    from world import search

    return search(query)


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
