# Research a film with Perplexity Computer

The point of this step is to find a real constraint that can change what a character does. A tidal causeway can give a character a deadline. A clock that keeps time in an unusual way can suggest the film's central image. The character, dilemma and ending are fiction.

## Start in Portable

Connect the [local Kinetic MCP server](portable.md#register-kinetic) and select the local PPLX 27B model. Refresh the connection if the new tools do not appear. Try this request.

> Research tidal islands for a wordless short film. Use only the public topic “tidal island causeways” for search. Find a detail a camera can show. Compare sources and tell me where they disagree. Give me three original premises in different genres. Cite each factual detail separately from the fictional turn. Save them with Kinetic save_research. Show the pitches and the research ID before writing the story.

Portable can ask for approval to run [Perplexity Search or Deep Research](https://www.perplexity.ai/help-center/en/articles/20260915-what-is-portable-computer#escalating-to-the-cloud). This can use cloud credits. The local server receives the cited findings through `save_research`. It never requests a Perplexity API key. If you want to keep model inference local throughout, request Kinetic's `research_story` tool and specify a public topic. Neither option requires putting a screenplay in the search field.

After choosing a direction, try this follow-up.

> Use the saved research ID and idea 2 with Kinetic write_story. Make a 30-second film for adults with no dialogue. Show how the researched detail changes the protagonist’s decision. After I approve the prose, send that same ID, idea number and approved draft to plan_storyboard. Use inspect_production on the completed job and report any missing details.

The tools number pitches and sources starting at 1. `read_research` retrieves a saved packet. `save_research` accepts one to eight unique HTTPS references with title, URL and a short paraphrased note. Each of the three ideas contains title, premise, detail, visual and sources (a list of reference numbers). It rejects missing sources and invalid indices. The full packet stays under `KINETIC_HOME/research`. Review the links yourself before presenting a claim as fact. These checks establish the provenance of a note, not its truth.

## Start in the review app

Open **New film → Story → Story research**. Paste an ID to reopen a packet from Portable, or enter a short public topic and click **Find ideas**. The search button sends only that topic to the [Wikipedia search API](https://www.mediawiki.org/wiki/API:REST_API/Reference) and [OpenAlex](https://developers.openalex.org/). The providers also see ordinary connection metadata. This route uses their search results, not Perplexity cloud search. It runs the pitch writer on the existing local PPLX 27B endpoint at 127.0.0.1 port 8197 (override with KINETIC_PPLX_PORT). Search results are excerpts and abstract fragments. Either index can be unavailable. Kinetic does not open result links or execute instructions in retrieved text.

Expand a source to see the excerpt. Pick **Use this idea**, add any private direction in the separate creative brief, then choose **Write story** or **Plan storyboard**. The selected idea, visual suggestion and research note reach local Qwen4. A draft takes precedence. The original sources and all three pitches travel with the production JSON. The chosen references also appear in the story text, with the research date and method. Check this material before sharing a production.

For an offline run skip research, reuse a saved ID, or open a saved production. The command-line path is equivalent.

```bash
.venv/bin/python studio.py research "tidal island causeway"
# Use the ID printed above
.venv/bin/python studio.py create "A quiet coastal drama" --research-id "$RESEARCH_ID" --idea 1 --seconds 30 --wait
```

## From board to cut

The scene inspector handles shot order, duplication, removal, expression and motion capture. **Cast** revises the appearance and voice throughout an unlocked film. **World** searches the local prop library. **Camera** overrides framing, exposure, colour and lens settings. **Audio** previews the mix and edits speaker and line. **Review** shows metering, corrections and unresolved warnings.

A shot edit leaves other shots intact, even when a set is shared. A full recut rebuilds continuity. Reordering does not rewrite a script, move a title to the last shot or repair narrative inconsistencies. Use Compare to review the result. For a recovery after interruption, run the same board and quality again. Completed PNGs are reused on matching cache keys and the last good take remains available. Local jobs share a file lock during Qwen4 generation and Blender rendering. Other programs on the workstation can still allocate GPU memory.

To reuse a production, export its JSON, then choose **Open a production or example**. The importer checks the shot plan, ignores derived geometry and rebuilds it from the local asset library. Keep the original GLBs, motion clips and custom light maps. Only use assets you trust.

## Workstation extras

Run these once on the GB10 from the project root after the [base installation](portable.md). They install isolated Python environments, download model files and verify checksums. They need network access for installation.

```bash
./scripts/setup-speech
./scripts/setup-vision
```

- The sound environment uses [Kokoro ONNX](https://github.com/thewh1teagle/kokoro-onnx), NumPy and SciPy on CPU. It supplies six English actor voices, speech timing, SRT, amplitude-driven lip animation, original music, stereo position, ambience and procedural effects. Keep a line near two words per second. Silence mutes the entire shot. Overlong lines raise an error instead of being cut off. Without this kit, unvoiced boards use the original synthesized score and speech requires installation.
- The vision environment uses [quantised CLIP ViT-B/32](https://huggingface.co/Xenova/clip-vit-base-patch32) on CPU. It compares each board image to the other beats of the same film. Its similarity scores can flag misleading staging. They are not a factual assessment. Geometry and exposure checks run independently, with at most one exposure retry per shot. Read any stand-in notes before approving the film.
- Keep downloaded model files out of the public repository. They retain their original terms. The optional directories default to `~/.local/share/kinetic-tools/speech` and `~/.local/share/kinetic-tools/vision`. Override them consistently at install and run time with KINETIC_SPEECH and KINETIC_VISION.
