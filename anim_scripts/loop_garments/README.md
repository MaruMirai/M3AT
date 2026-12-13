# Loop-cut garments: a guide for agents (and people)

Clothes for M3AT's V2 body (`Models/v2body.blend`) are cut out of the body's own surface along **loops**: closed
curves round the trunk or a limb, which become the garment's hems. A garment is a line of JSON naming its loops; a loop
is a few control points stored on the skeleton's bones, so the same files cut any body built on these bones. Everything
here runs from the command line, and every result can be looked at as pictures.

Read this whole page before you start. Background and history: `dev_notes/garment_scripts.md`, "Loop-cut garments".

## The commands

All through `anim_scripts/loop_garments/lg.sh` (run from anywhere):

| Command | What it does | Time |
|---|---|---|
| `lg.sh loop list` | every loop: points, mirrored or round the middle, settings, garments using it | 2 s |
| `lg.sh loop show <loop> [--rings] [--brief]` | its points, its hem, where the hem landed, the garments cut on it | 2-4 s |
| `lg.sh loop rings <loop>` | the body's own edge rings near the loop, and the `slide` that reaches each | 3 s |
| `lg.sh loop place <new> <bone>:<share> [--tilt d] [--side d] [--points n] [--snap s]` | a new loop, sliced round the body there | 3 s |
| `lg.sh loop level <loop>` | redraw it as a horizontal ring at its mean height (dips and corners go; settings kept); `place ... --level` places one so, not square to the limb | 3 s |
| `lg.sh loop move <loop> <points> --up d` (or `--x/--y/--z d`) | move points, back onto the skin | 3 s |
| `lg.sh loop set <loop> <points\|all> snap=<0..1> corner=<0\|1>` | a point's own snap or corner (`snap=` removes it) | 3 s |
| `lg.sh loop path <loop> snap=.. slide=..` | the loop's settings (below; `key=` removes one) | 3 s |
| `lg.sh loop even <loop> [n]`, `add <loop> <i>`, `remove <loop> <points>` | respace, add or remove points | 3 s |
| `python3 anim_scripts/loop_garments/loop_sheet.py <out.png> [loop ...]` | a sheet of every loop's hem on the body (front, left, back, right), grouped, with its garments | 60 s |
| `lg.sh loop smooth <loop> [points] [--times t]` | round the drawn curve (bumps and flat-bottomed corners) without shrinking it; corners stay | 3 s |
| `lg.sh loop copy / rename / delete ...` | (rename also renames it in garments.json) | 2 s |
| `lg.sh try <garment ...> [--with Pants,BasicShirt]` | build, then draw at rest and posed, with checks | 15-40 s |
| `lg.sh build <out folder> [garment ...]` | build garments (every one, if none named) | 90 s for all |
| `lg.sh editor` | the loop editor in Blender's window (for people) | |

Add `--dry` to any `loop` command to see the result without writing anything: **the fast way to iterate on a hem**
(2-4 s, against 15-60 s for `try`); `try` once the numbers look right. Points are numbered as `show` lists
them; give several as `1,2,5` or `3-6`. `RIG=<.blend>` uses another body.

## Work in a copy

**Never edit the real `loops.json` and `garments.json` unless you were asked to.** Copy them to a folder of your own
and point `LOOP_LIB` at it. Every command reads and writes there:

```
mkdir -p Models/unused/agent_work/<you>/lib
cp anim_scripts/loop_garments/{loops,garments}.json Models/unused/agent_work/<you>/lib/
export LOOP_LIB=$PWD/Models/unused/agent_work/<you>/lib
```

Build into folders under `Models/unused/` (that folder isn't in git). Never write into `Models/garments/` (the
garments the game uses now; many of them are hand-edited and not in git) or into the mod's folder. Don't edit `Models/v2body.blend`.

## Seeing what you made

`lg.sh try <garment>` prints the cut's numbers and writes, in `Models/unused/loop_try/<garment>/` (or `--out`):

- **rest.png**: each garment from the front, back, left side and front-left from above, its triangles' edges drawn.
  "before" is the same garment from the last full build (`Models/unused/v2_loop_garments_2026-12-04`; `--against <folder>` another), "try" yours.
