# Sniper Duel

A sniper-only, real-time cover duel in 3D that runs in the browser. Hide, peek, scope and shoot whenever you dare across two compact arenas, best of three rounds.

**Play:** https://ahmediftikhar02.github.io/Sniper-Duel-Game/ · **Android app:** [SniperDuel.apk](https://github.com/AhmedIftikhar02/Sniper-Duel-Game/releases/latest/download/SniperDuel.apk)

> Working on the code with an AI assistant? Start with [CLAUDE.md](CLAUDE.md) (also linked from [AGENTS.md](AGENTS.md)).

## Gameplay
- **No turns:** you and the rival can hide, peek and shoot at any moment. Each shot needs about a second to cycle the bolt, so every time you rise you are exposed.
- **Red laser:** shows where the rival is aiming. Get down, or beat them to the shot. A laser resting on your cover means they are holding that angle: peek the other side.
- **Stay up too long and the rival counter-attacks.** Peek, shoot, get back down.
- **Blood:** hits throw a fine mist and wet droplets that fall and splat on the floor, a sniper hit sprays the wall or cover behind the target, and a pool spreads under a fallen operator.
- **Kill cam:** the shot that ends a round replays in slow motion, riding the bullet from the shooter's muzzle to the hit, then circling the fallen operator.
- Wooden crates, plywood and sandbags break after 2–3 hits; concrete and steel never break. Break the middle of the rival's cover to expose their head while they hide.
- Two arenas: **Rooftop Duel** (sunset) and **Construction Site** (midday, with mid-field plywood screens).
- Rival AI that varies its tactics (quick shot, patient wait, fake peek, cover breaking, holding an angle on your cover), counter-attacks when you stay exposed, ducks when your scope finds it first, and adapts to how you play.
- Three levels, all meant to be a fight: **Easy** (slower aim, wider misses), **Medium** (fast, accurate, punishes campers), **Hard** (half-second shots, frequent headshots, dodges your scope).

