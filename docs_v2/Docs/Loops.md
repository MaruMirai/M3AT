# Garments cut along loops

The recommended way to make a garment that lies on the skin (a shirt, trousers, a vest, underwear, gloves, socks, a bodysuit) or hangs from it (a coat, a robe, a skirt, a dress). It is how M3AT's own clothes are made.

A garment is cut out of the body's own surface along **loops**: closed curves round the trunk or a limb, which become its hems (the neckline, the cuffs, the waistband, the hem). You describe the garment in a line of text naming its loops, and the tool cuts it from the body's faces and pushes it out off the skin. Because loops are stored on the skeleton's bones, not on the body's vertices, the same description cuts any body: if M3AT's body changes, you run the build again. Everything runs from the command line, and every result can be looked at as pictures, so it suits AI assistants as well as people.

Read [Apparel.md](Apparel.md) first for what a garment is, the budget and where the files go. This page is the loop tool's guide.

## Setting up

You need Blender (4.2 or newer). The tool is `Docs/Tools/m3at_loops.py` in M3AT's folder. Every command below is run as:

```
blender -b --python "<M3AT>/Docs/Tools/m3at_loops.py" -- --m3at "<M3AT>" --lib "<your folder>" <command> ...
```

where `<M3AT>` is M3AT's mod folder (for the Workshop copy, `steamapps/workshop/content/294100/3839520750`) and `<your folder>` is where your loops and garments are kept (any folder of yours; keep it with your mod's sources). Below, `LOOPS` stands for all of the line before `<command>`.

Your folder holds two files, `loops.json` and `garments.json`. Make them empty to start (`{}` in each). M3AT's own loops and garments (`Docs/Loops/`) are always read first, and yours on top: a loop or garment of yours with the same name as one of M3AT's replaces it for you, and your garments can use M3AT's loops by name. M3AT's own files are never changed.

## The commands

| Command | What it does |
|---|---|
| `LOOPS list` | every loop: points, mirrored or round the middle, settings, the garments using it |
| `LOOPS show <loop> [--rings] [--brief]` | its points, its hem, where the hem landed, and the garments cut on it |
| `LOOPS rings <loop>` | the body's own rings of edges near the loop, and the `slide` that reaches each |
| `LOOPS place <new> <bone>:<share> [--tilt deg] [--side deg] [--points n] [--snap s]` | a new loop, sliced round the body there |
| `LOOPS move <loop> <points> --up d` (or `--x/--y/--z d`) | move points (cells), back onto the skin |
| `LOOPS set <loop> <points\|all> snap=<0..1> corner=<0\|1>` | a point's own snap or corner (`snap=` removes it) |
| `LOOPS path <loop> snap=.. slide=..` | the loop's settings (below; `key=` removes one) |
| `LOOPS even <loop> [n]`, `add <loop> <i>`, `remove <loop> <points>` | respace, add or remove points |
| `LOOPS copy / rename / delete ...` | (rename also renames it in your garments) |
| `LOOPS learn <garment_X.txt or .glb> <name>=top\|bottom\|side\|N ...` | new loops from a garment's own hems (its open edges, top or bottom, or the Nth): a hem someone cut by hand becomes a loop that cuts every garment |
| `LOOPS try <garment ...> [--with A,B]` | build, then draw at rest and posed, with checks |
| `LOOPS build "<your mod>/M3ATgarments" [garment ...]` | write the garments (all of yours, if none named) as `garment_<Name>.txt` |

Add `--dry` to any loop command to see the result without saving it: the fast way to try a change (a few seconds, against up to a minute for `try`). Points are numbered as `show` lists them; give several as `1,2,5` or `3-6`.

## Your first garment

A T-shirt with a lower hem, from M3AT's own shirt:

1. See M3AT's: `LOOPS try BasicShirt`. Open the pictures it names.
2. Add a garment to your `garments.json`, like M3AT's but with its own hem:
   ```
   {
    "MyTee": {"like": "BasicShirt", "loops": ["neck_crew", "my_hem", "sleeve_short"], "defs": "MyMod_Apparel_Tee"}
   }
   ```
