# Kinetic

Give Kinetic a premise and a running time. It plans a storyboard, renders a still for every shot and lets you direct changes before making the film. The cameras, sets, lights, animation and master edit stay editable in Blender on a single GB10.

[The Last Beacon · 3 min](docs/media/The-Last-Beacon.mp4) · [Storyboard PDF](docs/media/Beacon-Storyboard.pdf) · [Last Signal · 30s](docs/media/Last-Signal-1080p.mp4) · [First Light · 12s](docs/media/First-Light-1080p.mp4) · [One-page brief](docs/Kinetic.pdf) · [Setup](docs/portable.md)

## Art direction from references

Open **New film → Story → Art direction** for a visual brief, local studies and optional public reference search. Compare two proposals or edit individual parameters across characters, materials, props, lighting and camera. [Guide and project format](docs/art-direction.md) · [Dawn study](examples/mail-day.json) · [Ink study](examples/mail-ink.json) · [Four bowls](examples/porcelain.json)

## Research and direct a film

[Research in Portable Computer](docs/development.md) · [Worlds and props](docs/world.md) · [Acting and capture](docs/cast.md) · [Cameras and inspection](docs/cinema.md)

Ask local PPLX 27B in Perplexity Portable Computer to research a public topic, save the sources and propose three original story ideas. Choose one. Local Qwen4 develops the story and shot descriptions, and Blender builds editable sets, rigs and cameras. The film retains the selected pitch, sources and shot plan. Online discovery is optional. The private creative brief stays separate from the public search topic.

### Three films made on the GB10

[The Reckoning Hour · 3 min](docs/media/The-Reckoning-Hour.mp4) · [Terminus · 1 min](docs/media/Terminus.mp4) · [Halo · 30 s](docs/media/Halo.mp4)

![A watchmaker follows a reversing clock, two performers conduct each other and a copper speaker turns in a studio](docs/media/Productions.jpg)

These are 512 × 288 drafts at 24 rendered frames per second. Each began with [a local Qwen4 prompt](scripts/showcase.py). The [edited shot plans](examples) include manual staging, dialogue, casting and camera changes. The examples demonstrate the renderer independently of web research. The speaker is an original [procedural GLB](scripts/build_showcase_asset.py). Choose **New film → Story → Open a production or example** to rebuild a board. Install the speech kit before opening Terminus.

## Start with a story

**New film → Story → Write story** turns a seed into editable prose. Leave the brief empty to let Kinetic invent a premise. Use **Plan storyboard** directly when you already have a brief. Custom directions use continuous controls. The legacy preview menu retains Auto and the five earlier looks for compatibility.

Kinetic writes the story before considering the available 3D models. The storyboard includes the original treatment, continuity notes and intended sound and visuals. Inspect the limitations under each shot, change the staging, or download the story and current shot list. See [the research and directing guidelines](docs/story-craft.md).

## The Last Beacon

![A golden light crosses the drowned city, the mountains and forest to reach the coast at dawn](docs/media/Beacon.jpg)

A courier drone has one light left. A ship is drifting toward the rocks. Can the courier reach the lighthouse by dawn?

This run started with a paragraph in Perplexity Portable Computer. Local PPLX 27B called Kinetic’s `plan_storyboard` tool. Qwen4 planned six chapters and 24 shots in 94 seconds. With the score, Blender stills and PDF, the board took 126 seconds from the tool call. After reviewing it we rendered the same take from the CLI at 768 × 432. Its 4,320 frames run exactly three minutes at 24 fps. The bundled sample uses a separate hand-directed interpretation of the same premise for repeatable testing.

### Five styles, one shot plan

[Watch the 40-second style reel](docs/media/Styles.mp4). Each eight-second section repeats four shots from the same plan at a faster pace.

![The same city, mountain, sailboat and lighthouse shots in Original, Natural light, Noir, Neon and Paper cut](docs/media/Styles.jpg)

Pick a look under **New film → Story → Visual style**. For a saved Story take, unlock its shots, click **Style** and choose **Restyle storyboard**. Kinetic renders a new board from the same shot data without calling the model again. The previous take remains available under **Compare**. Preview and master exports inherit the style.

