# Development tools

The IsoRim update watch, Workshop page scripts, freeze logging, root shell scripts and running C# outside the game.

## IsoRim updates

IsoRim's installed Workshop copy is `~/.local/share/Steam/steamapps/workshop/content/294100/3819577715/` (`Source/`, `Docs/Api.md`). Read it, never edit it; this mod compiles against it. `./check_isorim.sh` (hourly, systemd user timer `m3at-isorim-watch.timer`) notices an update once Steam is done with it (nothing staged under `workshop/downloads` or `temp`, no file written in the last 10 minutes; an update touching none of the watched parts is taken as the baseline silently), sends a desktop notification and writes `~/.local/state/m3at-isorim/pending.txt`: the Api.Version, the files changed since the acknowledged copy in `baseline/` (the shaders `MarusSmooth` copies first) and a trial build against the new DLL. A session hook prints it. `./check_isorim.sh --ack` takes the installed IsoRim as the new baseline.

## Game sprites

The game's sprites are in each expansion's `Data/<pack>/Assets.zip` as zstd-compressed `.dds.split` files (split BC7); `python3 anim_scripts/game_sprite.py <Assets.zip> <part of a texture path> <out folder>` writes them as PNGs.

## Workshop page

The description drafts (`workshop_description*.txt` at the root, not in git) are Steam BBCode. `python3 anim_scripts/workshop_page.py [description.txt] [out.html]` renders one as a Workshop-styled page with `About/Preview.png` and a Copy BBCode button (default: the short bold one, into `previews/`). `python3 anim_scripts/workshop_i18n.py` (`sync`, `todo`, `build`, `upload`) keeps the translations (`LANGUAGES`: Simplified and Traditional Chinese, Russian, Brazilian Portuguese, Korean, Japanese, Latin American Spanish) line by line from `workshop_description_short_bold.txt`: `workshop_i18n/<language>.json` maps each English line to its translation (`""` leaves it out), so `sync` adds only changed lines (as null). `upload` sets every language's title and description through RimWorld's `libsteam_api.so` with Steam running, stopping if the live English was edited on the website since the last upload; `--note <file>` also posts that file (BBCode, at most 8000 bytes) as a new change note with the English. `note <file>` posts a change note alone (the note is `SubmitItemUpdate`'s second argument; text left unset stays as it is), and `changelog [count]` prints the live notes from the public changelog page with their ids (Steam answers Python's default user agent there with 429). A note is public at once, so both show it and ask for `yes` (`--yes` skips, `--dry` only shows). The Steamworks API can only add change notes: editing or deleting one is only on the website's changelog page, logged in (2026-11-27). `python3 anim_scripts/workshop_editor.py [description.txt] [--port 8765]` serves a local editor at http://127.0.0.1:8765/: the BBCode beside a live Workshop-styled preview (the same rendering as `workshop_page.py`, checked identical), a byte count against Steam's limit, and the lines no language's memory has yet (what the next `sync` will ask for; clicking one selects it). Save or Ctrl+S writes the description, keeping the replaced copy in `previews/workshop_backups/`, and refuses if the file changed on disk since the page loaded it; an unsaved draft is kept in the browser. Then push with `sync`, fill the nulls, `build`, `upload`. Steam's limit is 8000 UTF-8 bytes, so the Russian, Korean and Japanese are condensed. Real `[url=]` links to discord.gg and github.com are accepted (2026-11-27; before then they were written defanged as `discord(.)gg`); Steam shows them through its usual "leaving Steam" link filter.

## Workshop change notes

A release's note is written from `CHANGELOG.md`'s **Unreleased** section (kept as work happens, since 2026-11-30), which is then renamed to the version. The finished notes are kept in `previews/workshop_change_notes/<version>.txt` (not in git), pasted into each note's Edit box on the Workshop changelog page (the API can't edit one). Steam draws everything before a note's first `[list]` in a dark header box, which holds the whole title, so a note is laid out as:

```
[b]0.4.0: short summary of the update[/b]
[list][/list]
[b]First section:[/b]

[list]
[*]...
[/list]

[b]Next section:[/b]
...
```

