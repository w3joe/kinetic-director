# Directing a film from references

## Try it on the workstation

1. Open **New film → Story → Art direction**. Enter a visual brief. For example, ask for waxy skin, narrow silhouettes, glazed pottery and a camera that barely moves. Add the story in the creative brief.
2. Use **Add image** or **Local library**. **Suggest research topics** runs locally. Read the suggestions before choosing a public topic. **Search Openverse** sends that topic to Openverse and retrieves study thumbnails. Keep personal details out of this field. A search stores the results locally.
3. Set the role, crop and weight of each study. Crop fields use fractions of the frame measured from the upper left. A weight of zero excludes a study from model input. Describe the features to borrow and exclude. A reference for the face can exclude the hair, costume and background.
4. Choose **Propose two directions** or **Set manually**. Proposals use local PPLX 27B for an evidence summary and local Qwen4 for structured direction. The first proposal becomes active. Mix settings, lock values and choose a second direction to keep the locked values. Use **Apply JSON** for individual outfits, object relationships or shot changes.
5. Plan the storyboard. To test variations on a developed Story, click **Style → Art direction → Test shots**. Kinetic renders up to three representative shots with the original cast and timing, favouring a wide view, a prop interaction and a close-up. The study leaves the active take unchanged. Use **Grey layout** for a neutral surface pass. Clear it for colour. **Restyle storyboard** saves a new take and respects shot approvals.
6. Render a draft to judge movement. Check the gaze, grip and continuity at each edit. Play it with sound. A good frame does not guarantee believable acting in motion.

The sample menu also accepts these self-contained plans. They have no dependency on the original studies.

- [Mail call, dawn](../examples/mail-day.json) and [Mail call, ink](../examples/mail-ink.json) use identical performances, camera instructions, props and dialogue. These are edited directions based on local proposals. The handoff covers three shots and twelve seconds.
- [Porcelain](../examples/porcelain.json) uses four separately addressable bowls supported by one table. The second camera targets a specific bowl.

With the [workstation installation](portable.md) and speech kit ready, a local example can be staged from the repository.

```sh
.venv/bin/python studio.py stage examples/mail-day.json --quality board
.venv/bin/python studio.py status
```

Wait for the board to complete before starting another job. To render a draft of the current story use `.venv/bin/python studio.py render --quality draft`. The source JSON and the production file can both be loaded through Review.

## Portable Computer

Use `visual_research_topics` to suggest descriptive queries and `find_visual_studies` for local retrieval. Explicit online mode searches the separate public topic. Inspect `visual_controls`, then use `design_visuals` with a brief and optional reference records. Pass a selected direction to `write_story`, `plan_storyboard` or `apply_visuals`. Use `inspect_production` after completion to review the decisions and measurements.

The text endpoint receives a description, the role and exclusions, and numerical features from the selected crop. Those include palette, light balance, brightness, contrast and edges. CLIP runs on the CPU for semantic search when the vision kit is present. Without the kit the library falls back to title search. Neither CLIP similarity nor pixel statistics measure artistic quality. The local text endpoint cannot inspect an uploaded photograph itself.

## Project data

The [manifest](../art-controls.json) defines control groups, accepted intervals and defaults. A version 1 direction is embedded in the version 3 production file. Older takes without a direction retain their existing appearance path. A direction selects the physically shaded backend and mixes surface, silhouette and lighting parameters independently.

```json
{
  "version": 1,
  "title": "Glazed dawn",
  "brief": "Amber highlights on cool porcelain",
  "values": {"graphic": 0.32, "roughness": 0.24, "aperture": 3.5},
  "locks": ["roughness"],
  "palette": ["#ffe3bd", "#ffbb70", "#38546c", "#577945"],
  "progression": ["#223647", "#38546c", "#a17d62"],
  "chapters": {"Morning": {"values": {"warmth": 0.28}}},
  "shots": {"2": {"values": {"aperture": 2.8}}},
  "objects": [
    {"uid": "countertop", "asset": "desk", "relation": "under_window"},
    {"uid": "dish", "asset": "bowl", "relation": "on", "target": "countertop", "count": 4}
  ],
  "changes": {"3": {"dish-2": "removed"}}
}
```

- Locked film controls win. Otherwise shot overrides take precedence over chapter, identity, film and manifest defaults. Explicit camera overrides win for unlocked camera fields. Chapter keys match the saved headings. Shots start at one. Palette slots are key light, rim, environment shadow and foliage. The optional colour progression interpolates the shadow across the cut.
- The two principal human roles accept a cut, cap, pack, pattern strength and individual shape controls. The human adapter includes a procedural head with animated shape keys, eyelids, pupil tracking, swept curves, joint-weighted sleeves and a bone rig. Background walkers use shared geometry. Unsupported anatomy gets a warning and a human proxy. Facial and body motion remain approximate.
- Declare supports before children. Each repeated object has a stable ID, followed by numbered suffixes starting at 2. Use an ID in a prop insert beat to focus the camera. Keep the walk and camera lane clear. The solver checks bounding boxes and known mounting heights. Unknown assets use marked stand-ins. State changes persist on the same set. Hand props use a separate grip and transfer system.
- [Reviewed local GLBs](world.md) retain their source, licence, size and digest. A catalogue record also accepts credit and version. Research images stay in the local study library. They never become production meshes or executable code. A missing study leaves approved values intact with a warning. Keep the study library private if it contains personal material.
- Drafts with custom direction use 896 × 504 at 24 fps. The master contains the editable shot scenes. Once metered, each moving shot opens in a separate Blender process with automatic script execution disabled. Completed PNGs are reused on retry. Per-shot cache records include seconds per newly rendered frame and peak process RSS in KiB. This measures host process memory, excluding a separate GPU allocation measurement.
- The review JSON contains screen positions and grip distances for three sample times, region measurements from board frames, exposure checks and large luminance jumps. Occlusion checks are sampled. Hands may still intersect props. Confirm the result visually before a long render.

## Limits of the current build

The GB10 CUDA test with Blender 5.3 lost visible geometry with subsurface scattering enabled. This adapter uses diffuse and specular response with controlled lighting. Speech uses Rhubarb when present or estimated phoneme timings with local Kokoro and amplitude. These tests used the estimated timing path. Environment construction uses procedural modules, stable set layouts and a bounded asset catalogue. Fine facial capture, arbitrary new character topology, unrestricted floor plans and image-to-3D generation still require additional tools or assets. The two demo films are original stylised studies.
