# Sniper Duel: guide for AI assistants

Read this first, then `README.md` (player-facing features, controls, release steps). This file is what a
new session needs to work on the project safely without the history of earlier sessions.

## Working context
- The owner talks in Roman Urdu / Hinglish. Answer in the same style; keep code, comments and commit
  messages in English.
- There is **no permanent local checkout**: work happens in a fresh clone of
  `https://github.com/AhmedIftikhar02/Sniper-Duel-Game.git` (branch `main`). Everything that matters
  must be in this repo or in GitHub settings. Do not rely on files outside the clone.
- **Live site:** https://ahmediftikhar02.github.io/Sniper-Duel-Game/ (GitHub Pages from `main`, root).
  A push to `main` is live in about a minute, so every push ships to players. Ask before pushing.
- **Android app:** GitHub Releases. Latest APK:
  https://github.com/AhmedIftikhar02/Sniper-Duel-Game/releases/latest/download/SniperDuel.apk

## Repo map
| Path | What it is |
|---|---|
| `index.html` | The whole game (about 2300 lines): HTML, CSS, one script. No build step. |
| `models/` | Blender-made GLB arenas and operators, baked AO, HDR skies. Loaded from jsDelivr at a pinned commit. |
| `art/` | Blender Python scripts that build `models/`, CC0 textures, `pin_models.sh`. |
| `android/` | Native Android WebView app (Java, Gradle, no AndroidX). Wraps the same `index.html`. |
| `android/app/src/main/assets/vendor/` | Offline copies of three.js r147 + loaders + Draco, PeerJS 1.5.4, Google Fonts. |
| `download/version.json` | `{"code":N,"name":"X.Y"}`: tells installed apps that a newer release exists. |
| `.github/workflows/android-release.yml` | Builds, signs and publishes the APK on a `v*` tag. |

### `index.html` module order (search for the `/* ---------------- name` banners)
config → renderer (+ graphics levels) → procedural textures → audio → character + rifle models → poses →
world / arenas → destructible cover → effects → blood → combat → fighter → enemy AI → match manager →
kill cam → player actions → camera → input (mouse, touch, quick scope) → editable HUD (settings) → UI →
online 1v1 (`NET`) → boot + loop → Android app glue (`APP`, update check, `__appBack`).

**Order matters.** Top-level code that runs at load cannot use a `const` declared further down
(temporal dead zone). Example: the Android block uses `SITE_URL` from the `NET` section, so it must stay
after it. Putting it earlier crashed the whole page once.

## Key systems
- **Libraries:** global-script three.js r147 (`THREE.*`, `examples/js` loaders) from jsDelivr, PeerJS from
  cdnjs. Do not switch to ES modules or a newer three.js without updating the APK vendor copies and the
  URL mapping in `MainActivity.java` (`BUNDLED`).
- **Models:** `MODELS_REV` pins jsDelivr to the commit that last changed `models/`. After changing models:
  commit and push `models/`, run `sh art/pin_models.sh`, commit, push. Local dev and the app use `models/`.
- **Arena is mirrored:** the player is always at z=+13 (yaw π), the rival at z=−13 (yaw 0) on each
  screen. Online, positions and directions are sent through `mir()` / `unm()` (negate x and z).
- **Online 1v1 (`NET`):** PeerJS data channel, host is authoritative (health, rounds, match end). Each
  side streams stance, scope, ammo and its **aim angles** (`ay` yaw relative to its own facing, `ap`
  pitch) about 20 times a second; the remote fighter copies those angles. Never drive the remote model from
  a camera ray: the camera trails behind the player and that made models face backwards. Shots are
  checked on the shooter's screen and sent as events.
  **Bump `NET_PROTO`** whenever a message format changes; mismatched versions are told to reload.
- **Settings (main menu "Settings", pause "Settings")** live in `HUDL`:
  - Layout tab: every `[data-hud]` element can be moved (offset in vw/vh), resized and faded via CSS
    variables `--hx --hy --hs --ho`.
  - Quick scope (on by default on touch): hold the **Scope button** to rise and scope, drag the same
    finger to aim (pointer capture), release to fire; a release before the rifle is ready fires as soon as
    it can (`qsUpdate`). It used to be the right half of the screen; the owner asked to remove that.
  - Sensitivity tab: Normal, Scope, Quick scope multipliers (20–300%) used in `aimDelta(dx,dy,sens,src)`.
  - Graphics tab: Smooth / Balanced / High (`GFX_LEVELS`: render-scale cap and floor, shadow size,
    MSAA). Phones default to Balanced (never below full resolution), computers to High. MSAA needs a
    restart (reloads when saved from the main menu).
  - Storage: `localStorage` keys `sniperduel-hud` (`{items, qs, sens}`) and `sniperduel-gfx`.
- **Performance on phones (keep these):** no `backdrop-filter` on touch (blurring the live WebGL view
  behind HUD panels was the biggest cost), frames closer than 10 ms are skipped on touch (120 Hz → 60 fps),
  the shadow map is redrawn every `shadowEvery` frames (`renderer.shadowMap.autoUpdate=false`; set
  `needsUpdate` when you need a fresh one), soft shadows and the muzzle-flash point light only on High,
  and the adaptive render scale steps down fast but up only after three good seconds.