3. Make the hem: copy M3AT's and lower it. `LOOPS copy hem_level my_hem`, then `LOOPS move my_hem all --up -0.04`.
4. `LOOPS try MyTee`, look, change, try again.
5. `LOOPS build "<your mod>/M3ATgarments" MyTee`.

## Seeing what you made

`try` builds into a folder (`--out`, or a `loop_try` folder beside your library) and writes:

- **rest.png**: each garment from the front, back, left side and front-left from above, with its triangles' edges drawn. "before" is M3AT's own garment of that name, if there is one.
- **posed.png**: a stride, sitting, arms up, elbows bent, crouching and running, from the front and the back. **Red is skin the garment covers at rest showing through in that pose.** A little at the hems is normal; red patches inside the garment are not.
- **worst.png**: the three poses where it shows the most skin, from four sides.
- **qa.txt**: per garment:
  - mesh checks: `<5` and `<10` count triangles with an angle under 5 or 10 degrees; `over2` counts edges with more than two faces; `turned` counts faces turned over;
  - how far it stands off the skin;
  - `w`: the most any vertex's weights differ from the skin's under it;
  - **body through**: the worst poses' area of skin showing through. Under about 0.3 is little; over 1 is a problem;
  - **holes**: gaps where you would see through the garment;
  - `over all poses:` both summed: one number each to compare two tries by.
- **build.txt**: each hem's numbers, and where any thin triangles are and which loop made them.

Options:
- `--with Pants,BasicShirt` draws the garments worn *under* it first (for a coat or a vest). Don't name one that goes over it.
- `--room 0.17` shows more of the body round the garment (cells; `--room whole` the whole figure).
- `--posed-views front,left` sets posed.png's views; `--poses` picks other poses; `--key Hulk` draws a body shape.
- `--set MyTee.layer='"Middle"'` tries a change to a garment without editing your file (several allowed).

Red that isn't a fault: an open coat shows the garment under it red where the coat parts; shins below a short hem when sitting.

Hems are **pinned** in the game and in these checks: a hem point on a body edge follows that edge exactly however the joint bends. So a hem may cross the middle of the body's long triangles; it doesn't need to sit on a ring of edges to keep from sinking into the skin.

## garments.json

One garment a line. Its name is the garment's name (as for any garment file: unlike M3AT's own and other mods'). Keys:

