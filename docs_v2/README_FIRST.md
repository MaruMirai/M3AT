# V2 versions of the modding guides (drafts, not shipped)

Drafts of every shipped guide, rewritten for M3AT's second body (V2: `Models/v2body.blend`) and the loop-cut garment
system, ready to copy over the shipped ones when V2 is released. Written 2026-12-03 at Maru's request.

| Draft | Replaces (in the mod's folder) |
| --- | --- |
| `AGENTS.md` | `AGENTS.md` |
| `Docs/README.md` | `Docs/README.md` |
| `Docs/Apparel.md` | `Docs/Apparel.md` |
| `Docs/Loops.md` | (new) |
| `Docs/AGENTS.md` | `Docs/AGENTS.md` |
| `Docs/Methods.md` | `Docs/Methods.md` |
| `Docs/GeneParts.md` | `Docs/GeneParts.md` |
| `Docs/RacePacks.md` | `Docs/RacePacks.md` |

Not redone: `Compatibility.csv`/`.md` (not guides; keep them current as usual), `Docs/Examples/` (check they still load
on V2; the arm plates may need exporting again).

**The drafts describe things that don't exist yet.** Before they ship, the release has to deliver the list below, or
the drafts have to be cut back to match what did ship. Search the drafts for the names here.

## What the drafts promise (the release checklist)

The modders' loop tool. The drafts describe it as `Docs/Tools/m3at_loops.py`, run as
`blender -b --python <M3AT>/Docs/Tools/m3at_loops.py -- --m3at <M3AT folder> --lib <folder> <command> ...`
(Windows has no bash, so no `lg.sh`). It is `anim_scripts/loop_garments/` ported to run on the shipped files
(`Models/chibi/skin.txt`, `anim.txt`, `rig.txt`) instead of `Models/v2body.blend`, the way the garment kit imports
the body:

- [ ] Commands as `lg.sh loop`'s: `list`, `show [--rings] [--brief]`, `rings`, `place`, `move`, `set`, `path`, `even`,
      `add`, `remove`, `copy`, `rename`, `delete`, `--dry`; plus `build <out> [garment ...]` and
      `try <garment ...> [--with ...] [--set ...] [--room ...] [--posed-views ...]`.
- [ ] `build` writes `garment_<Name>.txt` straight into the given `M3ATgarments` folder (the format Apparel.md
      gives, with the `body` line), not .glb files; `defs` from the garment's entry.
- [ ] Two libraries: M3AT's own, shipped as `Docs/Loops/loops.json` and `Docs/Loops/garments.json` (read only), and
      the modder's in `--lib`, read on top: their loops and garments add to or replace M3AT's by name, and `like` can
      name one of M3AT's garments.
- [ ] Coats and skirts (`skirt` blocks) build without Blender's rig file: `make_duster.py --spec`'s skirt from the
      shipped body.
- [ ] Skirt masters: Maru's tubes (`Models/bases/skirts/*.glb`) shipped as `Docs/Loops/skirts/`, or `master` taken
      out of `Docs/Loops.md`.
- [ ] `try` without the repository's pose data: the poses (`Models/unused/night_weights_data/poses.npz`) shipped
      with the tool, or the pictures made from the shipped clips (`anim.txt`). It needs numpy and Pillow in
      Blender's Python (both are there in Blender 4.2+; check).
- [ ] `try`'s "before" is M3AT's own garment of that name from `Models/chibi`.
- [ ] **Units in cells** everywhere a modder types a distance (`move --up`, `offset`, `meet`, `open_width`, `--room`,
      `at`'s x and z), not rig units: the repository's tool works in V2 rig units (about 23.7 to a cell). Loops.md
      gives the duster's and the ankle's numbers already turned into cells (`open_width` 0.063, `meet` 0.0063).
- [ ] `learn <garment file> name=top|bottom|side|N`: `learn_loops.py` on a shipped-format garment (.txt or .glb).
- [ ] **Other lines pass through:** any key of a garment's entry that isn't the tool's own (`tint`, `hide_hair`,
      `groups`, `texture`, `genes`, `colour_from`, `colour`, ...) is written into the garment's file as it is. Loops.md
      (garments.json table) and GeneParts.md (gene parts cut with loops) rely on it. A `texture` on a loop-cut garment
      needs UVs of the garment's own (they are the body atlas's now).

The rest:

- [ ] **The kit poses V2's helper bones.** The kit builds `M3AT_Rig` from `anim.txt`'s bones; V2 adds 34 deforming
      helper bones that the game turns from `rig.txt` (`Source/RigProgram.cs`). Without the same in the kit, a
      garment posed in Blender doesn't bend as it does in the game (elbows, knees, shoulders). Apparel.md says it does.
- [ ] **`BODY_GENERATION` raised to 2** (`anim_scripts/export_frames.py`), so every V1 garment is flagged in the
      log. Apparel.md's "When M3AT's body changes" says so.
- [ ] **Triangle counts** in Apparel.md ("Keep it low poly") and Docs/AGENTS.md: the drafts give the V2 loop set of
      2026-12-03 (shirt about 330, trousers about 260, jacket about 480, duster 588, long dress 542, body 1,008 plus
      the head's 334). Take them from the shipped garments, and the budget examples from the game's own budget
      (`Source/GarmentBudget.cs`).
- [ ] **Bones:** the drafts say V2 keeps V1's bone names but `thumb.L.001`/`thumb.R.001` (gone: the thumb is one bone),
      and adds the helper bones listed in Apparel.md's Settings reference. Check against the shipped `anim.txt`, and
      say what a V1 garment with own weights on `thumb.*.001` gets (map it to `thumb.*` at load?).
- [ ] **"We mean to keep this body"**: Apparel.md and README.md say V2 is meant to change much less than V1 did.
      Maru to confirm the wording before it ships.
- [ ] **The pack report** (`Source/PackReport.cs`) and the over-budget log line (`Source/GarmentBudget.cs`) point at
      "Approach 2: the body's own faces" and "Approach 1: retexture". The drafts keep those numbers, with loops as
      Approach 2's first way; update the wording to mention loops (`m3at_loops.py`).
- [ ] **Headless face garment** (`Docs/Tools/m3at_headless_garment.py`, by bones): still works on V2 (helper bones'
      faces?), or point it at loops. The drafts keep it as the quick way and say loops are better.
- [ ] `Docs/Tools/m3at_garment_kit.py`'s Open limbs/Close limbs and Capture frame on the V2 rig.
- [ ] **A pack's body replacement made on the first body is left off with a log line** (RacePacks.md says so); and
      the head is unchanged in V2 (RacePacks.md tells packs their ears and tails usually still sit right; it was 334
      triangles in both on 2026-12-03, but check the shapes).
- [ ] Apparel.md's "Select Loop picks a whole ring ... round the neck, the upper arm, the elbow, the wrist, the waist,
      the hips, the thigh, the knee and the ankle": check those rings are in the shipped body.
- [ ] Apparel.md says retextures' images were painted for the old garments' layout and many need repainting: true if
      M3AT's garments are remade for V2 (they are, with loops).
- [ ] RacePacks.md: the body-replacing packs (Milira 3D, ...) break on V2; the drafts say so. Check the Compatibility
      rows at release.
