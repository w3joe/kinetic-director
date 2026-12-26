# Direct a performance

A Story shot can frame the lead, their partner or the pair. Select the performer for the main action. Use the same name and palette for each character throughout a story. The planner reads the brief, story, continuity notes and each shot's beat. Repeated names produce the same face proportions, iris colour and build. The cast record supplies skin tone, hairstyle, hair colour, clothing colour and height in metres.

## Writing beats

Keep one physical action per clause. Name each person when two people appear together. For example, describe a tailor in glasses wearing a navy coat and a musician in a red suit. Then direct the shots individually.

1. The tailor walks in holding an envelope.
2. The tailor hands the envelope to the musician.
3. The musician sits and smiles.
4. The musician pockets the envelope and stands.
5. Both bow in unison.

The English cue parser can recognise coats, suits, hoodies, dresses, aprons, scarves, glasses and beards. It also recognises waves, pointing, running, seated poses, bowing, raised arms, sweeps, conducting and a response that follows or mirrors another performer. Structured gestures and emotion controls are useful when writing in other languages. An action that falls outside this vocabulary may need manual staging.

A character can carry one small prop at a time. Supported shapes include a key, pocket watch, cup, ball, letter, book, box, phone and flower. To pass an object, use the pair framing and set the giver as performer. A shared prop changes hands at the centre of that shot and the new owner keeps it in subsequent shots. Check hand contact, particularly for characters with very different heights. The planner infers ownership from action words. It cannot simulate a thrown object or reconstruct an arbitrary tool.

## Edit the Blender project

Open a shot scene in the exported project and select the armature named for the actor. In Pose Mode, the pelvis, chest, head and paired limb chains have editable keyframes. Kinetic solves the elbow and knee bend planes when building the shot, then records local bone rotations. Armature placement carries the actor across the stage. Rigid meshes attached to the bones give the puppets their articulated appearance. The figures are stylised, including under natural lighting.

The eyebrows, eyes and mouth have separate keys. A dialogue shot with local audio uses its 24 fps speech envelope for the speaking actor. This drives mouth opening and closing, including pauses. It does not produce phoneme-specific mouth shapes. Narration leaves the cast silent. Use the Dope Sheet to adjust timing or replace a specific facial pose.

## Retarget a local pose or motion clip

The optional importer accepts one person's [MediaPipe Pose Landmarker world landmarks](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker?tab=Python) in metres. Supply existing pose data from a performance you have permission to use. No tracker, video, network connection or extra model is required during rendering.

1. Create an `assets/cast` directory in the Kinetic checkout on the render machine. Save a JSON file with a short identifier such as `salute.json`. Allowed characters are letters, digits, hyphens and underscores. Keep files under 8 MB.
2. Include `fps` from 1 to 120 and `frames` with up to 15 seconds of data. Each frame is an array of 33 world landmarks in MediaPipe order. Each point can be an XYZ triple or an object with x, y and z fields. A single frame holds a pose.
3. Put `[capture:salute]` in a shot's beat or in the original brief to apply it throughout. A shot-specific cue takes precedence. The active performer receives the clip. Select both to apply it to both actors.
4. Render the board, then check movement in the preview. Limb lengths come from the character. The capture supplies upper and lower limb directions. Root placement, head movement and expression still come from the shot. The last capture frame holds when the shot runs longer. Check foot placement and avoid combining hand transfers with captured arms.

For a quick test, run this from the project directory on the workstation. It creates a single synthetic raised-arm pose. The other joints use the procedural animation because their direction vectors have zero length.

```python
import json
from pathlib import Path

points = [[0, 0, 0] for _ in range(33)]
points[11] = [0.18, -0.50, 0]
points[13] = [0.44, -0.53, -0.04]
points[15] = [0.45, -0.77, -0.06]
folder = Path("assets/cast")
folder.mkdir(parents=True, exist_ok=True)
(folder / "salute.json").write_text(json.dumps({"fps": 24, "frames": [points]}))
```

The production plan embeds the sampled joints. Keep personal capture data out of public demo exports.