| Key | Meaning |
|---|---|
| `defs` | the apparel defNames it is drawn for, as a garment file's `defs` line |
| `layer` | `OnSkin`, `Middle`, `Shell`, `Webbing` ([Apparel.md](Apparel.md#approach-2-garments-cut-from-the-body)'s table): how far off the skin it stands, so it goes over what is under it |
| `offset` | its own distance off the skin instead, in cells |
| `loops` | the loops that are its hems: neck, waist, sleeves, legs... |
| `seeds` | where the garment is, so the tool knows which side of each loop to keep: a bone whose middle is inside it (`spine.002` for a top; `thigh.L` and `thigh.R` for trousers; `foot.L` and `foot.R` for shoes), or `"bone:share:side"`, the skin at that share along the bone on that side (front, back, left, right, up, down), for a band between two loops that no bone's middle is in (`"spine:0.8:left"`) |
| `lift` | `true`: its hems stand a little further out, for a top worn over trousers |
| `meet` | `{"ankle": 0.0063}`: hem points on that loop stand at that offset (cells), so two garments cut on one loop meet edge to edge (trousers on shoes) |
| `like` | another garment's name: take its entry and change only what this one gives |
| `skirt` | a coat, robe or skirt hung from it, or a dress (below) |
| any other line | written into the garment's file as it is (`tint`, `hide_hair`, `groups`, ...: Apparel.md's Settings reference) |
| `for` | a note for people; ignored |

### Coats, robes and skirts that hang

A `skirt` block hangs a skirt from the garment's lowest loop. The top is cut by its loops as usual; the skirt drops in rings from the bottom edge to the hem, clear of both legs, and is weighted from the hips to the thighs and, below the knee, the shins, so it moves with the legs without tearing between them. M3AT's duster:

```
"Duster": {"layer": "Shell", "loops": ["neck_collar", "coat_hip", "sleeve_long"], "seeds": ["spine.002"],
           "skirt": {"opening": "open", "open_top": 0.038, "open_width": 0.071, "open_low": 0.018, "hem": 0.739, "vents": {"back": 0.285},
                     "ease": 0.5, "flare": 0.7, "rings": 5}}
```

**Heights follow the body.** A number is a share down the leg: 0 the hip joint, 0.5 the knee, 1 the ankle (below 0 goes on up at the thigh's rate, past 1 on down). `{"bone": "spine.003", "at": 0.35}` is the height that share along a bone. The keys:

- `hem` (needed): the hem's height.
- `opening`: `open` (open down the front, widening from `open_top` at the neck to `open_width` at `open_low`), `v` (a V at the neck down to `open_low`, closed below), or `closed`.
- `open_width` (cells) and `open_low` (a height); `open_top` (cells, `open` only): the opening's half width at the neck, 0 by default (closed at the throat); M3AT's duster and lab coat hang fully open with 0.038.
- `vents`: `{"back": h, "front": h}`, slits up from the hem to that height, so two legs can part a closed skirt.
- `ease` and `flare`: room at the hem.
- `rings`: rings of vertices down the skirt; `every`: 2 for half the columns (lighter).
- How it moves, each `[front, back]` from 0 to 1:
  - `thigh` is the legs' share of the weights at the hem; the rest stays with the hips, so a low back share lets a leg swing through the back;
  - `curve` is how soon down the legs take it (1 evenly, under 1 sooner);
  - `shin` is the shin's part of it below `knee` (a height; the knee by default). Set `knee` higher, and a heel kicked back pulls the coat's back with it.

A coat's bottom loop should go round the hips (`coat_hip`): a skirt hung from the waist's hollow creases over the buttocks. A skirt on its own is a narrow band between two loops round the hips, `"opening": "closed"`, with a `bone:share:side` seed between them. The opening always runs down the front middle: a side slit, a wrap's off-centre overlap or open sides (a tabard's) can't be made yet.

### Dresses and skirts from a master

`"skirt": {"master": "skirtknee"}` takes one of M3AT's hand-made skirt tubes (`Docs/Loops/skirts/`: `skirtmini`, `skirt`, `skirtknee`, `skirtmidi`, `skirtlong`), or a path to your own `.glb`. With loops, it is joined onto the top they cut, as a dress: **the top's bottom loop must be `skirt_waist`**, the tubes' own waist ring. Without loops, it is the skirt alone. A tube of your own: a closed tube from M3AT's `skirt_waist` ring down to the hem, modelled in Blender over the imported body.

## loops.json

```
"my_cuff": {"points": [{"bone": "forearm.L", "at": [0.026, 0.95, -0.013]}, ...], "mirror": true, "path": {"snap": 0.7}}
```

- `points`: the control points of a closed curve, in order round the loop. `at` is the point in its bone's frame: x and z across the bone (cells), y the share along it (0 its head, 1 its tail). Each point is cast from its bone's axis onto the skin, so it keeps its angle round the limb however thick the body is there. Don't write these by hand: use `place`, `move` and `even`. A point may have `"corner": true` (a sharp turn: a V neck's point) and its own `"snap"`.
- `mirror: true`: drawn round the left limb (`.L` bones, +x) and mirrored to the right. Otherwise the loop goes round the middle and is kept symmetric: moving a point moves its mirror too.
- `path`: how the hem is found. `snap` (0 to 1, below) and `slide` (the whole loop moved along its bones by that share of their length: positive is toward the bones' tails, down a limb and up the spine). Raw costs (`off`, `cut`, `turn`, `reach`, `slip`) override what snap gives along the whole loop; leave them out unless snap can't do it.
- `place <loop> forearm.L:0.95` slices at that share of that bone, but each point then hangs on the bone leading the skin under it, so `show` may list it as "hand.L -0.38 of it": the same place, measured on another bone. That is how loops follow the body.
- Necklines: `place <name> spine.004:0.2` rings the neck (higher, the slice runs off the top of the body). A neckline that dips (a scoop, a V) is a neck ring with its front points moved down, a V's lowest point a `corner`; or copy one of M3AT's (`neck_crew`, `neck_v`, `neck_collar`, `tank_neck`, ...).

## How a hem is found, and snapping

The loop's curve is laid on the skin, and the tool picks the best closed path near it made of the body's own edges and of straight steps across body triangles (each step cuts a triangle). This keeps every garment triangle a body face or a piece of one, the rule in [Apparel.md](Apparel.md#cutting-clean-hems-and-necklines). **`snap`** says how far the hem may stray from the curve you drew to run on the body's edges instead:

- 0: on the curve, cutting whatever triangles it crosses;
- 0.3: the default: onto body edges that run right beside the curve;
- 0.7: onto a ring of edges up to about 0.085 cells off;
- 1: onto the nearest ring, up to about 0.11 cells off.

Rings are where they are, so snap works in steps: a loop stays on its curve up to some snap and then jumps a whole ring. `show` tells you where the hem went:

```
HEM: 0 cut edges, 9 body vertices on it; off the drawn line 0.051 (most 0.067), zigzag 0.093
hem vs drawn line -0.050 (-0.066 to -0.035; front -0.043, back -0.056, outer -0.037, inner -0.059), + is toward the hip
```

That hem runs wholly on body edges (no triangle cut), on average 0.05 cells down the leg from the curve, furthest at the inner thigh. `rings` lists the rings to choose from, with the `slide` that puts the hem exactly on each (`path <loop> slide=<it> snap=1`). To keep a hem where you drew it, `snap=0`.

**Snapping one part only:** a point's own snap blends along the curve to its neighbours. `set my_hem 0,1 snap=0` with `path my_hem snap=1` keeps the front on the curve while the back takes a ring. To move one part of a hem after it has snapped, move those points or give them their own snap.

**A hem lying exactly on a ring of edges can leave a see-through gap at its edge** (qa's `holes`): the skin under the garment is hidden right up to the hem, and the cloth stands off the skin, so from a low angle you look under the edge. A hem a little off the ring is fine.

What makes a good hem: few triangles; no slivers (angles under 5 degrees); a smooth line, not zigzagging between rings (a `zigzag` over about 0.05 shows); symmetric; and above all, where the garment is meant to end. A hem on the body's edges cuts no triangles, which is good, but not at the price of the wrong height.

## Warnings

`LEAK` (a loop doesn't close round the body), `RINGS` (the garment's open edges aren't one ring per loop: two hems touch, or a seed is on the wrong side of a loop), `SEEDS` (no seed inside the garment), `UNPLANNED` (an edge cut away from a hem), `PATH` (no hem found near a loop: it falls back to a rough cut). Builds list them at the end. In `qa.txt`, `rims N(…)` should equal the garment's number of loops.

## Recipes

- **Change one of M3AT's garments for your apparel.** Give yours another name, `like` M3AT's, and change what you want (a loop, the layer). Copy a loop before changing it (`copy`): changing M3AT's loop by its own name changes every garment of yours that uses it.
- **A new garment.** A line in `garments.json`, its loops placed or copied, `try`, change, `try` again, `build`.
- **A coat or long skirt.** A `skirt` block; `try <it> --with Pants,BasicShirt`, and look for legs coming through and the skirt tearing between them (vents, `ease`, `thigh`).
- **Gene parts lying on the skin** (scales on the forearms): loops at the elbow and the wrist, the forearms as seeds, and the gene part lines (`genes`, `colour_from`: [GeneParts.md](GeneParts.md)) in its entry.

## When the body changes

Run `LOOPS build` again: the same loops cut the new body. Check with `try`, as a hem may land on a different ring. Keep your `loops.json` and `garments.json` with your mod's sources: they are the garment, the `.txt` files are what the build made from them.

Don't edit the built `garment_*.txt` by hand if you can help it: the next build would undo it. If a garment needs a hand edit, make it a garment of its own (Apparel.md, Approach 3) and keep the edited `.blend`.