## Android app
**Download:** [SniperDuel.apk](https://github.com/AhmedIftikhar02/Sniper-Duel-Game/releases/latest/download/SniperDuel.apk) (about 8 MB, always the latest version) · [all releases](https://github.com/AhmedIftikhar02/Sniper-Duel-Game/releases). Android visitors of the website see a **Get the Android app** button on the menu.

Open the file on the phone and allow installing from this source when Android asks. The game, its models and libraries are inside the APK, so it opens fast and plays offline; only Play with a friend needs internet. It runs full screen in landscape, keeps the screen on, and the phone's back button pauses or closes a screen. When a newer APK is published, the app shows **Update the app** on its menu.

Settings > **Graphics**: **Smooth** (highest frame rate), **Balanced** (default on phones: sharp, and the picture never drops below full resolution), **High** (sharpest, smooth edges and finer shadows, default on computers).

### Releasing a new version
GitHub Actions builds, signs and publishes the APK (`.github/workflows/android-release.yml`):
1. Raise `versionCode` and `versionName` in `android/app/build.gradle`, and put the same numbers in `download/version.json` (installed apps read it to show **Update the app**).
2. Commit and push, then push a tag that matches the version name:
   ```bash
   git tag v1.1 && git push origin v1.1
   ```
   (or run **Android release** from the repo's Actions tab).
3. A minute or two later the release appears under Releases with `SniperDuel.apk`, and the download link above serves it.

The release key lives in the repo's Actions secrets, never in the code: `ANDROID_KEYSTORE_BASE64` (the keystore, base64) and `ANDROID_KEYSTORE_PASSWORD` (alias `sniperduel`). Every release must be signed with this same key, or Android refuses to install it over the app already on a phone, so keep a private copy of the keystore too.

### How the app is built
`android/` is a small native WebView app (no extra libraries) that serves `index.html` and `models/` from its assets, and maps the CDN addresses the page uses (three.js, the Draco decoder, PeerJS, Google Fonts) to copies in `android/app/src/main/assets/vendor/`. To build on a computer: JDK 17 or 21, the Android SDK (`android/local.properties` with `sdk.dir=...`, or `ANDROID_HOME`), the keystore values in `~/.android/sniperduel/signing.properties` (`storeFile`, `storePassword`, `keyAlias`, `keyPassword`) or in `SD_STOREFILE`, `SD_STOREPASSWORD`, `SD_KEYALIAS`, `SD_KEYPASSWORD`, then `cd android && ./gradlew assembleRelease`.

## Play with a friend (online 1v1)
1. Press **Play with a friend**, pick the arena and press **Create room**.
2. Send the invite link (or the 5-letter code) to your friend. Opening the link joins the room; they can also type the code.
3. The match starts as soon as both of you have loaded the arena. The host wears the operator chosen in the menu; the friend wears the other kit.
4. After the match both players see **Play again**. A new best of three starts on the same arena once both press it.

If one player leaves or the connection drops, the other sees it straight away. The host's room stays open, so the friend can rejoin with the same link. A third player who opens the link is told the room is full.

How it works: the two browsers connect directly with WebRTC through [PeerJS](https://peerjs.com) (its free cloud server only introduces the players; no game server is needed, so GitHub Pages is enough). The host runs the match: health, round results, match end and rematch. Each side streams its own stance, aim and ammo about 20 times a second, and a shot is checked on the shooter's screen and sent as an event, so a hit lands exactly where you aimed. Every message carries the match and round number, so nothing that arrives late from an earlier round can change the current one. When both players fire a killing shot at the same moment, the shot that reaches the host first wins and the other is ignored on both screens.

Online play needs the live site (or `localhost`). It does not run inside a Claude artifact preview, which blocks peer-to-peer connections.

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

- **Quick scope:** press and hold the **Scope** button. The operator rises and scopes at once, dragging the same finger aims (it keeps working when the finger slides off the button), and lifting it fires. With quick scope off, the Scope button only opens and closes the scope. If you lift before the rifle is up, the shot goes off as soon as it can. Turn it on or off in **HUD & sensitivity**; it is on by default on touch screens.
- **HUD & sensitivity** (main menu or pause menu), **Layout** tab: drag any control or panel to move it, and set its size (50–180%) and opacity. **Save** keeps it on this device, **Cancel** throws the changes away, and **Reset** goes back to the default.
- **Sensitivity** tab (phone and desktop): three separate aim speeds from 20% to 300%: **Normal** (not scoped), **Scope** (scoped with the button, right click or Z) and **Quick scope** (the finger holding the Scope button). **Reset** on this tab puts all three back to 100%.

## Tech
A single `index.html`: Three.js r147 from jsDelivr, PeerJS 1.5.4 from cdnjs for online play, procedural models, textures and sound. No build step and no install.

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
`models/ghost.glb` and `models/ranger.glb` (about 1 MB each) load from the same CDN, alongside the first arena.

- **Body:** made with [Meshy](https://www.meshy.ai) image-to-3D (Meshy 6 Lite, free plan, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)) from the concept art of the two operators. The source GLBs are not in the repo.
- `art/rig_meshy.py` cuts the rifle and hands out of the Meshy mesh, places it on the game's skeleton, weights it to the game's bone groups (`seg_hips`, `seg_spine`, `seg_neck`, `seg_head`, `seg_upL/R`, `seg_foreL/R`, `seg_thighL/R`, `seg_shinL/R`), reduces it to about 40k triangles and exports a skinned, Draco-compressed GLB. Each bone's bind matrix is stored in the mesh's glTF extras (`bind`), so the game drives the skin with its own procedural poses, arm IK and hit zones.
- **Rifle and gloved hands:** come from `art/build_characters.py` with `KIT=1` (Blender-modelled, procedural materials baked into a 1024 atlas).

```bash
B=/Applications/Blender.app/Contents/MacOS/Blender
KIT=1 CHAR=ghost  WORK=/tmp/kit $B --background --factory-startup --python art/build_characters.py
KIT=1 CHAR=ranger WORK=/tmp/kit $B --background --factory-startup --python art/build_characters.py
$B --background --factory-startup --python art/rig_meshy.py -- Tactical_Sniper.glb /tmp/kit/kit_ghost.glb models/ghost.glb
RIFLE_ADJ=.04,.012 $B --background --factory-startup --python art/rig_meshy.py -- Desert_Sniper.glb /tmp/kit/kit_ranger.glb models/ranger.glb
```
The rifle-cut capsules and joint guesses in `rig_meshy.py` are measured for these two Meshy files; a new model needs new measurements. Without `KIT=1`, `build_characters.py` still builds the older, fully procedural operators.
Then commit `models/`, push, and run `art/pin_models.sh` as above.