- **Original** keeps the faceted shapes and painted lighting.
- **Natural light** uses Cycles shadows, reflective water, smoother surfaces, an animated practical light, indirect bounce, selective depth of field, denoising and AgX. The sky remains procedural. The built-in models are stylized, and eight-sample previews may show grain. Masters use 24 samples.
- **Noir** uses a contrasty monochrome palette and a grainy sky.
- **Neon** uses saturated cyan and magenta, bright edges and a striped sun.
- **Paper cut** uses a limited palette, a textured sky and layered shapes.

The presets style the built-in sets, blocking figures and props. Imported GLBs retain their own materials. Product and Observatory have separate lighting rigs.

### Direct your own story

![The six-chapter storyboard in the review app with the shot inspector and approval controls](docs/media/story-editor.png)

1. Choose **New film → Story**. Story is the default, set to 180 seconds. Choose 6–300 seconds and add an idea, a script excerpt or an audience and mood. For a particular shot count, include a numeral such as “12 shots” in the brief. Kinetic supports up to 40 shots, each 2–15 seconds long.
2. Choose **Plan storyboard**, or use the [local Portable prompt](docs/portable.md#direct-and-verify-a-take) for the full orchestrated workflow. Review the shot timings, camera choices and pictures by chapter. Export a PDF for feedback.
3. Lock approved shots. Click any unlocked shot and give a direction, or adjust the controls in the inspector. Use the duration slider to change the running time. Natural-language Story revisions preserve the shot’s duration.
4. Select **Approve & render**, then **Start render**. Switch to **Playback** to watch the cut with stereo sound. Use **Render master** for 1080p or export the editable Blender project.

Story makes stylised 3D films with seven base environments, procedural rooms and outdoor sets, a searchable prop catalogue and up to two rigged actors. Name a trusted embedded GLB in the brief to cast an object. The planner can write more than the stage can depict. Check actual frames for missing details, approximate hand contacts and simplified acting. Speech gestures follow volume rather than individual phonemes. Photorealistic humans and arbitrary architecture remain outside the built-in renderer.

## Last Signal

![A remote radio telescope under the moon, a pulsing console, the moving dish and a reply in the sky](docs/media/Last-Signal.jpg)

Five pulses interrupt the quiet at a mountain observatory. The dish turns, and something in the sky repeats the pattern. The instrument panel, equipment, mountains and sky are built in Blender. An original stereo score follows the camera cuts and the radio pulses.

[Watch the smaller preview](docs/media/Last-Signal.mp4). We submitted this film in the Perplexity desktop app on the GB10. Portable used the downloaded PPLX 27B weights via a [local vLLM endpoint](docs/portable.md#smaller-pplx-memory-footprint-on-gb10). It called Kinetic over MCP. Qwen4 produced the four shot descriptions and controls in 11.89 seconds. The preview job took 45.16 seconds from tool call to encoded video. We then used the CLI to export that same take at 1080p. The timings exclude model startup and Portable’s planning time.

Choose **New film → Observatory** or give Portable this direction.

> Use only the local Kinetic MCP tools. Call generate_shot with asset signal and quality preview. Direct LAST SIGNAL, a 30-second short film. A moonlit observatory for 7 seconds, amber radio pulses for 6 seconds, dish turns for 9 seconds, sky answers with title LAST SIGNAL for 8 seconds.

Each scene lasts 3–12 whole seconds. Change the pacing, lens, camera movement, colors, lighting and closing title. Try extending the console scene to eight seconds and turning the signal ice blue. The rest of the timeline shifts to follow it. The comparison player aligns each scene to its counterpart.

![Review the moving dish and adjust its timing and light in the shot inspector](docs/media/short-editor.png)

## First Light

[Original preview](docs/media/First-Light.mp4) · [Revised preview](docs/media/Revised.mp4)

![Four frames from the First Light commercial showing the eclipse, lens rim, separated optics and final title](docs/media/board.jpg)

**First Light** opens on a solar eclipse. A match cut turns the glowing circle into the front rim of UMBRA 50, a fictional cinema lens. The camera moves around the lens as the optics separate and settle back into place. A focus pull and animated title close the film.

The 1080p film uses the initial lighting pass and final focus pull. The two smaller previews above use a separate lighting pass for the controlled revision test. All three have stereo audio.

Try this last-minute client note.

> Keep the opening and final shot. Let the glass hang in the air half a second longer, and give the edges an ice-blue light.

Lock shots 1, 2 and 4. At 24 fps the extra half second adds 12 frames to the hold within shot 3. Compare both takes at the same playhead, then open the camera curves and moving parts in Blender. The full cut still runs 288 frames.

## How it works

1. **Perplexity Portable Computer** runs the local PPLX 27B orchestrator. It can inspect the asset, plan shots, call Kinetic through MCP, check jobs, lock approved shots and request revisions.
2. **Qwen4-35B-A3B** runs in a separate local inference process. It translates each brief into typed lighting, camera, motion and title controls. Kinetic validates those values. Model output is data and never executes as Python.
3. **Blender** builds the sets, lens, cameras, materials, geometry and animation from those controls. Each project contains one editable scene per shot and a master cut in the Video Sequencer. FFmpeg encodes the rendered frames.
4. **The review app** shows storyboards, playback, the shot inspector and synchronized take comparison. The app, CLI and MCP server share the same project history.

## Run the demo

The target workstation is a Dell Pro Precision GB10 with 128 GB of unified memory running Linux ARM64. The [workstation setup guide](docs/portable.md) covers Blender 5.3, FFmpeg with libx264, Python 3.11+ with uv, Node.js 22.12+ with npm, Qwen4 and Portable Computer.

From the repository root, run `./review-local` for first-time setup and launch. To install the locked dependencies and build the review app manually, run these commands.

```bash
uv sync --frozen
npm --prefix web ci
npm --prefix web run build
# Optional local voice, sound design and CLIP inspection kits
./scripts/setup-speech
./scripts/setup-vision
.venv/bin/python review.py
```

Open [the screening room](http://127.0.0.1:7480) on the workstation. **Sample storyboard** creates a storyboard using built-in controls. This checks Blender independently of either language model.

For the full product demo, [connect Portable Computer](docs/portable.md#connect-portable-computer), select PPLX 27B locally (the Custom endpoint on our shared workstation), and direct the film in its composer. The review app updates when a job finishes.

> Use Kinetic to inspect umbra. Use asset umbra. Plan four shots with a warm eclipse, a match cut to the front rim, a 24-frame hold on the separated optics, and a final focus pull. Generate a storyboard. Check job status, then validate the cut and tell me where to find it.

Approve the storyboard and ask Portable to render the preview. Once complete, ask it to lock shots 1, 2 and 4 and apply the client note above to shot 3. Choose **Compare** in the review app. For an editable copy, choose **Export → Blender project** and select a numbered shot from Blender's scene menu.

## What changed in the demo

![Compare view with the original amber lighting on the left and the new blue rim on the right](docs/media/compare.png)

We tested the supplied previews on a Dell Pro Precision GB10. The local Qwen4 worker translated the note into a 36-frame hold and an ice-blue rim. The first cut came from the development CLI and the revision was submitted over the MCP protocol. We checked the source PNGs with SHA-256 after both renders.

| Shot | Frames | Result |
| --- | --- | --- |
| First light | 1–72 | 72 identical |
| Match cut | 73–120 | 48 identical |
| Assembly | 121–216 | 96 changed |
| Hero | 217–288 | 72 identical |

These counts refer to the lossless frames before video compression. To verify your own pair of previews, run `.venv/bin/python scripts/verify_revision.py studio/outputs/ORIGINAL_JOB_ID studio/outputs/REVISION_JOB_ID --shot 3` with your two output directories. View the proof in the two films above. The review player starts muted. Enable sound to hear the synthesized score and lens clicks.

## CLI for development

Try an edited production without calling a language model.

```bash
.venv/bin/python studio.py stage examples/hours.json --quality board --wait
.venv/bin/python studio.py render --quality draft --wait
```


The CLI lets you exercise each stage independently of the Portable orchestrator. Run these commands in a second terminal, one at a time. The `create` and `revise` commands require the [local Qwen4 worker](docs/portable.md#start-the-qwen4-worker). The `sample` command uses a built-in preset.

```bash
.venv/bin/python studio.py write "A gentle comedy about a clumsy dance teacher." --seconds 30
.venv/bin/python studio.py create "A wordless encounter in a forest. Use 2 shots." --draft "A stranger waves. The gardener nods back and makes room on the path." --seconds 12 --style auto --wait
.venv/bin/python studio.py sample --seconds 180 --style paper --wait
.venv/bin/python studio.py restyle --style natural --wait
.venv/bin/python studio.py create "TIDE LINE. A sailboat leaves the coast, crosses a storm and finds a lighthouse at night. Use 6 shots." --seconds 45 --wait
.venv/bin/python studio.py render --quality preview --wait
.venv/bin/python studio.py sample --asset signal --quality board --wait
.venv/bin/python studio.py create "A 30-second short film about a signal from the moon. Blue-black sky and amber instruments." --asset signal --quality preview --wait
.venv/bin/python studio.py sample --asset umbra --quality board --wait
.venv/bin/python studio.py create "Warm eclipse, graphite lens, hold the glass apart for 24 frames, finish with a focus pull." --asset umbra --quality preview --wait
.venv/bin/python studio.py lock "1 2 4"
.venv/bin/python studio.py revise "Increase the hold from 24 to 36 frames and change only the rim to ice blue." --shot 3 --wait
.venv/bin/python studio.py check
.venv/bin/python studio.py render --quality final --wait
```

Check that `changed` is `[3]`, then inspect the hold and rim values for the third shot. With a complete preview cached at the same settings, 192 frames from the other shots can be reused. The 1080p master uses a separate cache. Omit `--wait` to submit a background job and use `studio.py status` to check it. Run `.venv/bin/python studio.py lock ""` to clear all locks before starting a different film.

## What you get

Each successful job writes to `studio/outputs/<job-id>/`. The job ID identifies an export. The take ID identifies the creative decisions that export uses. Rendering the same take again creates a new export.

| Quality | Files |
| --- | --- |
| `project` | Editable `First-Light.blend`, shot decisions and validation data |
| `board` | Project, a still per shot, `board.jpg` and, in Story mode, `storyboard.pdf` |
| `animatic` | Story timing check at 512 × 288 with six poses per second, each held for four frames |
| `draft` | Story draft at 512 × 288 with all 24 frames per second |
| `preview` | Board, 768 × 432 PNG sequence and `First-Light.mp4` |
| `final` | Board, 1920 × 1080 PNG sequence and `First-Light.mp4` |

Movie exports run at 24 fps. Each job includes a separate stereo WAV. Blender builds with Audaspace also embed the soundtrack. The GB10 generated the original lens renders in Blender 5.1. We used an ARM64 Blender 5.3 build with Audaspace for all packed projects and the short film. Our separate interactive 5.1 viewer cannot play audio and warns when opening newer files. The review app opens a copy in `studio/edits/` to protect the master. Use the MP4 or the review player for sound. The render cache uses hard links for output frames. Copy a frame before editing its pixels. Save manual Blender changes as a separate file because subsequent Kinetic revisions rebuild the scenes from saved controls.

## Bring your own product

Place a trusted, self-contained `.glb` directly in `assets/` and select it under **New film**, or add `--asset product.glb` to `create`. Embed all buffers and images. The importer checks for mesh nodes, normalizes scale and centers the product. Leave the source unchanged when revisiting a take.

The built-in lens has authored part groups and travel limits. Other products use a camera move in shot 3. Framing depends on the imported geometry, so inspect the board first. Product and Observatory use four authored shots. Use Story for variable-length films. Imported products do not automatically separate into parts.

## Data and development

The review app binds to loopback. Kinetic passes the brief, shot controls and asset metadata to the local Qwen4 endpoint. Blender reads the mesh from disk. Prompts, model decisions, logs and rendered media stay in the working directory by default. The repository ignores `studio/` and product files under `assets/`. Review files before sharing them, particularly output metadata which can contain local paths.

Setup requires network access for packages, model downloads and sign-in. Select Local in Portable and decline cloud escalation for a local run. The [setup guide](docs/portable.md#troubleshooting) covers connection checks and common errors.

Run the test suite with `.venv/bin/python -m pytest`. Story planning and scoring live in [film.py](film.py), scene construction in [film_scene.py](film_scene.py) and PDF export in [storyboard.py](storyboard.py). Observatory controls and audio live in [story.py](story.py) with geometry in [story_scene.py](story_scene.py). Product controls live in [director.py](director.py), scene construction in [blender_scene.py](blender_scene.py), jobs in [studio.py](studio.py), frame reuse in [render.py](render.py) and the MCP tools in [portable.py](portable.py).


## License

The demo code and original sample media are available under the [MIT license](LICENSE). Model weights, Blender, FFmpeg and other dependencies keep their own licenses.