- **posed.png**: a stride, sitting, arms up, elbows bent, crouching and running, each from the front and the back,
  cropped to the garment. **Red is skin that the garment covers at rest, showing through in that pose**: a little at
  the hems is normal; red patches inside the garment are not. `--with Pants,BasicShirt` dresses the figure in those
  first (for a coat or a vest); `--poses` picks others (`try.py` lists them); `--key Hulk` shows a body shape.
- **worst.png**: the three poses where it shows the most skin (by qa.txt), from the front, back and both sides.
- **qa.txt**: per garment, mesh checks (`<5`/`<10`: triangles with an angle under 5 or 10 degrees; `over2`: edges
  with more than two faces; `turned`: faces turned over), how far it stands off the skin, and **body through**: the
  worst poses' area of skin showing through (rig units squared, as seen; under about 0.3 is little, over 1 is a
  problem), and **holes** (gaps where you would see through the garment). `w` is the most any vertex's weights
  differ from the body's under it (0.5 or more: part of it moves with the wrong bone). The thin triangles' places
  and the loops that cut them are in `build.txt` (`thin triangle ... cut by`). `over all 28 poses:` sums both over every
  pose: one number each to compare two tries by (the worst three alone are noisy).

**`--with` is for garments worn under the one you try** (a coat `--with Pants,BasicShirt`): they are drawn under
it, and their skin-showing marks mean its cover. Don't put a garment that goes over it there (socks `--with Pants`
draws the trousers' cover of the socks as red). qa.txt measures each garment alone. `build.txt` has each hem's
numbers from the build (off the line, zigzag, where it landed).

Options: `--room 4` (more of the body round the garment in every picture: the knee below shorts, the ankle below
trousers; `--room whole` the whole figure), `--views` and `--size` (rest.png's views and height), `--posed-views front,left` (posed.png's; `left` is the
figure's left side), `--poses`, `--key`, `--with`, and **`--set Garment.key[.key]=<JSON>`** to try a change to a
garment's entry without editing the library (`--set Duster.skirt.thigh=[1,0.8] --set Duster.skirt.knee=0.3`;
several allowed; it builds from a copy in the out folder). Compare variants by trying each into its own `--out`.

Red that isn't a fault: an open coat's edges show the garment under it red where the coat parts (the front of
trousers under a duster); shins below a short hem when sitting; a sliver along a hem in a hard bend.

Read the pictures (your file reader shows PNGs). Hems are **pinned** in the game and in these checks: a hem point on a
body edge follows that edge exactly however the joint bends. So a hem may run across the middle of the body's long
triangles; it doesn't have to sit on one of the body's rings to keep from sinking.

## garments.json

One garment a line. Keys:

| Key | Meaning |
|---|---|
| `layer` | `OnSkin` (0.1 off the skin), `Middle` (0.2), `Shell` (0.3), `Webbing` (0.4), in rig units: what it goes over |
| `offset` | its own distance off the skin instead, in wearing order: socks 0.04, shoes 0.06 (under the trousers' 0.1, which go over their tops), tights and stockings 0.08, boots 0.2 (over the trousers) |
| `loops` | the loops that are its hems: neck, waist, sleeves, legs... |
| `seeds` | where the garment is: a bone whose middle is inside it (`spine.002` for a top, `thigh.L`, `thigh.R` for trousers, `foot.L`, `foot.R` for shoes), or `"bone:share:side"`, the skin at that share along the bone on that side (front, back, left, right, up, down), for a band between two loops that no bone's middle is in (`"spine:0.8:left"`). It says which side of each loop to keep: a seed outside the band keeps the wrong side (a skirt band seeded on `spine` took both legs) |
| `lift` | `true`: its hems stand a little further out, for a top worn over trousers |
| `rings` | `["trouser_cuff"]`: loops it is only creased along, not cut off at: its triangles split along that loop's hem, both sides kept (the shoes, so the trousers' cuff lies on a ring of their own) |
| `meet` | `{"ankle": 0.15}`: hem points on that loop stand at that offset, so two garments cut on one loop meet edge to edge. No garment uses it now: the trousers once met the shoes this way, and since 2026-12-12 have their own loop (`trouser_cuff`) a little below the shoes' top, the shoes going over the cuff; overlap an outer garment rather than meeting it |
| `like` | `"Jacket"`: take that garment's entry and change only what this one gives |
| `defs` | the RimWorld apparel defNames it is drawn for, if its name isn't the game's own garment name |
| `top_only` | a top other garments are cut from, not built on its own |
| `skirt` | a coat, robe or skirt hung from its loops, or a dress made from a skirt master (below) |
| `frills_on` | `"CollarShirt"`: made from that garment by `make_formal_shirt.py` (the jabot and cuff frills), after it is cut, in the same run or already in the out folder (`ShirtRuffle`) |
| `for` | a note for people; ignored |

