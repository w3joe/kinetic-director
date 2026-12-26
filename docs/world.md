# Set design and continuity

Story shots have a **set design** description. The director writes this during coverage. The local planner resolves it into geometry, a weather cue, object positions and a state snapshot for each shot. The Bible records positions in metres, with Z up and the camera usually facing positive Y. It is safe to render a single late shot without replaying the earlier frames.

## Directing a set

Use a place name first, then concrete details. Use the studio base location for interiors. Repeat the name on returning shots. Two spaces of the same type can use distinct names starting with `@`, for instance `workshop @north` and `workshop @south`.

| Set design | Beat | Effect |
| --- | --- | --- |
| Workshop @north, workbench, wall clock, lamp | She looks up at the clock stopped at 4:47. | The tall window lights the furniture. The clock shows the specified time. |
| Workshop @north | The lamp goes dark. Rain starts. | The pendant shuts off and rain falls outside. |
| Café, counter and plant | The room is still. | The café gets a separate layout. |
| Workshop @north | The clock runs backwards. | The lamp stays off, rain continues and the hands turn in reverse. |

For an insert, select an empty subject (`none`), medium or close framing, and name the object first in the beat. The planner marks a visible prop as a focus target. A shot with a performer still prioritises the actor. Replan the sequence to propagate changed action through later shots. A single-shot edit preserves the rest of the approved board.

Room layouts include station, workshop, café, apartment, bedroom, kitchen, library, office, lab, gallery, warehouse, greenhouse and a basic room. Outdoor additions include a street, park and pier. The station has a covered platform with open sides. A bare studio or product studio keeps the original stage. Mix furnishings freely, or specify **unfurnished**, **windowless** or **no shelves**. A small English vocabulary recognises terms and synonyms, so review the generated board for details the model missed.

Furniture is placed behind the performance lane. Cracks, moving clock hands, blank screens, missing slats and lights turning off are supported for specific assets. Other broken objects may only shift angle. The set remembers a single object of each kind per location. There is no rigid-body destruction simulation. Rain and snow use animated geometry. Fog uses layers of translucent haze. Natural light adds procedural surface grain, roughness, bevels and light from windows and fixtures. The other looks reuse Kinetic's colour processing.

## Local asset library

The built-in library generates original geometry from code under the repository's MIT licence. It needs no asset downloads. To search metadata locally, run the following from the project root.

```sh
.venv/bin/python -c 'import world; print(world.search("old workbench and a clock"))'
```

For additional set dressing, place an approved self-contained GLB 2.0 file directly under `assets/`. Verify its licence and source, compute its SHA-256 digest and add an entry in `assets/world/catalogue.json`. The manifest is optional. These paths are ignored by Git. The example is a template and requires your own metadata and digest.

```json
[
  {
    "id": "armillary",
    "file": "sphere.glb",
    "tags": "armillary sphere|celestial globe",
    "size": [0.65, 0.65, 1.1],
    "source": "Original creator and source URL",
    "license": "Licence and attribution terms",
    "sha256": "Replace with the 64-character lowercase digest"
  }
]
```

Use unique, descriptive tags. A phrase matching a tag can select that model as a floor prop. Size is the maximum width, depth and height, up to 3.8 × 1.5 × 3.4 m. Kinetic preserves aspect ratio, seats the model on the floor, disables imported cameras and lamps and clears object motion. Use static models with embedded resources. The source field is for attribution and is never fetched. A changed digest requires a new review before replanning. Licensing and distribution rights remain the asset owner's responsibility.

The built-in set library provides approximations of described settings. A location name alone cannot reconstruct a specific building or guarantee a photorealistic result. Review the board and adjust meshes in the saved Blender scene when exact geometry is needed.