The empty `[list][/list]` right after the title line ends the header box, so the first section's heading is drawn like the later ones instead of inside the box (found by Maru, 2026-11-27). Section headings are bold and end with a colon; drop the auto-generated "Update on ..." line, as Steam shows the date. `workshop_i18n.py note`/`--note` post a new note from such a file.

## Publishing a release

`python3 anim_scripts/workshop_i18n.py publish <mod folder> --note previews/workshop_change_notes/<version>.txt [--dry] [--yes]` (2026-11-28) uploads a release through the logged-in Steam client (no password), as the game's own "Update on Steam Workshop" button does (`Verse.Steam.Workshop.SetWorkshopItemDataFrom`: title from About.xml's `<name>`, `About/Preview.png`, tags `Mod` + each supported version, the whole folder; the description untouched), with the note as the change note instead of the game's "[Auto-generated text]". `publish_check` stops first unless: the folder's PublishedFileId is this item, its `<name>` is `TITLE`, its modVersion is the note's (`[b]X.Y.Z:`), M3AT.dll has no `AutoTest` in it, and nothing development-only (`DEV_ONLY`: .git, unused, .blend, .py outside `Docs/`, symlinks...) is in it. It shows the folder's size and largest files and the note, and wants "yes". `--dry` starts the item update with Steam and sets every field but submits nothing. The game's button sets the title to `<name>`, so the name carries "(IsoRim)" since 0.4.2 (it had reset the title after `upload` set it).

## Freezes and memory

