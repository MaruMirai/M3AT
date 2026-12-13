# VRoid export automation: handoff (2026-12-13)

You are driving **VRoid Studio** (Steam app 1486350, a Windows Unity build running through Proton,
window title `VRoid Studio 2.17.1 - ...`) by real mouse and keyboard input from the shell
(`xdotool`), and seeing it by screenshots of its window (`ffmpeg -f x11grab`, read with the
Read tool or `tesseract`). Maru is away; nobody is using the PC. Background in
`dev_notes/anime_faces.md`, section "VRoid".

**Why:** every VRoid face is the same face mesh (skin 2,266 vertices, eye white 290, mouth 1,053)
with vertices moved by ~95 face sliders; the eye details (iris, highlight, brows, lash line,
eyelashes) are swappable preset meshes. We want VRoid's sliders as data (one export per slider)
and every sample model, all through VRoid's own VRM export.

**Rules**
- **Only through VRoid's UI and its VRM export.** VRoid's terms forbid reverse engineering the
  program: never read, unpack or patch anything in its install folder or asset bundles, and don't
  parse its `.vroid` project files.
- Only touch the VRoid window (and its own Export save dialog). Don't close, move or type into
  any other window. Don't change system settings beyond what `run.sh` already did.
- Exports go to `previews/vroid_2026-12-13/exports/` (not in git). Don't commit anything.
- If something fails three times in a row the same way, stop trying it: leave VRoid in a sane
  state (editor or home screen, no dialog open), and write what happened in the report.

## Scripts (`anim_scripts/vroid_auto/`, run from that folder)

All coordinates are **window-relative, full size** (the window is 2490 x 1788; it may move:
the scripts look its position up each time).
- `shot.sh NAME` : screenshot VRoid's window to `NAME.png` and `NAME_small.png` (half size; read
  the small one: small coordinates x2 = full coordinates).
- `click.sh X Y` : activate the window and click.
- `scroll.sh X Y N` : wheel N notches (negative = up). **One notch scrolls the parameter panel
  exactly 50 px.**
- `setval.sh X Y VALUE` : set a slider's number box and **read it back** (OCR of the box, pointer
  moved aside first); retries 4 times, exit 1 if it never reads right. Values are NOT clamped
  (a mistyped "96" was accepted), so always use this, never type blind.
- `getval.sh X Y` : read a number box.
- `rows.py SHOT.png` : the parameter panel's rows on screen: `y <tab> label <tab> value`.
- `export.sh NAME` : from the editor, export a VRM as `exports/NAME.vrm` with the export dialog's
  defaults, wait until the file is complete (> 1 MB, size stable), close the export screen.
  Exit 1 if no save dialog or no file.
- `run_sliders.py [limit]` : the slider run (below). Resumable: progress in
  `exports/sliders_log.csv`; it skips sliders already logged.
- Also `anim_scripts/anime_head/vrm_read.py` (read a VRM's face mesh without Blender:
  `VRM(path).mesh("Face")` gives positions, triangles per part, UVs, expression targets).

## What is mapped (screens in `screens/`)

- **Home screen** (`screens/home_small.png`): "Sample Models" A-Z in a grid (all but A show a
  cloud icon: they download on first open). Thumbnails (small-image centres): row 1 y=285, row 2
  y=430, row 3 y=573; columns x = 67, 183, 298, 414, 529, 645, 760, 876, 991, 1107 (A-J, K-T,
  U-Z). Double these for full coordinates. Clicking A opened it in the editor (~6 s).
- **Editor, Face tab** (`screens/s1_small.png`): the right **Parameters** panel lists every face
  slider (Eyes, Eye Shape, Irises, Eyebrows, Nose, Mouth, Ears, Face Shape; about 95), each
  with a number box at **x = 2430** on the label's row. Ranges: 0..1 sliders show 0 with the knob
  at the left, -1..1 with it centred; some samples sit outside (Ear Size -1.7).
