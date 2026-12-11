# Hand-made hair kit: handoff (2026-12-09)

For a fresh session continuing the kit. Read this, then `dev_notes/hair.md` from "Making it look hand-made" to the end
(the kit's sections: the prototype, "Planned locks", "Mass", "Tips", "Tails and buns"), then `mass.py` and `kit.py`.

## The goal (Maru)

Every installed hairstyle, from any mod, re-made in 3D so it **looks hand-modelled** (clean toon locks, smooth
shading, clean points) **and matches its sprites as closely as possible**: silhouette, the size, shape and
direction of the locks, where the hair parts, how it flows. Maru's words, in order:
- "more faithfully replicating the looks by matching the size, shape and direction of the locks"
- "the following of the hair direction ... AFU F40 [labelled F41 on a sheet]: you can tell it's the centre parting with
  the hair coming down the sides from the part, and the shading"
- "it will need to be low poly eventually ... the whole bulk of the hair merged to one mass with the strands drawn by
  shading, and the locks only separate out where they do so on the sprites"
- "I wouldn't mind going slightly higher poly if it looks better. Even the decimated current styles tend to be
  somewhat high" (the game's cut hull is ~1.6k triangles). **Budget: about 1,500-2,000 triangles a style, tails
  included**; spend them where they show (hems, tips, the silhouette), not on flat areas.
- Earlier: the parts are our own shapes; no mod's art is copied into the mod (sprites only say where hair is; colours
  may be sampled from the player's loaded sprites at build time, as the hull builder already does).

## Where it stands

Offline only (Python + Blender), nothing in the game's C#, nothing committed. Newest (night 2026-12-09/10, not judged by
Maru): **`mass2.py`**, `mass.py`'s mass plus additions, each a switch (`MASS2_OFF=name,...`, default `trim,bake` off):
`backfix` (kit.py's back sprite was read mirrored: `kit.BACK_FIXED`), `bound` (`plan2.py`), `arttails` (tails, drills,
braids, buns from the art the mesh misses: `arttails.py`), `under` (`under.py`, replaces the coarse cap), `fit` and
`below` (`fit.py`: the outline stretched onto the art's), `spikes` (`spikes.py`), `wind`; `trim` and `bake` (`bake.py`)
tried and off. `score.py` measures silhouettes against the sprites (IoU per view): over 390 styles the game's hull 0.70,
`mass.py` 0.67, `mass2.py` 0.78. Median 1,323 triangles, 7 styles over 2,000. `fallback.py` lists the 15 styles the
kit fits worse than the hull (ghouls, saurid frills, Elder, Gloomy's loss...): `KIT_FALLBACK=<list> install_test.py`.
Detail: `dev_notes/hair.md`, the kit's "Night of 2026-12-09/10". Pictures: `previews/hair_kit/review.html` (top).

Seen and liked by Maru: the planned locks ("Nice start"), then the mass ("Thank you. Nice."). Not yet judged: mass2.py,
the per-lock rounded shading in the game.

Known faults (sheets: `previews/hair_kit/sheets_night/`, overlays: `score.py --pics`):
- Side view weakest (IoU 0.72; front 0.76, back 0.87). Close up in the game the hair is bulkier than the hull (fitted to
  the art's outline with its ink, then the game draws its own outline: try `fit.FIT_INK` 3-4).
- Tails as tubes: twinB's tops lean out like horns where the art draws the ties standing up; side-on in the game they
  are big sacks; long side locks made tubes look like sausages. Tubes have no ribbon or tie colour.
- Spiky crests (Mohawk's comes out a bun); big puffs (AFU F09) come out boxy from the fit's stretch.
- Dreadlocks (F24, F42, M15, vanilla Locks) and textured styles (M13's braid grid, M14's curls) are plain hair: their
  character is in the drawn texture. `bake.py` brings the art's darks but as smudges; a per-style line density did not
  pick these styles out.
- No colour from the art by default (bake off): two-tone styles, ribbons, bows, headbands lost.
- Balding styles (Elder) get a full crown (left to the hull by the fallback).
- Parting detection ~85% right (`partgrid.py`); fringes drawn long hang heavy over the eyes.

## How to run it

The hull builds were in a scratchpad and are gone: rebuild them first (~15 min for all 426 styles):

```
W=previews/hair_kit/work      # not in git; keep everything you make under previews/hair_kit/
python3 anim_scripts/hair_kit/styles.py $W/styles.tsv
anim_scripts/hair_kit/build_hulls.sh $W/styles.tsv $W/hulls            # optional 3rd arg: a grep pattern
ls $W/hulls | sed -n 's/\.full\.txt$//p' | xargs -P 10 -n 4 python3 anim_scripts/hair_kit/mass.py $W/hulls $W/mass0   # before
ls $W/hulls | sed -n 's/\.full\.txt$//p' | xargs -P 9 -n 4 python3 anim_scripts/hair_kit/mass2.py $W/hulls $W/mass2  # ~10 min
python3 anim_scripts/hair_kit/score.py $W/hulls score.tsv hull=$W/hulls before=$W/mass0 after=$W/mass2 [-- <id> ...] [--pics dir]
python3 anim_scripts/hair_kit/fallback.py score.tsv hull after $W/fallback.txt
python3 anim_scripts/hair_kit/front.py $W/hulls out.png before=$W/old after=$W/mass -- <id> ...   # big front + 3/4 views
python3 anim_scripts/hair_kit/compare.py $W/hulls $W/mass $W/sheets --per 10                   # all styles, 5 views
python3 anim_scripts/hair_kit/partgrid.py $W/hulls parts.png [0-7]                             # parting detection
```

Ids are `<source>__<defName>` (e.g. `2020779666__AFUhairF40`, `2895002564__twinB`, `Core__Bob`). A good test set
covering the faults: AFUhairF40, F39, F69, F29, F25, F24, F42, M03, Wolfein_Hair_1, Core__Bob, Mop, Long, Ponytails,
Pigtails, Spikes, Mohawk, Locks, 2895002564__ponyA, longC, longA, twinB, twinC, tailD, wlof2, 2817638066__MRHair_10.

In the game: `python3 anim_scripts/hair_kit/install_test.py $W/styles.tsv $W/mass previews/hair_kit/testmod`, then
`M3AT_FACET=0 M3AT_ADD_MODS="klr.gloomyhairmk2forked jintuzilamian.hairstyle.afuwomenshairstyles marumirai.m3athairkittest=previews/hair_kit/testmod" ./autotest.sh flarehair --stills --out <folder>`
(`fringe` is another scenario with front views). Pawns there have dark hair; `M3AT_HAIR_COLOUR=r,g,b` may lighten it.
The log line `hair for the chibi from M3AT Hair Kit Test` says the kit hair was used.

## Approaches worth trying (do as many as help; measure each)

1. **A score.** (Done 12-10: `score.py`, IoU only; the per-style search of numbers is not done.) Rasterise a kit mesh into each sprite's own space (kit.Sprites maps a place to a pixel, as
   HairBuilder's ToSprite) and score its silhouette against the sprite mask per view (IoU, plus how far the hem's tips
   land from the art's). Use it for before/after on all styles and a worst-first list, and to fit per-style numbers
   (gravity, how far out the mass sits, overlap, notch heights) by a small search. Judge by eye as well: Maru judges
   pictures, not numbers.
2. **The art's inner lines as the direction field.** (Done 12-10: `flow.py` field, `comb.py` on in mass2; see dev_notes/hair.md "lock direction from the art's inner lines". Partings under top knots still missed.) A structure tensor of the sprite's lightness inside the hair (the
   outline ink excluded) gives the strand direction per pixel in each view; bend the strips' paths to follow it, and
   put lock separations/grooves where the art draws strong inner lines, not only at hem notches.
3. **Match the drawn outline**, ink included (done 12-10: `fit.py`, the biggest gain): let the mass sit out to the art's outer edge (the hull is narrower).
4. **Spiky tops** (started 12-10: `spikes.py`, small cones at outline peaks; crests not right): plan tips on the top and side edges too (locks pointing up and out from the crown).
5. **Tails, drills, braids, buns** (done 12-10 as tubes and buns from the art: `arttails.py`; braids keep the art's bulges, no spiral drills): low-poly strip bundles following the tail's spine; braids as a chain of
   lobes where the sprite's tail outline bulges regularly; drills as a spiral; check twinB, tailD, MRHair_10.
6. **Dreadlocks** (not tried; the bake shows the art's ropes only as smudges): tubes from the scalp where the art is many thin rope shapes.
7. **Colour from the art** (tried 12-10: `bake.py`, off; atlas tile per strip works, sampling 2D art onto our 3D smears): sample the sprites into the texture (per strip or per vertex) so two-tone styles and
   ribbons/bows/headbands keep their colours; maybe accessories as their own small parts.
8. **Parting detection** (redone 12-10: `parting.py`, 77% right on the mod styles by `partscore.py` against `partings_truth.tsv`; misses grey wedges and faint short lines, false on some spiky/dread styles): use the back and side sprites too.
9. **Looks**: tip darkening, a highlight ring that follows the flow, how strips meet the face (fringe kept off the
   face with a little depth), the crown whorl point.
10. **Polygon budget**: within ~1.5-2k, try more rows in the hem/tip region and more lines across wide locks.

## Rules

- Work in `anim_scripts/hair_kit/` (new files are fine) and `previews/hair_kit/`. Don't change `Source/` (other
  sessions build and test the game at the same time) or `HairBuilder.cs`'s builds; the C# port is later.
- Games only through `./autotest.sh` (it waits on the lock); keep runs short; never build plainly while a game runs.
- Keep `kit.py` working (mass.py builds on it); prefer new modules or switches over rewriting what works.
- Record the method and findings in `dev_notes/hair.md` under the kit (a dated subsection of your own) and update the
  review page (`previews/hair_kit/review.html`, newest section at the top) with before/after pictures.
