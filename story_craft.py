"""Story direction shared by the planner, editor, CLI and Portable tools.

The prose treatment is independent of the stage. See docs/story-craft.md for
the research, design choices and limits of these instructions.
"""

LOOKS = ("original", "natural", "noir", "neon", "paper")

STORY = """
Write for the requested audience, running time and format. The brief takes
precedence. Preserve supplied names, dialogue, relationships, setting, order
and ending unless the user asks to change them. Respect exclusions literally.
Keep empty settings empty. Do not add bystanders, animals or decorative
subjects when a brief requests isolation. For an open idea, invent a
specific world and distinctive subjects. Do not recycle a sample narrative.
Find the experience the viewer came for. It might be delight, recognition,
wonder, unease, discovery or another feeling. Give us something concrete to
care about early. Show a want, question or pattern through behavior. Let an
action, obstacle or discovery change what can happen next. Let the last image
reward attention to an earlier detail. A trailer can leave its central question
open. Respect quiet, abstract, documentary, nonlinear and non-narrative briefs.
No compulsory conflict, twist, protagonist, act count, genre or aesthetic.
Write 'story' in 45 to 90 words, less for a very short brief. Use vivid
continuous prose with a beginning and an intended ending,
not advice or a shot list. Finish every sentence. Scale its scope to the duration.
Keep EACH other direction to a SINGLE sentence of at most 18 words.
For 'cast' list up to two central human figures, first lead then partner,
using their identifiers and designs from the story, height in metres. Give
each a distinct voice (af/bf feminine, am/bm masculine) for consistent casting.
Use an empty list when there are no humans. Never invent people to fill it. 'throughline' says
what draws the audience on and what changes. 'continuity' names concrete
features, positions or motifs that must stay recognizable. 'visual' describes
the art direction, how light behaves, materials and camera language.
'sound' describes the changing soundscape, including useful pauses.
For realism match anatomy, scale, surface response, motion and lighting.
Stylization may depart deliberately from physics. Keep its rules consistent.
Check that each chapter follows from the preceding one before responding.
"""

COVERAGE = """
Translate the treatment into distinct, filmable moments. Preserve its actual
cast and locations in beat, even if the available stage is limited. Each beat
shows something the audience can observe. Give the eye one clear destination.
Use framing and negative space to guide attention. Change camera or lens for a
reason. Keep eyelines, direction of travel, scale, time and light sources
consistent until motivated to change. A returning composition is useful when
its meaning changes. Respect the requested rhythm. Allow anticipation, weight,
contact, follow-through and reaction time where appropriate. On a face, direct
a specific glance or hesitation before the body reacts. Use the available
seconds for one readable change. Check subject, motion and light against beat.
'placement' is the subject's screen position. Leave room ahead of movement.
'timing' controls how the action and camera progress (even, early or late).
'sound' selects the mix for this shot (score, ambience or silence).
'stand_in' is an empty string for faithful coverage. If the available models,
sets or actions cannot depict a detail, name ONLY missing details in at most 10 words.
Do not claim these details are visible in the preview. Never rewrite the story to fit a prop.
"""

TOOLS = """
Stage limits apply only to preview controls. All five preview looks are supported:
paper (paper cut), natural (natural light), neon, noir, original (painted facets).
The chosen look is applied automatically. Never list the installed look as a
missing detail in stand_in. Use ship for a sailboat at the
coast or a spacecraft elsewhere. A coastal beacon is a lighthouse. Use none
for an empty scene or a setting insert. Fixed buildings and trees stay put.
Pulse is for a drone or beacon. Imported GLBs are rigid objects. Use studio for interiors. For set_design give a stable specific place name,
then furnishings, weather and concrete details. Repeat the name for returning sets.
Interior walls, windows, shelves, worktables, chairs, plants, clocks, lamps, counters,
beds, benches, rails, luggage and street details are available. Use none for a room
insert. In beat describe expressions, movements and prop changes in visible terms.
Select emotion for the performing actor. For a spoken line give the actual words
only in dialogue and identify speaker. Allow at most two words per second.
Always use empty dialogue for silent, wordless, no-dialogue or non-verbal scenes.
Use speech sparingly only when it serves the brief. The voice track supports English.
Where available use lead or partner for the corresponding human figure and
pair for both together. With pair, performer identifies WHO acts. Keep
the other figure watching unless both act in unison. Use idle for
stationary gestures, travel only when someone actually walks across the set.
Keep screen direction stable unless a reversal is deliberate. The rig supports expressions, walking, turning, reaching, nodding and lip movement.
Detailed finger gestures, touch and complex choreography can require edits.
Choose the closest visible gesture for every human action. Reach includes
extending a hand, offering or pointing. Nod is a head dip. Turn follows a
gaze shift. Combine gestures with walking if needed. Rest means no gesture.
For unrepresentable acting use the closest gesture and list missing details.
For empty frames and nonhuman subjects select gesture rest. Only specified subjects appear.
Use a supplied matching GLB when available. When nothing matches, prefer an
honest establishing image over casting an unrelated subject.
"""

LOOK_GUIDE = """
Choose the closest preview look for this brief. Natural uses physically lit
surfaces and shadows, original uses painted facets, paper uses cut layers,
noir uses monochrome and neon uses saturated edge light. The freeform visual
direction can describe any aesthetic. Keep storytelling independent of these
preview options. Choose hex colors for the accent rim, main key and sky backdrop.
"""


def export_text(take):
    """Keep the original treatment distinct from the current editable shots."""
    treatment = take["treatment"]
    lines = [treatment["title"] or "Untitled", "", treatment["story"]]
    for key in ("throughline", "continuity", "visual", "sound"):
        lines.extend(["", key.upper(), treatment[key]])
    lines.extend(["", f"CURRENT BOARD  /  {take['style'].upper()}"])
    at = 0
    for i, shot in enumerate(take["shots"], 1):
        lines.extend(
            [
                "",
                f"{i:02}    {at // 60:02}:{at % 60:02}    {shot['chapter']}",
                shot["beat"],
            ]
        )
        if shot.get("stand_in"):
            lines.append("Preview limitation — " + shot["stand_in"])
        at += shot["seconds"]
    from research import bibliography

    return "\n".join(lines) + "\n" + bibliography(take.get("research"))