### Coats, robes and skirts that hang

A `skirt` block without `master` hangs a skirt from the garment's lowest loop (`make_duster.py --spec`). The top is cut
by the garment's loops as usual; the skirt drops in rings from its bottom edge to the hem, clear of both legs, weighted
from the hips to the thighs and below the knee the shins. Example (the duster):

```
"Duster": {"layer": "Shell", "loops": ["neck_collar", "coat_hip", "sleeve_long"], "seeds": ["spine.002"],
           "skirt": {"opening": "open", "open_width": 1.5, "open_low": 0.018, "hem": 0.739, "vents": {"back": 0.285},
                     "ease": 0.5, "flare": 0.7, "rings": 5}}
```

Heights follow the body: **a number is a share down the leg**: 0 the hip joint, 0.5 the knee, 1 the ankle (below 0
goes on up at the thigh's rate, past 1 on down). `{"bone": "spine.003", "at": 0.35}` is a height that share along a
bone. Keys: `hem` (needed), `opening` (`open`: open down the front, widening from the neck's V to `open_width` at
`open_low`; `v`: a V at the neck down to `open_low`, closed below; `closed`), `open_width` (rig units), `open_low`,
`vents` (`{"back": h, "front": h}`: slits up from the hem to that height, so two legs can part a closed skirt),
`ease` and `flare` (room at the hem), `rings` (rings of vertices down the skirt), `every` (2: half the columns), `hood`,
`points` (every other hem column this much lower: a jagged hem, TribalA), and the profile: `bunch` (1.6: rings packed
under the top edge), `hull` (true: each column laid over its concave outline, so the skirt doesn't kick out to the
widest hip and then hang straight) and `a_line` (0.3: past the widest hip the hem goes on out at that share of the
slope above it).
How the skirt moves: each ring's weights blend from the top edge's (the body's) toward the legs going down: `thigh`
(`[front, back]`, 0 to 1) is the legs' share at the hem (the rest stays with the hips: a low back share lets a leg
swing through the back), `curve` how soon down it comes (1 evenly, below 1 sooner), `shin` the shin's part of that
share below `knee` (a height, the knee by default; set it higher, and a heel kicked back pulls the coat's back with
it). The skirt's two sides go with their own leg; across the back (and below a vent) they blend. The bottom loop of a coat should go round the
hips (`coat_hip`): a skirt hung from the waist's hollow creases over the buttocks. A skirt alone: a narrow band
between two trunk loops with `"opening": "closed"` and a `bone:share:side` seed between them. The opening is always
down the front middle: a side slit, a wrap's off-centre overlap or open sides (a tabard's) can't be made yet.

### Dresses and skirts from a master

`"skirt": {"master": "skirtknee"}` takes Maru's hand-made skirt tube `Models/bases/skirts/skirtknee.glb` (also
`skirtmini`, `skirt`, `skirtmidi`, `skirtlong`, or a path to a .glb). With loops it is joined onto the top they cut, as
a dress; **the top's bottom loop must be `skirt_waist`** (the masters' own waist ring). Without loops it is the skirt
alone. These are the dresses' and skirts' look; a new length is a new master, made by hand.

## loops.json

```
"sleeve_short": {"points": [{"bone": "upper_arm.L", "at": [0.61, 0.55, -0.32]}, ...], "mirror": true,
                 "path": {"snap": 0.7}}
```

- `points`: control points of a closed curve, in order round the loop, about every 1.4 rig units. `at` is the point in
  its bone's frame: x and z across the bone (rig units), y the share along it (0 its head, 1 its tail). The point is
  cast from the bone's axis onto the skin, so it keeps its angle round the limb however thick the body is there. Don't
  write these numbers by hand: use `place`, `move`, `even`. A point may have `"corner": true` (a sharp turn, a V neck)
  and its own `"snap"`.