- **Export:** icon at (2392, 24) -> menu "Export as VRM" (2264, 44) -> export screen, Export
  button (2340, 196) -> "VRM Settings" form (scroll it down 80 notches at (1244, 1000)) -> its
  Export (1236, 1134) -> processing -> a separate Wine window titled **"Export"** (the save
  dialog) with the name selected: type a full Windows path (`Z:\home\t\...\name.vrm`; Z: is the
  Linux root), Enter. ~4 s to write 18.5 MB. Close the export screen with the X at (24, 24).
- The hamburger menu at the top left (28, 24) is unexplored: it probably leads back to the home
  screen (expect a "save changes?" dialog: don't save).

## Pitfalls already met

- The number box takes focus a moment late after the click: typed characters were lost ("-0.196"
  became "96"). `setval.sh` waits 0.8 s, clears, types slowly and reads back. Keep it that way.
- The mouse pointer over a number box spoils OCR: move it away before reading (scripts do).
- `xdotool type` reads a leading "-" as an option: always `xdotool type -- "$text"`.
- `pkill -f <pattern>` can kill your own shell if the pattern is in your command line.
- OCR drops minus signs in the panel's small text; read values with `getval.sh` (big crop), not
  from `rows.py`'s value column.
- Don't run several VRoid actions in parallel.

## State left by the day session

VRoid is open in the editor on **AvatarSample_A** ("Untitled*"), Face tab, the panel possibly
scrolled. Only Eye Size X was ever changed, and it was put back to -0.196 and read back. Exports
so far: `exports/A_base.vrm` (A as loaded) and `exports/A_EyeSizeX_max.vrm` (Eye Size X = 1:
same vertices, triangles and UVs as the base; the eye white 4.33 -> 5.42 cm wide, only the eye
region moved). `exports/slider_labels.txt` is from a broken walk; `run_sliders.py` rewrites it.

## Tonight's jobs, in order

1. **Check the state.** Screenshot. Export `A_check0` and compare its face mesh with
   `A_base.vrm` (`vrm_read.py`: positions should match within 1e-6). If not, find what's
   different, or reload sample A fresh from the home screen and export a new `A_base`.
2. **Test `run_sliders.py 3`** (first it walks the whole panel and writes `slider_labels.txt` with
   each slider's absolute y; check that list: ~95 names, from Eye Size X to Masc Head, no repeats
   except the two real "Nose Size" rows). Check the three exports: each changes only its own
   region, same topology. Then export `A_check1` and confirm it still equals `A_base` (the
   restores work).
3. **The full slider run:** `python3 run_sliders.py` (resumes after the logged ones). Every ~20
   sliders, export an `A_checkN` and compare with `A_base` to catch drift; if one drifted, find
   which slider wasn't restored (the log has before/after), fix it with `setval.sh`, and redo the
   sliders exported since the last good check.
4. **Every sample model as it is:** back to the home screen (explore the hamburger menu; don't
   save changes), open each sample B-Z (they download; wait for the editor), export as
   `sample_<letter>.vrm`. Re-export A as `sample_A.vrm` too. Screenshot each one's face for the
   report.
5. **If time is left:** with A loaded, the left "Face Sets" panel has preset faces (a grid of
   heads): apply each and export `faceset_NN.vrm` (note how applying one changes the sliders).
6. **Analysis** (no VRoid needed; can overlap the long waits): with `vrm_read.py`, for each slider
   export the face's moves per unit (`(export - A_base) / (after - before)`), how many vertices
   and which parts move, the largest move; render a contact sheet of the strongest few at x3
   exaggeration (Blender's glTF import of a VRM works: see `anim_scripts/anime_head/vrm_render.py`);
   check linearity on two sliders by exporting them at half their step too. Compare the samples'
   faces (aligned for head position and size, as in the notes) with what the slider basis can
   reach (least-squares fit of each sample's face by the slider moves: residual per sample).

## Report

Write `~/.local/state/m3at-night/2026-12-13/reports/vroid_exports.md`: what was exported (counts,
failures), the checks, the slider list with each one's region and size, the sample faces, the
linearity and fit results, problems met and how they were handled, and anything Maru should do.
Add a short dated note to the "VRoid" section of `dev_notes/anime_faces.md` pointing at the
report and the exports.
