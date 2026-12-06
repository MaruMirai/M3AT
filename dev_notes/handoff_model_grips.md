# Handoff: hands on 3D weapon models, and the auto grips (2026-12-06, evening)

For the next session. Read `CLAUDE.md`, then `dev_notes/weapons.md`: the bullets from "Grips found on the 3D model" to "In the game" have the detail behind this summary. Nothing here is committed yet (check `git status`/`git log`). Maru's verdict at the end of the session: "Looks like it's working well. Let's keep improving the auto grips."

## Where things stand

### In the game (built, tested, not committed)
- `Source/HandContact.cs`: `ContactGrip` (called first from `GripOffHand`): a weapon drawn as its 3D model stays where the stance's hold puts it (sized about the middle of its two spots), and both hands come to it. Each fist goes to its spot's pin (a line through the weapon across the art's face), then along its palm's facing until the palm meets the model. On guns it then goes across the part under the spot into the nook between the opened thumb and the index finger (at most `NookMost`), and the holding hand goes `GripBack` toward the stock. The other hand on guns is turned by `OffHoldOf`: `flat` (default, under the gun, palm up, fingers across), `upright` (on a fore grip or magazine from `Models/weapon_spots_auto.txt`: in front of it at rest, from the side once `Ease.aim` > `UprightAim`) or `stance`. `ModelSolids` rebuilds IsoRim's models as solid convex parts, because **most IsoRim boxes have no underside** (Maru's warning, confirmed: each box is 5 faces, plus an outline shell of loose flat quads). The weapon as placed is kept for `DrawWeapon` (`contactHeld`).
- `Source/FingerCurl.cs`: `SkinnedFigure.CurlFingers` curls the fingers (not the thumb) by twentieths of `FIST` until a point on a finger's palm side would be inside the model, kept 10 frames.
- Option `modelHands` ("Hands meet 3D weapon models", on; 3 languages). Grip tool row "Other hand on the 3D model" (`Settings.offHolds`).
- AUTOTEST: `<config>/M3AT/no_contact`, `M3AT_OFFHOLD_TEST=flat|upright|stance`, the `weapons_` notes' "hands on the model". Runs: 9 weapons flat (all held by it, shooting failures were timing); heavy SMG and assault rifle upright with the thumb export: all pass.

### In the preview only (Blender, `anim_scripts/preview.py`, the Spots box under WEAPONS)
- The same contact rules, kept in step with the C# (`hold_by_spots`, `reach_main`, `contact_move`, `curl_fingers`, `set_hand_turn`). Toggles: Hands meet the model, Both hands reach, the other hand's hold, Curl fingers.
- Spot pins through the weapon (drag with G), Model detection, Save into `weapon_spots.txt` (keeps other lines; this way only by default), Revert.
- A weapon stepper (Drafted or Aiming, ◀ ▶) and **Auto spots**: every model held by the detector's spots, nothing saved. **This is how Maru judges the auto grips.**

### Thumbs (not in the mod's export)
- `walk.THUMB_OPEN = 56` (degrees on the thumb bone from the fingers' line, in the palm's plane, every clip that holds a weapon; `open_thumbs` in `apply_pose`). Maru tuned it by eye: 90 (too wide) → 76 → 66 → 56. The thumb's mesh sits about 20 degrees further out than its bone, so 56 on the bone is about 76 on the mesh.
- Exported only to `Models/unused/chibi_thumb` (`OUT=... ./export_v2.sh`; test with `M3AT_MODELS`). **Not** into the mod: `./export_model.sh` would also ship unjudged work in `v2body.blend` (the no-neck head, the loincloth, the weapon flail fix). Ask Maru: export everything, or copy just the clips into the mod's `anim.txt`.
- `anim_scripts/nook_point.py` measures the nook for the thumb setting; its numbers are in `preview.py` (`NOOK_POINT`, `NOOK_OPENS`) and `HandContact.cs` (`NookPointR`, `NookOpensR`). Run it again whenever `THUMB_OPEN` or the hand mesh changes.

### The detector (`anim_scripts/grip_detect/model_detect.py`, `model_parts.py`)
- Rules by kind (see the module's docstring): guns' grip is the rearmost hanging part a hand closes round; the other hand at 0.66 of the length past any magazine; `v.fore` is the nearest hanging part ahead of the grip (fore grip or magazine); melee handle is the first bar-sized run from the butt (art drawn head right); bows the riser's middle.
- `--sheet out.png` draws every model with posed rings and detected crosses; `--spots file` writes `weapon_spots_auto.txt` (the game reads only its `fore` lines so far).
- On the review page (`grip_review.py`) as diamonds, with "Use model detection" (saves model only).
- **The posed spots are not ground truth**: the game's models only roughly follow the art, and about a third of the posed spots sit a fist or more off the model.

## Next: improving the auto grips (Maru's request)
1. Ask Maru which weapons look wrong with Auto spots on (the preview stepper). Known weak cases: the beam graser's grip (picks its middle block), the beam repeater's and hellcat's other hand, the nerve spiker (its model is fitted as a big flat square: an IsoRim fit problem, maybe report it upstream), the minigun (no grip; heavy stance).
2. Decide with Maru whether the game should use the detected main/off spots (today: anchors, then the player's), e.g. an option, or by writing the good ones into `weapon_spots.txt` from the preview's Save.
3. Other mods' 3D models (content packs, new IsoRim models) have no spots at all: port the detector to C# (from `ModelSolids`, which already has the parts) or extend `weapon_spots_auto.txt` at load.
4. Ideas not yet tried: colour as a tie-breaker (IsoRim's `grip` material on bows and swords); a bow's string hand; spots for a magazine change (reload).

## Gotchas
- Autotests: the game is now always started with `-quicktest -isorimseed=1 -m3atTestArgs`; everything else goes in `<config>/M3AT/autotest_args.txt`. If a run prints only build lines, check Steam's `~/.local/share/Steam/logs/console_log.txt` for a launch "waiting for user response to ShowInterstitials": a hidden dialog blocks every later launch (it was under SteamVR on Dec 6), and restarting Steam clears it.
- The test cameras show the hands small and from behind: judge hands in the preview, not from the `weapons_` stills.
- Melee keeps the stance's turn for the other hand (its handle goes through the fist); the nook only applies to guns.
- The preview's sliders overwrite walk.py's numbers on each pose: to test a walk value from a script, set `p.walk_<NAME>`, not `walk.<NAME>`.