- **Touch:** `IS_TOUCH` adds `body.touch`; keyboard hints and the pause key list are hidden on touch. At
  `max-height:480px` (phones in landscape) the main menu uses two columns so it fits.

## Android app
- `MainActivity.java`: one full-screen landscape WebView, screen kept on. It loads
  `https://appassets.androidplatform.net/game/index.html` and serves it, `models/` and the vendor copies
  from APK assets (`shouldInterceptRequest`), so the app works offline; only online 1v1 uses the network.
  Gradle copies `index.html` and `models/` from the repo root into the APK at build time (`copyGame`).
- Page bridge `window.AndroidApp`: `versionCode()`, `share(text)`, `copy(text)`, `openUrl(url)`.
  In the page: `IS_APP`, `APP`. Back button calls `window.__appBack()` (pause, close a screen, or exit on
  the main menu). Page console warnings/errors go to `adb logcat -s SniperDuel`.
- Package `io.github.ahmediftikhar02.sniperduel`, minSdk 24, target/compile 36, AGP 8.13.2,
  Gradle 8.13, JDK 17 or 21 (**not** JDK 25: Gradle 8.13 fails with "class file major version 69").

### Releasing a new app version
1. Raise `versionCode` (+1) and `versionName` in `android/app/build.gradle`.
2. Put the same numbers in `download/version.json`. The workflow fails if they differ.
3. Commit and push `main`, then `git tag vX.Y && git push origin vX.Y` (tag must equal `v` + versionName).
   The workflow can also be started from the Actions tab.
4. Check the run, then download
   `https://github.com/AhmedIftikhar02/Sniper-Duel-Game/releases/latest/download/SniperDuel.apk`
   and confirm the signer SHA-256 is
   `5ddaf071eeafba70c880657a1fae12b41011dcedb307c7e7b49cbc4309acffd1`
   (`apksigner verify --print-certs`). A different key means phones refuse to update the installed app.

### Signing key: rules
- The key is in the repo's **Actions secrets** only: `ANDROID_KEYSTORE_BASE64` (PKCS12 keystore,
  base64, one line of 5676 characters) and `ANDROID_KEYSTORE_PASSWORD` (store and key password; alias
  `sniperduel`). Secrets cannot be read back, so **release builds happen in GitHub Actions**. The owner
  keeps a private backup; never ask them to paste it into the chat or a file in the repo.
- **Never commit a keystore, password or `signing.properties`.** The repo is public; a leaked key lets
  anyone ship a fake "update" over players' installed app. `android/.gitignore` already ignores them.
- If the release job fails at "Restore signing key", read the job annotation (public API:
  `/repos/.../check-runs/<job id>/annotations`): it says whether the secret is missing, is not valid
  base64 (it prints the length), or the password does not open the keystore.
- v1.0 shipped without `three.min.js` (an unanchored `build/` in `android/.gitignore` hid
  `assets/vendor/three/build/`), so the app stuck at 8% on the loader. Keep `.gitignore` patterns
  anchored; the workflow's "Check bundled libraries" step now fails the build if a vendor file is missing.
  Test release builds from a **fresh clone** of the pushed commit, not from a working copy.
- A local `./gradlew assembleRelease` without the key builds an **unsigned** APK; use it only for testing
  (or `assembleDebug`), never publish it.

### GitHub access notes
- Pushing files under `.github/workflows/` needs a token with the `workflow` scope (the owner's classic token
  has `repo` + `workflow`). Without it, GitHub rejects the push.
- `gh` may not be installed; the public REST API works without auth for reading runs, jobs,
  annotations and releases.

## How to test
- **Web:** serve the repo root over HTTP (for example `python3 -m http.server 8765`) and open
  `http://localhost:8765/`. On localhost models load from `models/` and online play is allowed.
- Test hook: `window.__duel` (`step(dt,n)` runs n game ticks, plus `G`, `TM`, `AI`, `player()`,
  `enemy()`, `NET`, `pShoot`, `pStance`, `pScope`, `deploy` …). In a hidden or background tab
  `requestAnimationFrame` stops; drive the game with `__duel.step(1/60, frames)` instead of waiting.
- **Online 1v1:** open two tabs on localhost; in one run `NET.create()`, open `?room=CODE` in the other.
  Compare `enemy.aimYaw` on one side with `player.aimYaw` on the other.
- **Touch:** emulate a phone-size viewport (for example 844×390) and dispatch `PointerEvent`s with
  `pointerType:'touch'` on the canvas or the `.act` buttons; set `HUDL.qs=true` if the page did not
  detect touch.
- **Android:** build, then `adb install -r`, launch with
  `adb shell am start -n io.github.ahmediftikhar02.sniperduel/.MainActivity`, screenshots with
  `adb exec-out screencap -p`, touch with `adb shell input tap|swipe`. Emulators lag; a slow swipe can
  arrive as a quick tap.

## Project rules the owner has set
- Graphics must stay high quality but light: no lag, no pixelated picture on phones.
- Mobile controls are first class (custom HUD, quick scope on the Scope button, separate sensitivities).
- Ask before pushing to `main` or tagging a release; both go live for players.
