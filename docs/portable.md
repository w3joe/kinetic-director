# Set up Kinetic on a GB10

Use a Linux ARM64 workstation with a working NVIDIA driver, a supported Perplexity account and space for both models, the Blender distribution and rendered frames. This guide targets the 128 GB GB10. Run the commands in Bash from the repository root. Keep model files and runtime dependencies outside the checkout.

See [Research a film](development.md) for the optional online research workflow, voice installation, source handling, local quality checks and editing controls. If upgrading an existing MCP connection, reconnect it to refresh the tool list.

## Install the project

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), Python 3.11 or newer, [Node.js](https://nodejs.org/en/download) 22.12 or newer with npm, and FFmpeg with libx264. Verify that the shell can find the encoder and the GPU.

```bash
nvidia-smi
ffmpeg -hide_banner -encoders | grep libx264
uv sync --frozen
npm --prefix web ci
npm --prefix web run build
```

The desktop app may inherit a different environment from your terminal. Record the full path to FFmpeg with `command -v ffmpeg` for the MCP setup below.

## Configure Blender 5.3

Use a Blender build with Cycles, Audaspace, Python and NumPy. On Linux ARM64 we tested [Blender 5.3.0 for the DGX Spark](https://github.com/fmarton1976/blender-dgx-spark/releases/tag/v5.3.0-dgx1) on the GB10. This is an independent community build. Review its release notes and build source before installing. The following Bash commands verify the exact archive and use an isolated directory. The GPU target is SM121.

```bash
(
  set -eu
  install_dir="$HOME/.local/share/kinetic-tools/audio"
  mkdir -p "$install_dir"
  cd "$install_dir"
  test ! -e blender-5.3
  curl -fL --retry 3 -o blender-5.3.tar.xz \
    https://github.com/fmarton1976/blender-dgx-spark/releases/download/v5.3.0-dgx1/blender-5.3.0-linux-arm64-cuda-sm121.tar.xz
  echo '467d4f6002910c9185a3daead916a2b3bbc206f0cda8e411b34756026da9633a  blender-5.3.tar.xz' | sha256sum -c -
  tar -xf blender-5.3.tar.xz
)
export BLENDER="$HOME/.local/share/kinetic-tools/audio/blender-5.3/blender"
"$BLENDER" -b --factory-startup --python-exit-code 1 --python-expr 'import bpy,numpy; assert bpy.app.build_options.audaspace'
```

The renderer discovers this path automatically. Set `BLENDER` to override it. A separate interactive installation can be selected with `KINETIC_VIEWER` for the review app’s **Open on workstation** action. Run the review app from the workstation’s desktop session for GUI access. Movie generation and WAV packing run headlessly.

Test the entire render path on a four-shot board. This command creates a sample take and works without model weights.

```bash
.venv/bin/python studio.py sample --seconds 30 --quality board --wait
.venv/bin/python studio.py check
```

Look for a completed job and inspect its contact sheet. Check the backend in `result.json`. The default is CUDA. If needed, try `KINETIC_DEVICE=CPU` or `KINETIC_DEVICE=OPTIX` with a fresh `KINETIC_HOME` for an independent render. A CPU fallback can take substantially longer.

## Start the Qwen4 worker

Kinetic uses an OpenAI-compatible chat endpoint with JSON Schema output on the workstation. Install a CUDA-enabled [llama.cpp server](https://github.com/ggml-org/llama.cpp/tree/master/tools/server) with Qwen4 support. To build it from source with Git, CMake, a C++ compiler and the CUDA toolkit installed, run the following in a separate terminal.

```bash
git clone --depth 1 https://github.com/ggml-org/llama.cpp.git "$HOME/kinetic-llama.cpp"
cd "$HOME/kinetic-llama.cpp"
cmake -S . -B build -DGGML_CUDA=ON -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release --target llama-server -j 4
export PATH="$PWD/build/bin:$PATH"
```

Use a local GGUF of [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B). Adapt the filename to your download. For a split model, keep all shards together and pass the first file.

```bash
llama-server -m "$HOME/models/Qwen4-35B-A3B-Q6_K.gguf" \
  --alias qwen4-35b-a3b --host 127.0.0.1 --port 8094 \
  --ctx-size 8192 --parallel 1 --n-gpu-layers 99
```

Alternatively, replace the `-m` argument and its file path with `-hf unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M` for a smaller [community quantization](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF). That option downloads model files on first use. Leave the server running. In the project terminal, verify that the model ID contains `qwen4`.

```bash
curl -fsS http://127.0.0.1:8094/health
curl -fsS http://127.0.0.1:8094/v1/models
.venv/bin/python review.py
```

The [review app](http://127.0.0.1:7480) runs independently of Portable. Leave it open during the session. The local server has no application login, so keep it bound to loopback.

## Connect Portable Computer

Install Perplexity using the [official Linux setup guide](https://www.perplexity.ai/help-center/en/articles/20260915-what-is-portable-computer). Sign in on the workstation. In **Settings → Local Inference**, download the PPLX 27B option. Choose **Local → PPLX 27B** in the model picker. An Enterprise administrator may need to enable local inference.

Portable runs one built-in local model at a time. The local PPLX 27B orchestrator calls Kinetic over stdio. Kinetic contacts Qwen4 through the separate loopback server. Leave memory headroom for both processes, Blender and the desktop. No inference API key is required for this setup.

### Smaller PPLX memory footprint on GB10

On our shared GB10 the built-in profile failed during startup with a large Qwen4 service running. We ran Portable’s downloaded PPLX 27B weights on that same GB10 using a smaller vLLM configuration and **Local → Custom**. Portable remained the orchestrator. This uses the text model, a 32,768-token context, a 3 GiB KV cache, one sequence and eager execution. Vision and speculative decoding are off. The model files stay on the machine. No cloud inference or third-party API key is involved.

1. Let Portable finish its PPLX 27B download and install its GPU container image. Stop the built-in chat model in Local Inference before starting the separate instance. Keep the installed files. Leave about 40 GiB available for startup on a similar machine.
2. Review and run `scripts/local-pplx start` from this checkout. It uses Docker with NVIDIA GPU access and the image digest for the tested vLLM 0.34.0 installation. It reads a single PPLX 27B snapshot from the desktop app’s local directory. Those locations can change between app versions. The script never stops other services.
3. In **Settings → Local inference → Advanced → Custom inference endpoint**, set the base URL to `http://127.0.0.1:8197/v1`, leave the key empty and vision off, and test the connection. Confirm the model reads `pplx-27b`. Select **Local → Custom** in the composer. Check for the local indicator.
4. Check readiness with `scripts/local-pplx status`. After the session use `scripts/local-pplx stop` to release memory. Stop the custom server before relaunching Portable. The desktop app can auto-load its bundled model at startup. Open Portable first, stop its bundled model if it loaded, then start the custom server and select the endpoint. Two copies can exhaust unified memory.

### Register Kinetic


Open **Settings → MCP servers → Add server → Local (stdio)**. Name the server **Kinetic**. The simplest launch option uses the [included wrapper](../kinetic-mcp). Run the commands below from the checkout, paste the printed absolute path into **Command**, and leave **Arguments** empty.

```bash
chmod +x kinetic-mcp
printf '%s\n' "$PWD/kinetic-mcp"
```

To launch directly with Python instead, print the paths below. Use the first path as **Command**, the second as one **Argument** and the third as **Working directory**. Keep the virtual environment path exactly as printed, including the `.venv` directory.

```bash
printf 'Command     %s\nArgument    %s\nDirectory   %s\n' \
  "$PWD/.venv/bin/python" "$PWD/portable.py" "$PWD"
printf 'FFmpeg      %s\nBlender     %s\n' \
  "$(command -v ffmpeg)" "${BLENDER:-$(command -v blender)}"
```

For either launch option, set `BLENDER` to the executable or wrapper from the Blender step. If the desktop app cannot find FFmpeg, supply an explicit `PATH` environment value containing its directory and the normal system paths. Use expanded paths in the form. Select **Test**, then **Add**. Portable launches the MCP process itself.

Only add local MCP servers you trust. [Perplexity's local server instructions](https://www.perplexity.ai/help-center/en/articles/20260915-what-is-portable-computer) explain that these processes run with your user permissions. Keep the model selector on Local for the session.

## Direct and verify a take

Story is the default. Start with a premise, target duration and any constraints. For example, try this in the local composer.

> Use Kinetic plan_storyboard with seconds 180. THE LAST BEACON. A courier drone carries a seed of light out of a drowned city, over mountains and a forest to the coast. A ship drifts toward rocks. The drone gives up its light to wake a lighthouse. The ship turns to safety at dawn. Use 24 shots in six chapters. Blue nights and a gold pulse. Final title THE LAST BEACON. Give me the job ID.

After the job finishes, open the storyboard in the review app. Click a shot to change its framing, lens, motion, lighting, subject or length. Export the PDF or choose **Approve & render** for a preview. To stay in Portable, ask it to call `validate_cut` and then `render_preview` with that take ID. Ask for a final export separately.

Use `write_story` to create a treatment and chapter outline without changing the current take. Pass the approved prose to `plan_storyboard` in its optional `draft` field. The planner preserves that text and stages it using the available models. If you skip writing separately, the planner develops the story automatically. Check `treatment` and the shots’ `stand_in` notes using `validate_cut`. See [Story direction](story-craft.md).

For a new visual direction, use [Art direction from references](art-direction.md). Ask Portable to suggest visual research topics, then select local or public studies. Specify the desired features of each reference. Ask it to call `design_visuals` and pass the chosen `direction` to `plan_storyboard`. On an existing developed Story, `apply_visuals` creates a new board. These controls cover actors, background, objects, atmosphere and camera.

For a legacy preview look, pass `style` to `plan_storyboard` or `generate_shot` with the Story asset. Auto selects a look for each new Story by default. Concrete choices are `original`, `natural`, `noir`, `neon` and `paper`. To keep an existing plan and change its look, request `restyle_storyboard` with the current take ID and a different style. All shots must be unlocked. This creates another storyboard for review. It does not generate new shot descriptions.

For the optional **Observatory** mode, use this four-scene prompt. Use `preview` in place of `board` to generate the moving film immediately.

> Use only the local Kinetic MCP tools. Call generate_shot with asset signal and quality board. Direct LAST SIGNAL, a 30-second science fiction film. A silver moon lights a remote observatory for 7 seconds. Track across a radio console receiving five amber pulses for 6 seconds. Orbit the turning dish for 9 seconds. The sky answers for 8 seconds and the title appears. Tell me the job ID.

The short uses four scenes lasting 3–12 whole seconds each. Lock scenes 1, 3 and 4, then request a longer scene 2 with an ice-blue signal. The timeline and music will adjust to the new length. Release locks before starting a product film.

For the lens demo, send these prompts in order. Wait for each job to complete before the next one. The model may use different creative values between runs.

**1. Establish the look**

> Use Kinetic's inspect_asset for umbra. Direct a 12-second film. Start with an eclipse, match it to the rim of the UMBRA lens, orbit the separated glass with a 24-frame hold, then finish on a focus pull and the title UMBRA 50. Choose an amber rim and graphite finish. Call generate_shot with asset umbra and quality board. Check job_status until complete and validate_cut. Return the take ID and output folder.

**2. Render the baseline**

> Use render_preview on the current take. Check job_status. Once complete, tell me the take ID, the hold length in shot 3 and the four cache keys from validate_cut.

**3. Revise only the assembly**

> Use lock_shots with [1, 2, 4]. Call revise_shot on shot 3 of the current take. Increase its hold from 24 to 36 frames and make its rim light ice blue. Preserve every other control. Request preview quality. Check job_status and validate_cut, then report which shots changed and how many frames were reused.

A successful controlled revision reports `changed: [3]`. Check the unchanged cache keys for shots 1, 2 and 4. Move the playhead to the middle of the assembly and compare both takes. The lock protects whole shots. Review the individual values in shot 3 too.

**4. Deliver**

> Export the latest take with export_cut at final quality. Once job_status reports complete, give me the folder containing the Blender project, PNG sequence and movie.

The MCP server returns the job ID immediately. Use that ID for `job_status`. For the next creative operation, pass the take ID returned by `validate_cut`. Only the latest successful take accepts revisions. Use `lock_shots` with an empty list to release approvals before creating a new cut.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Portable can't see Kinetic | Confirm Local mode, test the stdio connection and check the absolute Python and script paths. |
| Model unavailable or output rejected | Confirm the loopback port, model alias, JSON Schema support and available unified memory. If needed, reduce model size or context length while leaving room for the prompt and response. |
| Preview generation fails | Inspect `studio/jobs/<job-id>.log` and `studio/outputs/<job-id>/blender.log`. Test the Blender wrapper from the same environment and check that FFmpeg has libx264. |
| Review and Portable show different takes | Keep `KINETIC_HOME` identical for both processes. It defaults to `studio/` in the checkout. Use a filesystem that supports hard links for movie exports. |
| No changes after a request | Check for a failed job, a locked shot or a stale take ID. Failed jobs leave the last successful take available. |
| Desktop cannot open a generated project | Download the Blender file in the review app and open it manually if the service lacks access to the graphical desktop. |

Set `KINETIC_PORT` and `KINETIC_MODEL` consistently in the CLI, review server and MCP configuration if you change the Qwen4 port or alias. `KINETIC_REVIEW_PORT` controls the review server alone.
