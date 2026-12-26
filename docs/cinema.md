# Camera, light and frame review

A Story treatment can describe its own visual language. Kinetic combines the director’s brief, the treatment’s visual direction and the individual shot beat. The shot planner owns lens, movement, framing, time of day, palette and placement. The local camera pass translates familiar English cues into independent settings. It retains the shot length and the cast’s positions.

For example, try **Natural light** with this brief.

> A quiet reunion at a station in blue hour. Low-key, soft light. Begin on an empty platform, then rack focus between the two travellers. Close on the clock. [hdri:courtyard]

Check the board before rendering. The mapping recognises a limited vocabulary and may misread narrative text as a technical cue. Make an explicit adjustment on a shot when a direction matters.

## Adjust a shot

Use `camera_overrides` in a Story shot for precise control. Supply only fields you want to change. For example, this sets an intimate view with manual exposure.

```json
{
  "camera_overrides": {
    "focus": "follow",
    "aperture": 2.8,
    "viewpoint": "low",
    "exposure": -0.35,
    "auto": false
  }
}
```

| Control | Range or choices | Effect |
| --- | --- | --- |
| `focus` | `deep`, `follow`, `rack` | Disable lens blur, track the active performer or move from a second depth to the action. |
| `aperture` | 1.4–22 | F-number. Smaller values narrow the depth of field. |
| `viewpoint` | `eye`, `low`, `high` | Keep the planned view or tilt toward the action from below or above. |
| `handheld` | 0–1 | Add a small repeatable drift to the camera path. |
| `shutter` | 0–270 | Shutter angle in degrees. Zero disables motion blur. |
| `exposure` | −2 to +2 | Stops relative to the selected look. |
| `auto` | true or false | Permit one exposure correction per shot. |
| `softness` | 0.1–1 | Size of the window key and spread of the sun in Natural light. |
| `fill` | 0.05–1 | Relative bounce fill in Natural light. |
| `warmth`, `contrast` | −1 to +1 | Colour and midtone curves. |
| `saturation` | 0–1.5 | From monochrome to increased colour intensity. |

In a two-shot the performer controls the destination of the focus pull. If both faces are the same distance from the camera the pull may be invisible. Titles use deep focus so the caption near the lens stays sharp. Shots with human figures disable motion blur to avoid a missing-rig issue observed in the GB10 CUDA renderer. A prop insert uses a medium or close shot with subject `none` and a named item in the beat. The camera aims at its mesh bounds. See [Set design](world.md).

The Natural light rig dims the global light indoors, adds window, fill and contour lights around the performance area and diffuses bright highlights. Other looks keep their painted shading. Each Blender scene has an editable compositor group. The 512-pixel animatic skips motion blur and glow, limits indirect lighting to one bounce and uses fast denoising. Review depth of field, shadows, fine texture and movement again in a full preview.

## Optional environment light

For Natural light, put one directive such as `[hdri:forest]` in the original brief. Available names in the tested Blender 5.3 distribution are `city`, `courtyard`, `forest`, `interior`, `night`, `studio`, `sunrise` and `sunset`. These are Greg Zaal’s CC0 Poly Haven maps supplied with Blender. See the installed `datafiles/studiolights/world/license.txt`. Kinetic checks the file’s digest, uses it for lighting and reflections, retains the art-directed sky for the camera and packs the image into the project. The directive is optional and requires no cloud service.

For a custom equirectangular map, add an approved file to `assets/world/lighting/`. File stems accept letters, digits, hyphens and underscores up to 64 characters. The file must be at most 128 MiB, use a lowercase `.hdr` or `.exr` extension and have a neighbouring metadata file. For `atrium.exr`, create `atrium.exr.json` and supply your own provenance and SHA-256 digest.

```json
{
  "source": "Creator and source of this map",
  "license": "Rights and attribution terms",
  "sha256": "Replace with the lowercase SHA-256 digest of atrium.exr"
}
```

Use `[hdri:atrium.exr]` in the brief. The original file and metadata stay local. Check that your licence permits packing the image before sharing the Blender project. If Blender supplies a different edition of a built-in map, check its provenance and use the custom file process.

## Reading the inspection

The render folder contains `review.json`. Each shot has separate issues and applied corrections.

1. During staging, the camera checks face markers across its path and can move back once to preserve eyelines. Arrivals and departures can deliberately cross the picture edge. A line-of-sight check samples the beginning, middle and end. For obstructed prop inserts, the camera tries up to five alternate views before reporting an issue.
2. Blender renders the requested board frame first. It meters the active image inside the letterbox. It can add at most one stop for deep shadows or remove three quarters of a stop for widespread clipped highlights. It re-renders the frame once and keeps the same setting throughout the shot. Manual exposure disables this correction.
3. The report records the fifth, fiftieth and ninety-fifth luminance percentiles, near-white and near-black fractions, contrast and horizontal edge energy. It checks the first and last sampled frames of a moving shot, compares adjacent board frames and includes the planner’s stand-in notes. A project-only pass does no new rendering and can reuse an existing cached inspection.

These measurements flag likely problems. Deliberately dark scenes, empty skies or repeated compositions can trigger warnings. Review the actual frames for expressive acting, subtle collisions, missing details or narrative accuracy.