`Source/LoadTrail.cs` writes `<config>/M3AT/trail.txt` (last session's: `trail-prev.txt`) from the mod's constructor on, synced line by line so a whole-system freeze leaves it: program state and long events, load steps (`LoadTrail.Note`, with memory), a line whenever the game's memory moves `MemoryStep` or the system is low, and, when the main thread has done no frame for `StallSeconds`, what it was on, IsoRim's `CrashTrail.Report()` and every managed thread's stack from `dotnet-stack` (`~/.dotnet/tools`), also into `freeze-<time>.txt`. `./watch_memory.sh` (`--install`: systemd user service `m3at-memwatch.service`, installed) logs system, RimWorld and GPU memory every 2 s to `~/.local/state/m3at-memory/`. The machine has no swap: filling memory freezes it for minutes rather than killing the game.

## Root shell scripts

- `./export_model.sh`: re-exports `Models/chibi` from the saved .blend (`dev_notes/clips.md`), output filtered to the `SKIN`, `GARMENT`, `FIT`, `EXPORT` and `WARNING` lines; `--fit` passed on.
- `./apply_face.sh`: writes its `FACE_SPAN`, `FACE_EYES`, `MOUTH_ZOOM` and `MOUTH_RAISE` into the exporter and `FaceLayers.cs`, re-exports and rebuilds.
- `./backup_rig.sh`: copies the rig, `Models/v2body.blend`, to `~/Backups/v2body/` when changed (until 2026-12-04 `Models/pawnHumanRig.blend`, to `~/Backups/pawnHumanRig/`, kept) (`--install`: systemd user timer `pawn-rig-backup.timer`, every 10 minutes).

## Running C# outside the game

Maths-only code (ragdoll solver, skinning, garment and holster placing) can run outside the game. RimWorld 1.7 is a self-contained .NET 10 app whose `UnityStubs.dll` implements `Vector3`, `Quaternion` and `Matrix4x4` in plain C#; only .NET 8 is installed system-wide, so a harness runs on the game's own runtime. Kept harnesses: `anim_scripts/hairbuild/` (`dev_notes/hair.md`), `anim_scripts/garmentfit/` (`dev_notes/apparel.md`) and `anim_scripts/rigcheck/` (the rig's helper bones against Blender, `dev_notes/body_v2.md` "In the game"). What works:

- A csproj compiling `Source/*.cs` plus a `Test.cs` (may be a `partial class SkinnedFigure` for private access), with the mod csproj's references and `<AssemblyName>RimWorld</AssemblyName>`, `OutputType Exe`, `UseAppHost false`, `GenerateRuntimeConfigurationFiles false`.
- A scratch folder of symlinks to every file of the RimWorld install except `RimWorld.dll` (the harness's) and the `RimWorld` launcher, which must be copied: a symlinked one can resolve back to the real install and start the game.
- IsoRim and Harmony loaded from their Workshop folders by an `AssemblyLoadContext.Default.Resolving` handler in `Main`.
- The chibi read with the private `ReadMesh`/`ReadAnim` rather than `Load` (which wants the garment textures), and `faceFrom = null` before `NewPosed`. Posed meshes can be written as OBJ and rendered with Blender's Workbench.

## Compatibility page

`anim_scripts/compat_html.py` writes `Docs/Compatibility.csv` as one self-contained web page, `previews/compatibility.html` (not in git; another path as its argument): a tally of every mod by support level, a search box, a table per category (stacked on phones). The CSV is the one list; the page is only a view of it, so it is regenerated, never edited. Maru switches between three Claude accounts and artifacts don't carry across them, so the page is opened locally or republished from whichever account is in use (2026-11-26: published as artifact "M3AT Mod Compatibility" on one account).

## Posing the v2 rig from clips in Blender

- `anim_scripts/forearm_twist/pose_all.py` (every clip frame in under 30 s, every bone's world move and the skinned body) and `anim_scripts/devlog/render_pose_compare.py` (pictures of chosen frames; `cache_anim.py` makes its `clips.npz` from an `anim.txt`) pose the clip bones by world turns through `arm_aim`. **Set the rotation mode of the clip bones only**: the rig's driven helpers (`arm_roll`, `fore_free`, `fore_roll`, `arm_hinge`, `arm_mid`) take Euler turns, and turned to quaternions their drivers write to a channel nothing reads. `render_pose_compare.py` did that to every bone until 2026-12-04, so its pictures showed the arm with no roll sharing (the forearm wrung between its middle ring and the wrist); fixed. `pose_all.py` was always right.

### Wireframe videos comparing rigs (2026-12-04)

One command, `anim_scripts/devlog/compare_rigs.sh`, makes side-by-side videos of clips on two or more rig files, posed from one exported `anim.txt`: the body shaded with its wireframe over it, the work tool in the hand, one camera held for each clip, at game speed (looped twice) and a quarter of it (`_slow`). Used to judge the arm roll prototype (`autotest-videos/wire_compare/`, `wire_cap30`/`wire_cap50`).

```
anim_scripts/devlog/compare_rigs.sh Models/unused/chibi_current/anim.txt autotest-videos/cmp \
    work_pickaxe:-40:12,work_axe:-35:12,read:40:15,draw_hip_L_handgun:30:10 \
    current=Models/v2body.blend prototype=Models/unused/v2body_rolltotal.blend
```
- **Old body against new (2026-12-04):** a rig given as `label=file.blend@anim.txt` plays its own bake, so the v1 rig runs its own export (`old=Models/unused/pawnHumanRig_v1_body_2026-12-04.blend@Models/unused/chibi_v1_2026-12-04/anim.txt`; the script finds the v1 rig has no `arm_aim` and poses its upper arm itself, and with no `rig.txt` beside that export takes the scale from the head bone's height). A clip's fourth field `full` (`work_crouch:70:8:full`) frames the whole figure, for knee clips. Devlog set: `autotest-videos/devlog_v1_v2/` (wave, dress_head, melee_smash, read, work_crouch, work_research_floor, eat_sit, pool_climb, the poses of `compare_bodies.py`'s stills, and `reel_slow.mp4` joining the slow ones).
- **Devlog stills of the old body against v2 (2026-12-05, `previews/devlog_2026-12-05/`):** `compare_bodies.py` (clip frames) and `compare_basic_poses.py` (plain poses) take other files from the environment (`OLD_BLEND`, `OLD_CLIPS`, `V2_BLEND`, `V2_ANIM`, `POSES`, in each one's header); the basic poses take per-shot settings (`thigh`, `shin`, `lift`, `both`, `bend`, shape `keys`, a close-up's `bone`/`at`/`scale`) and `LABELS` ("Before,After"). That set used the old body with its own last bake (`cache_anim.py` of `Models/unused/chibi_v1_2026-12-04/anim.txt`) against the new-head file `Models/unused/v2body_noneckhead_2026-12-05.blend` with the installed bake. Frames were picked by `anim_scripts/devlog/scan_clipping.py` (Blender; every clip frame, a few seconds per thousand frames run six at a time): per side, how deep the forearm and hand sink into the trunk, legs and head (nearest-point depth, kept only where three rays agree it is inside; a hand resting on a thigh scores a little). Its biggest old-against-v2 differences were the overhead rifle-butt strikes, `dress_head`/`dress_over`/`dress_belt`, `read` and `read_show`, `melee_slash~2`'s wind-up; the collar turn (shoulder against `spine.003`) picked out `work_crouch`, `work_tame_kneel` and `work_stir_crouch` (59 degrees on the old bake, about 25 now). Render from the export as installed, cached afresh (`cache_anim.py`): an earlier bake of the same day (00:31) still had the researching clips' collars uncapped (20-24 down, 29-35 forward) and drew them hunched, while the 13:28 one has them at the cap (8 down, 18 forward); the final set used it and `Models/v2body.blend`, by then the new-head file. A pose's sixth field in `compare_bodies.py` adds `keys` (body shape keys) and `clip_v2` (the clip the v2 side plays instead, as `idle_m` for men; the old export has one idle). `anim_scripts/devlog/regroup_pairs.py <out.png> <pair.png>[:tag] ...` lays the pairs out two to a row with both befores on the left and both afters on the right (Maru's layout), a tag such as M or F drawn on both cells. Look at each pick: the v2 body has its own touches (`melee_slash~2` frames 5 to 8, the off hand on the chest; `dress_head` 30).
- **Clips:** names as in `anim.txt`'s `clip` lines, each with an optional `:az:el` camera (degrees round the figure, 0 from its front, + toward its own left; degrees down from level). The camera is fitted once per clip to the figure from the hips up over a sample of its frames, so it stays still and the arms fill the picture.
- **Rigs:** `label=file.blend`, as many as wanted, left to right. To compare a rig change, make it as a script that writes a copy (as `anim_scripts/forearm_twist/roll_total.py` does) and give both files; to compare clip changes on one rig, export each into its own folder (`OUT=<folder> ./export_v2.sh`, or `export_frames.py -- <folder>`) and run the script once per `anim.txt` on the same rig, then put the two videos side by side (`ffmpeg -i a.mp4 -i b.mp4 -filter_complex hstack out.mp4`).
- **What it shows:** every helper bone worked out by the rig's own constraints and drivers, as the game's `RigProgram` does them (they match within 0.00001 cells), so the skin bends as in the game. **Not shown:** weapons (placed by `WeaponModels`/holsters, not anim.txt), the face (the game draws it on; the bare head reads as the back of the skull when lowered: check the side before re-rendering), garments, and what the game adds while drawing (arms kept clear of the trunk, `SupportHand` grips, hem pins, IK reaches).
- **Picking a camera:** many work clips turn the whole figure. To find the side that shows a limb at a given frame, render that frame from eight sides with `render_pose_compare.py` (a `shots.json` of `{"name", "clip", "frame", "az", "el"}`, `az` every 45) and pick from the sheet.
- **Parts:** `cache_anim.py <anim.txt> <clips.npz>` (each clip bone's world turn per frame); `render_clip_compare.py` (Blender, one clip on one rig: `-- <clips.npz> <anim.txt> <clip> <out> [az el [step]]`, writes `<clip>_NNN.png`; the tool from the `tool` line for `work_<kind>` (or `read`), its OBJ from this mod's `Models/` then IsoRim's, read with z mirrored as IsoRim loads it, at `hand x place`); ffmpeg `hstack` with `drawtext` labels. Speeds come from the clip line (frames over game seconds; clips not on the clock as 1.5 s).
- **Numbers to go with the pictures:** `forearm_twist/pose_all.py` poses every clip frame on a rig file in about 25 s and saves every bone's move, for counts such as ring spins and wring across all clips (dev_notes/body_v2.md, "Roll read whole").
