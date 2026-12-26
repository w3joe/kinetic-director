# How Kinetic develops a story

The brief comes first. Choose **New film → Story** and enter as much as you know about your idea, audience, duration or visual approach. **Write story** returns a draft you can edit. It also works with a blank brief. **Plan storyboard** accepts the edited text, or writes a treatment automatically from a brief. The separate sample button still loads a fixed demonstration.

Kinetic uses the same [direction guidelines](../story_craft.py) for new films across the review app, CLI and Portable. The writer develops the story before the shot planner sees the model library. The writer can choose the format, emotional tone, setting, cast and ending. An explicit instruction in the brief takes priority. An approved draft is saved with its original wording, apart from surrounding whitespace. The board and the story are separate records. Changes to a shot or the preview look leave the original treatment available for reference.

## What informed the guidelines

- **Audience.** Oliver and Bartsch studied several ways people value films, including fun, suspense and a more reflective kind of appreciation. Kinetic asks which experience suits this audience. A moving ending, a joke and an unresolved question can all work. [Appreciation as Audience Response](https://onlinelibrary.wiley.com/doi/10.1111/j.1468-2958.2009.01368.x)
- **Story clarity.** In experiments with a suspense film, viewers followed the intact sequence closely enough to neglect another task. We ask for a concrete reason to watch and connections between events, even when a film is nonlinear. The study measured attention in a specific context. It cannot predict which short will be popular. [Spoiler alert: How narrative film captures attention](https://onlinelibrary.wiley.com/doi/10.1002/acp.4070)
- **Where the audience looks.** Suspense can narrow attention. When tension peaks, give a key clue or reaction clear space on screen. A wider shot can help viewers discover a change when the tension eases. [Bezdek and colleagues](https://pubmed.ncbi.nlm.nih.gov/26143014/)
- **Acting.** Plan poses and reactions before adding detail. Make the direction of a glance, the weight shift before a movement and the pause after it serve the scene. [Walt Disney Animation Studios on timing and staging](https://www.disneyanimation.com/process/animation/)
- **Realism.** In an experiment with two virtual faces, geometry mattered strongly to perceived realism, while materials influenced appeal. Assess a character in motion and keep the anatomy, animation and surfaces compatible. [Stylization and perception of computer-generated faces](https://www.scss.tcd.ie/Rachel.McDonnell/papers/SiggraphAsia2015.pdf)
- **Camera and light.** Choose a lens and camera position to direct attention. Keep light sources consistent as the camera moves. In Natural light, Cycles uses diffuse and glossy bounce, shadows, AgX and denoising. Medium shots and close-ups of subjects use depth of field with animated focus distance when there is no title. Other looks retain their own shading. [American Cinematographer on virtual lenses](https://theasc.com/article/toy-story-4-creating-a-virtual-cooke-look/) and [Blender on reducing render noise](https://docs.blender.org/manual/en/4.0/render/cycles/optimizations/reducing_noise.html)

These are design choices. There is no required genre, emotional arc or universal popularity score.

## What the board can show

The original treatment contains the prose story, audience throughline, continuity details, visual and sound direction and optional cast. Find it above the storyboard, in the take JSON or in the downloadable story.txt. The shot list in that file reflects your edits. The treatment's look records the first preview style.

Auto chooses among five installed Blender looks. A custom art direction remains in the treatment. The preview can approximate it using palette, light, lenses and staging. Two named human figures can be shown separately or together. The shot inspector selects who moves, a gesture, placement in the frame, timing and the sound mix. Early and late change when motion develops. Score includes music, ambience keeps environmental sounds, and silence mutes the shot. The composer uses synthesized sounds. Specific sound cues and spoken performances in the text may require separate production.

The editable figures support expressions, wardrobe variations, simple object exchanges and voice-driven mouth motion with the optional [sound kit](development.md). Exact finger motion and phoneme shapes remain approximate. Preview limitations are planning notes from the model, so check the actual frames for missing details. A new setting in the story does not automatically become a new Blender set. A trusted embedded GLB can supply a rigid subject.

## A quick review before rendering

1. Read the draft aloud. Check the details you supplied, the central question or feeling, and what changes by the last image.
2. Watch the board without the prose. Check that the important action is legible and that the right character performs it. Review the preview limitation notes.
3. Check the cut with sound. Try removing music around a decision or reaction. Compare takes and choose the one that best serves this particular story.
4. For an audience test, show the cut without an introduction. Ask what the viewer noticed first, where they felt confused and what stayed with them. Use their answers to revise specific shots.
