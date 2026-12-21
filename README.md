# Sniper Duel

A sniper-only, turn-based cover duel in 3D that runs in the browser. Hide, peek, scope and take one shot per turn across two compact arenas, best of three rounds.

**Play:** open `index.html` in a browser, or use the GitHub Pages link once Pages is enabled for this repo.

## Gameplay
- **Your turn:** the rival is cycling the bolt and may stay exposed. Rise or peek, aim, fire. You drop back into cover automatically.
- **Enemy turn:** a red laser shows where the rival aims. Stay down, or risk shooting first.
- Wooden crates, plywood and sandbags break after 2–3 hits; concrete and steel never break. Break the middle of the rival's cover to expose their head while they hide.
- Two arenas: **Rooftop Duel** (sunset) and **Construction Site** (midday, with mid-field plywood screens).
- Rival AI with three skill levels that varies its tactics (quick shot, patient wait, fake peek, cover breaking) and adapts to how you play.

## Controls
| Desktop | Action |
|---|---|
| Mouse | Aim while exposed |
| Left click · Space | Shoot (rises from cover first) |
| Right click · Z | Scope in / out |
| E | Hide or rise |
| A · D | Peek left · right |
| R | Reload (5-round magazine) |
| Esc | Pause |

On phones and tablets: drag to aim, and use the on-screen SHOOT, HIDE, PEEK, SCOPE and RELOAD buttons. Landscape works best.

## Tech
A single `index.html`: Three.js r147 from jsDelivr, procedural models, textures and sound. No build step and no install.

Arena models are built in Blender and loaded as GLB from `models/` (the game falls back to its procedural models if they are missing). Each arena has three files:
- `models/<arena>_arena.glb`: props, buildings and the surrounding town with photo textures (meshes are Draco-compressed and decoded in the browser with `THREE.DRACOLoader`)
- `models/<arena>_ao.jpg`: baked ambient occlusion (second UV set)
- `models/sky_sunset.hdr` (Rooftop) and `models/sky_midday.hdr` (Construction Site): image-based lighting and reflections

The selected arena loads behind a full-screen loader at startup, and the other arena downloads quietly afterwards. If you pick an arena before its files have arrived, the loader shows again until it is ready. The game keeps its own invisible colliders, so shots and cover behave the same as before.

### Rebuilding the arenas in Blender
```bash
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python art/build_rooftop.py
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python art/build_construction.py
```
Each one takes about 2 minutes. Set `FAST=1` for a quick low-quality bake. Shared helpers (materials, mesh builder, AO bake, export) are in `art/common.py`. The source textures in `art/textures/` are CC0 from [Poly Haven](https://polyhaven.com). The scripts also save `art/<arena>_arena.blend` so you can open them in Blender, but those files are not committed.

### Model delivery (CDN)
On the live site the models load from [jsDelivr](https://www.jsdelivr.com), a fast CDN that mirrors this GitHub repo. `MODELS_REV` in `index.html` pins them to the commit that last changed `models/`, so a cached old version is never served. If the CDN fails, the game loads the copy from this site instead. On `localhost` it always uses the local `models/` folder.

After you rebuild models:
```bash
git add models && git commit -m "Rebuild arena models" && git push
sh art/pin_models.sh
git commit -am "Pin models to the new commit" && git push
```

### Operators (characters)
`models/ghost.glb` and `models/ranger.glb` are built by `art/build_characters.py` and load from the same CDN, alongside the first arena (about 2 MB each).
- Each operator is a set of rigid body segments (`seg_hips`, `seg_spine`, `seg_head`, `seg_upL`, `seg_foreL`, ... `seg_gun`). Every segment's origin sits on a joint of the game's procedural rig, so the game parents it to that bone and keeps the poses, arm IK and hit zones.
- Detail (fabric weave and wrinkles, leather, skin, hair, wood grain) is modelled with procedural materials and baked in Cycles into one atlas per operator: colour with ambient occlusion, normal map, roughness/metal.

```bash
CHAR=ghost  /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python art/build_characters.py
CHAR=ranger /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python art/build_characters.py
```
Each takes about a minute and a half. `FAST=1` bakes small; `PREVIEW=/tmp/ghost` also renders `/tmp/ghost_full.png` and `/tmp/ghost_face.png`. Then commit `models/`, push, and run `art/pin_models.sh` as above.