- `mirror: true`: drawn round the left limb (+x, `.L` bones) and mirrored to the right. Otherwise it goes round the
  middle and is made symmetric: moving a point moves its mirror too.
- `asymmetric: true`: round the trunk but not the same both sides (the sash's edges, over one shoulder): neither evened
  nor solved on one half, and its points move alone. `place <loop> <spine bone>:<share> --side <deg>` makes one (the
  slice tilted sideways, + higher on the figure's right). A band between two of them takes the arm on its high side:
  add `armhole` to cut it off (`Sash`). The loop editor's own moves still treat every middle loop as symmetric.
- `path`: how the hem is found. `snap` (0 to 1, below), `slide` (the whole loop moved along its bones by that share of
  their length: positive is toward the tails, down a limb and up the spine), and the raw costs `off`, `cut`, `turn`,
  `reach`, `slip`, which override what snap gives along the whole loop (a loop learnt with `"cut": 0.3` ignores
  snap's cut cost: `show` notes it; `path <loop> cut=` drops it). Leave them alone unless snap can't do it.
- `place <loop> forearm.L:0.95` slices at that share of that bone, but each point then hangs on the bone leading the
  skin under it, so `show` may list it as "hand.L -0.38 of it": the same place, measured on another bone.
- `place` refuses a name in use (exit code 1): `--replace` to place it again. `delete` refuses a loop a garment uses.
- A point hangs on whichever bone leads the skin where it is (`move` re-hangs it: a point moved down past the knee
  goes onto the shin, with a share under 0 or over 1 if it sits past the bone's end). That is how loops follow the
  body; it is fine.

## How a hem is found, and snapping

The loop's curve is laid on the skin, and the cutter picks the cheapest closed path near it made of the body's own
edges (free) and of straight steps across body triangles (each cuts a triangle, so it costs). **`snap`** says how far it
may stray from the drawn curve to run on the body's edges:

- 0: on the drawn curve, cutting whatever triangles it crosses;
- 0.3: the default: onto body edges that run right beside the curve;
- 0.7: onto a ring of edges up to about 2 units off;
- 1: onto the nearest ring, up to about 2.6 units off.

Rings are where they are, so snap works in steps: a loop stays on its curve up to some snap and then jumps a whole
ring. `show` tells you where the hem went:

```
HEM: 0 cut edges, 9 body vertices on it; off the drawn line 1.21 (most 1.59), zigzag 0.093
hem vs drawn line -1.19 (-1.57 to -0.83; front -1.01, back -1.33, outer -0.87, inner -1.41), + is toward the hip
```

That hem runs wholly on body edges (no triangle cut), on average 1.19 units down the leg from where it was drawn,
furthest at the inner thigh. `rings` lists the rings to choose from:

```
slide +0.000 (path slide=0.000):  9 vertices, hem vs drawn line -1.19 ...
slide -0.100 (path slide=-0.100): 9 vertices, hem vs drawn line +1.74 ...
```

To put the hem on the upper ring: `lg.sh loop path shorts_leg slide=-0.1 snap=1`. To keep it where drawn:
`snap=0`. **Snapping one part only:** a point's own snap blends along the curve to its neighbours, so
`lg.sh loop set hem_level 0,1 snap=0` with `path hem_level snap=1` keeps the front on the drawn line while the back
takes the ring. To move one part of a hem after it has snapped, either move those points (`move --up`) or give them
their own snap.

**A hem drawn exactly (`exact`):** `lg.sh loop path <loop> exact=1`: the loop's points are the hem's own points, each on the body edge or vertex it lies on, joined straight across the triangles between; neighbours must share a body triangle. For a hem placed point by point (the trousers' cuff). In the editor, "The points are the hem".

**Snapping each point on its own (`each`):** `lg.sh loop path <loop> each=0.4` puts every hem point that is within 0.4
rig units of a body vertex (along the body edge it cuts) onto that vertex, and leaves the rest on the drawn line; the
loop is not pulled onto a ring as a whole (`snap` is 0 unless given). Raise it and more points snap: the trousers' cuff
takes 2 vertices at 0.2, 4 at 0.4 and all 9 of a ring at 0.8. In the editor: "Snap each vertex" under the loop's
settings, the snapped ones shown green. On a narrow strap a long reach can bring two hems together (`RINGS`).

`rings` measures each ring from the line as it is drawn now; once slid, `show` measures from the slid line, so the
same hem reads less there.

**A hem lying exactly on a body ring can leave a see-through gap at its edge** (qa's `holes` at rest): the skin
triangles wholly under the garment are hidden as the game hides them, right up to the hem, and the cloth stands off
the skin, so from a low angle you look under the edge into the hidden part. A hem across triangles keeps those
partly covered triangles drawn. An agent's vest hem moved off its ring went from 0.16 holes at rest to 0. Check
`holes` when a hem sits on a ring; a hem a little off it is fine.

What makes a good hem (Maru's taste): few triangles; every garment triangle a body face or a piece of one; no slivers
(angles under 5 degrees); a hem that runs smoothly, not zigzagging between rings (`zigzag` over about 0.05 shows);
symmetric. A hem on the body's edges cuts no triangles, which is good, but not at the price of the wrong height or
shape. A hem drawn where the garment is meant to end is better than one 1.5 units off because a ring was near.

## The body

- Rig units: the figure is about 22 high (V2: about 23.7 to a map cell; `BODY` line). The figure faces -y; its left
  (`.L` bones) is +x; up is +z. In `show`, sides are front, back, left, right (round the trunk) or outer, inner, over,
  under (round a limb, drawn on the left one).
- Bones a loop hangs on: the spine `spine` (hips) `spine.001` (belly) `spine.002` (chest) `spine.003` (upper chest)
  `spine.004` (neck) `spine.005`, `spine.006` (head); limbs `upper_arm`, `forearm`, `hand`, `thigh`, `shin`, `foot`,
  `toe` with `.L`/`.R`. Heights on V2 (z): the hip joint 12.2, the knee 6.8, the ankle 1.0.
- Necklines: `place <name> spine.004:0.2` rings the neck; above about 0.4 the slice runs off the top of the body (a
  `LEAK`). A neckline that dips (a scoop, a V) is a neck ring with its front points moved down (`move <loop> <front
  points> --up -2`), a V's lowest point a `corner`; or copy one there is (`neck_shallow_v`, `neck_v`, `neck_vest`, `neck_collar`,
  `neck_jacket_v`, ...).

## Warnings in the build output

`LEAK` (a loop doesn't close round the body: its points jump across), `RINGS` (the garment's open edges aren't one ring
per loop: two hems touch, or a seed is on the wrong side), `SEEDS` (no seed inside), `UNPLANNED` (an edge cut away
from a hem), `PATH` (no hem found near a loop: it falls back to a rough cut), `EASED` (only information: the offset
was eased where faces would turn over), `SKIPPED` (a garment with a skirt, built by `lg.sh build`/`try` only).
`hem rings N (loops M)` must have N equal to M.

## Recipes

**Redo a garment.** `lg.sh try <it>` to see it now. `lg.sh loop show <each of its loops>`. Change the loops (move
points, snap, place a new one and put it in the garment's `loops`), `try` again, compare with "before". When a loop
is shared (`used by:` lists the garments), changing it changes them all: copy it (`loop copy`) and change the copy
if only one garment should change.

**A new garment.** Add a line to garments.json (often `like` another), place or copy its loops, `try`, iterate. Keep
its name the game's garment name (the defName without `Apparel_`) or give `defs`.

**A coat or long skirt.** A garment with a `skirt` block (above); `try <it> --with Pants,BasicShirt`; look at the
posed sheet for legs coming through and the skirt tearing between them (add or lower vents, more `ease`).

**Batch changes to a family.** A family is the garments sharing a loop (`loop list`): change the loop and `try` them
all at once (`lg.sh try A B C ...`). If only some should change, `loop copy` and point those at the copy. After a
full `build`, `qa.py` the new folder and `python3 qa_diff.py <old qa.json> <new qa.json>` for one line a garment;
`qa_sheet.py` draws a before/after sheet of any list of garments.

**Report back** the garments you changed, what you changed and why, the `try` pictures' paths, and what still looks
wrong. Building and judging is yours; putting garments into the game (`export_model.sh`, Models/garments) is Maru's.
