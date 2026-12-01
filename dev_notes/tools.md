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
- `./backup_rig.sh`: copies `Models/pawnHumanRig.blend` to `~/Backups/pawnHumanRig/` when changed (`--install`: systemd user timer `pawn-rig-backup.timer`, every 10 minutes).

## Running C# outside the game

Maths-only code (ragdoll solver, skinning, garment and holster placing) can run outside the game. RimWorld 1.7 is a self-contained .NET 10 app whose `UnityStubs.dll` implements `Vector3`, `Quaternion` and `Matrix4x4` in plain C#; only .NET 8 is installed system-wide, so a harness runs on the game's own runtime. Kept harnesses: `anim_scripts/hairbuild/` (`dev_notes/hair.md`) and `anim_scripts/garmentfit/` (`dev_notes/apparel.md`). What works:

- A csproj compiling `Source/*.cs` plus a `Test.cs` (may be a `partial class SkinnedFigure` for private access), with the mod csproj's references and `<AssemblyName>RimWorld</AssemblyName>`, `OutputType Exe`, `UseAppHost false`, `GenerateRuntimeConfigurationFiles false`.
- A scratch folder of symlinks to every file of the RimWorld install except `RimWorld.dll` (the harness's) and the `RimWorld` launcher, which must be copied: a symlinked one can resolve back to the real install and start the game.
- IsoRim and Harmony loaded from their Workshop folders by an `AssemblyLoadContext.Default.Resolving` handler in `Main`.
- The chibi read with the private `ReadMesh`/`ReadAnim` rather than `Load` (which wants the garment textures), and `faceFrom = null` before `NewPosed`. Posed meshes can be written as OBJ and rendered with Blender's Workbench.

## Compatibility page

`anim_scripts/compat_html.py` writes `Docs/Compatibility.csv` as one self-contained web page, `previews/compatibility.html` (not in git; another path as its argument): a tally of every mod by support level, a search box, a table per category (stacked on phones). The CSV is the one list; the page is only a view of it, so it is regenerated, never edited. Maru switches between three Claude accounts and artifacts don't carry across them, so the page is opened locally or republished from whichever account is in use (2026-11-26: published as artifact "M3AT Mod Compatibility" on one account).
