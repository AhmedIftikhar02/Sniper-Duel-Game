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

Custom GLB models can be plugged in later: set `ASSETS.enabled = true` in the script and add the files under `models/` (`player_black.glb`, `player_khaki.glb`, `sniper_rifle.glb`, `rooftop_arena.glb`, `construction_arena.glb`, `destructible_crates.glb`).
