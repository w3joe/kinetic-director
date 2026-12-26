# Kinetic

Direct a 12-second product film in Blender, then change a single shot without losing the rest of the cut.

[Watch in 1080p](docs/media/First-Light-1080p.mp4) · [Original preview](docs/media/First-Light.mp4) · [Watch the revision](docs/media/Revised.mp4) · [One-page brief](docs/Kinetic.pdf) · [Setup](docs/portable.md)

![Four frames from the First Light commercial showing the eclipse, lens rim, separated optics and final title](docs/media/board.jpg)

**First Light** opens on a solar eclipse. A match cut turns the glowing circle into the front rim of UMBRA 50, a fictional cinema lens. The camera moves around the lens as the optics separate and settle back into place. A focus pull and animated title close the film.

The 1080p film uses the initial lighting pass and final focus pull. The two smaller previews below use a separate lighting pass for the controlled revision test. All three have stereo audio.

Try this last-minute client note.

> Keep the opening and final shot. Let the glass hang in the air half a second longer, and give the edges an ice-blue light.

Lock shots 1, 2 and 4. At 24 fps the extra half second adds 12 frames to the hold within shot 3. Compare both takes at the same playhead, then open the camera curves and moving parts in Blender. The full cut still runs 288 frames.

## How it works

1. **Perplexity Portable Computer** runs the local PPLX 27B orchestrator. It can inspect the asset, plan shots, call Kinetic through MCP, check jobs, lock approved shots and request revisions.
2. **Qwen4-35B-A3B** runs in a separate local inference process. It translates each brief into typed lighting, camera, motion and title controls. Kinetic validates those values. Model output is data and never executes as Python.
3. **Blender** builds the sets, lens, cameras, materials, geometry and animation from those controls. The project contains four editable scenes and a master cut in the Video Sequencer. FFmpeg encodes the rendered frames.
4. **The review app** shows storyboards, playback, the shot inspector and synchronized take comparison. The app, CLI and MCP server share the same project history.

## Run the demo

The target workstation is a Dell Pro Precision GB10 with 128 GB of unified memory running Linux ARM64. The [workstation setup guide](docs/portable.md) covers Blender 5.1, FFmpeg with libx264, Python 3.11+ with uv, Node.js 22.12+ with npm, Qwen4 and Portable Computer.

From the repository root, run `./review-local` for first-time setup and launch. To install the locked dependencies and build the review app manually, run these commands.

```bash
uv sync --frozen
npm --prefix web ci
npm --prefix web run build
.venv/bin/python review.py
```

Open [the screening room](http://127.0.0.1:7480) on the workstation. **Try sample** creates a storyboard using built-in controls. This checks Blender independently of either language model.

For the full demo, [connect Portable Computer](docs/portable.md#connect-portable-computer), select the local PPLX 27B model, and direct the film in its composer. The review app updates when a job finishes.

> Use Kinetic to inspect umbra. Plan four shots with a warm eclipse, a match cut to the front rim, a 24-frame hold on the separated optics, and a final focus pull. Generate a storyboard. Check job status, then validate the cut and tell me where to find it.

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

The CLI lets you exercise each stage independently of the Portable orchestrator. Run these commands in a second terminal, one at a time. The `create` and `revise` commands require the [local Qwen4 worker](docs/portable.md#start-the-qwen4-worker). The `sample` command uses a built-in preset.

```bash
.venv/bin/python studio.py sample --quality board --wait
.venv/bin/python studio.py create "Warm eclipse, graphite lens, hold the glass apart for 24 frames, finish with a focus pull." --quality preview --wait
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
| `board` | Project plus four stills and a `board.jpg` contact sheet |
| `preview` | Board, 768 × 432 PNG sequence and `First-Light.mp4` |
| `final` | Board, 1920 × 1080 PNG sequence and `First-Light.mp4` |

Both movie exports run at 24 fps. Each job includes a separate stereo WAV. Blender builds with Audaspace also embed the soundtrack. The GB10 community build used for this demo lacks Audaspace, so its Blender edit is silent. The MP4 contains the mix. The render cache uses hard links for output frames. Copy a frame before editing its pixels. Save manual Blender changes as a separate file because subsequent Kinetic revisions rebuild the scenes from saved controls.

## Bring your own product

Place a trusted, self-contained `.glb` directly in `assets/` and select it under **New film**, or add `--asset product.glb` to `create`. Embed all buffers and images. The importer checks for mesh nodes, normalizes scale and centers the product. Leave the source unchanged when revisiting a take.

The built-in lens has authored part groups and travel limits. Other products use a camera move in shot 3. Framing depends on the imported geometry, so inspect the board first. Kinetic uses a fixed four-shot structure. Arbitrary scene topology, automatic disassembly of novel products and audio mixing are outside this version.

## Data and development

The review app binds to loopback. Kinetic passes the brief, shot controls and asset metadata to the local Qwen4 endpoint. Blender reads the mesh from disk. Prompts, model decisions, logs and rendered media stay in the working directory by default. The repository ignores `studio/` and product files under `assets/`. Review files before sharing them, particularly output metadata which can contain local paths.

Setup requires network access for packages, model downloads and sign-in. Select Local in Portable and decline cloud escalation for a local run. The [setup guide](docs/portable.md#troubleshooting) covers connection checks and common errors.

Run the test suite with `.venv/bin/python -m pytest`. The creative schema lives in [director.py](director.py), scene construction in [blender_scene.py](blender_scene.py), jobs in [studio.py](studio.py), frame reuse in [render.py](render.py) and the MCP tools in [portable.py](portable.py).


## License

The demo code and original sample media are available under the [MIT license](LICENSE). Model weights, Blender, FFmpeg and other dependencies keep their own licenses.
