# Garments cut along loops

The recommended way to make a garment that lies on the skin (a shirt, trousers, a vest, underwear, gloves, socks, a bodysuit) or hangs from it (a coat, a robe, a skirt, a dress). It is how M3AT's own clothes are made.

A garment is cut out of the body's own surface along **loops**: closed curves round the trunk or a limb, which become its hems (the neckline, the cuffs, the waistband, the hem). You describe the garment in a line of text naming its loops, and the tool cuts it from the body's faces and pushes it out off the skin. Loops are stored on the skeleton's bones, not on the body's vertices, so the same description cuts any body: if M3AT's body changes, you run the build again.

There are two ways to work, on the same files: **in Blender, with the loop editor** (below), where you move and place loops by hand and see the hem and the garment cut as you go; or **from the command line**, where every result can be looked at as pictures, which suits AI assistants. You can switch between them at any time.

Read [Apparel.md](Apparel.md) first for what a garment is, the budget and where the files go. This page is the loop tool's guide.

## Setting up

You need Blender (4.2 or newer) and M3AT itself: the tool comes with the mod, in its `Tools/` folder (`Tools/modding/m3at_loops.py`), with M3AT's own loop scripts and library beside it, as they were when that M3AT was released, so what you cut fits the body players have. Every command below is run as:

```
blender -b --python "<M3AT>/Tools/modding/m3at_loops.py" -- --lib "<your folder>" <command> ...
```

where `<M3AT>` is M3AT's mod folder (for the Workshop copy, `steamapps/workshop/content/294100/3839520750`) and `<your folder>` is where your loops and garments are kept (any folder of yours, outside M3AT's: keep it with your mod's sources, as Steam replaces M3AT's folder when it updates). On Windows, `blender` is the full path to `blender.exe`. Below, `LOOPS` stands for all of the line before `<command>`. The tool makes garments for the M3AT it came in; `--m3at "<another M3AT folder>"` makes them for another.

The same tool is in M3AT's repository on GitHub (https://github.com/MaruMirai/M3AT, `modding/`), which follows M3AT's work in progress: its loops can be for a body newer than the released one, so run it with `--m3at` set to the M3AT you have installed, or use the copy in `Tools/`.

Your folder holds two files, `loops.json` and `garments.json`, made when you first change a loop (or make them yourself: `{}` in each). M3AT's own loops and garments (`Tools/anim_scripts/loop_garments/loops.json` and `garments.json`) are always read first, and yours on top: a loop or garment of yours with the same name as one of M3AT's replaces it for you, your garments can use M3AT's loops by name, and `like` can name M3AT's garments. M3AT's own files are never changed: a command that changes one of M3AT's loops writes the changed loop into your `loops.json`.

The first command builds the body from M3AT's files (a few seconds) and keeps it in `<your folder>/work/`, with anything else the tool works out. It builds it again by itself after M3AT's body changes. Delete `work/` whenever you like.

**Distances are in the rig's units**, as M3AT's own loops and garments give them: a map cell is about 23.7 of them (`loop show`'s `BODY` line gives it exactly) and the figure is about 29.5 tall. A layer stands 0.1 (on the skin) to 0.4 (webbing) off the skin.

## In Blender: the loop editor

The garment kit ([Apparel.md](Apparel.md#the-garment-kit-for-blender)) opens it: in its **M3AT** tab, set **M3AT folder** to M3AT's mod folder, **Export to** to your mod's `M3ATgarments` folder and **Library** to your folder, then press **Open loop editor**. (From the command line: `LOOPS edit [garment] [--out "<your mod>/M3ATgarments"]`.) A second Blender window opens on M3AT's body, with a **Loops** tab in its sidebar (N):

- **Garment**: the garment shown, cut on the loops as they are now, again a moment after every change (blue, its body edges drawn). Yours are listed first, marked "(yours)". **+** makes a new one, like another garment (its loops, seeds and settings, which you then change) or empty. Below it are its **Defs**, **Layer** and **Seeds**, the loops it is cut on (click one to make it the active loop, **x** to take it off), and the cutter's report and warnings.
- **Try** cuts the garment whole (a coat's or a dress's skirt too, which the live cut leaves off) and opens **posed.png**; **Rest** and **Posed** switch the pictures (as `try` draws them, below). **Over** names garments to dress the body in first. **Build this garment** and **Build all yours** write the files into **Build into** (your M3ATgarments folder). Both save first.
- **The loop list**: every loop, M3AT's and yours. The active one is drawn yellow, the hem the cutter takes on it cyan, the garment's other loops orange.
- **Edit points** (Tab): **G** moves points over the skin; **Subdivide** adds a point between two; **X > Dissolve Vertices** removes one; **Toggle corner** makes a sharp point (a V neck). A loop round the middle moves both sides together.
- **Place new loop**: hover over the body to see the ring it would place and the hem it would cut; **Ctrl+wheel** or Up/Down tilts it forward and back, **Shift+wheel** or Left/Right sideways (round a limb), **Alt+wheel** or +/- sets the number of points, **Tab** chooses trunk or limb, **H** level, **L** locks the place to tilt it, click places. **Re-place active** does the same for the active loop, keeping its name and settings.
- **Even out**, **Make level**, **Make symmetric**, **Duplicate**, **Delete**, and the hem's settings (snap, slide and the rest: [below](#how-a-hem-is-found-and-snapping)) with its numbers.
- **Save** writes your loops and garments into your library. A loop or garment of M3AT's that you change is saved as yours, under the same name (and a changed loop of M3AT's moves in every garment of yours on it: **Duplicate** it first to leave the others alone). Saving is refused if your library's files were changed outside the editor since it loaded them (by hand, or by the command line); **Reload** (the arrow beside Save) loads them again, losing the editor's unsaved changes. Old files are kept in `work/backups` in your folder.

The editor works on a copy of M3AT's loops and garments with yours over it, in `work/` in your folder, and saves its own `.blend` there; nothing it does writes into M3AT's folder.

## The commands

| Command | What it does |
|---|---|
| `LOOPS loop list` | every loop: points, mirrored or round the middle, settings, the garments using it |
| `LOOPS loop show <loop> [--rings] [--brief]` | its points, its hem, where the hem landed, and the garments cut on it |
| `LOOPS loop rings <loop>` | the body's own rings of edges near the loop, and the `slide` that reaches each |
| `LOOPS loop place <new> <bone>:<share> [--tilt deg] [--side deg] [--points n] [--snap s] [--level]` | a new loop, sliced round the body there |
| `LOOPS loop move <loop> <points> --up d` (or `--x/--y/--z d`) | move points (rig units), back onto the skin |
| `LOOPS loop set <loop> <points\|all> snap=<0..1> corner=<0\|1>` | a point's own snap or corner (`snap=` removes it) |
| `LOOPS loop path <loop> snap=.. slide=..` | the loop's settings (below; `key=` removes one) |
| `LOOPS loop even <loop> [n]`, `add <loop> <i>`, `remove <loop> <points>` | respace, add or remove points |
| `LOOPS loop level <loop>`, `smooth <loop> [points] [--times t]` | redraw it as a level ring; round the drawn curve |
| `LOOPS loop copy / rename / delete ...` | (rename also renames it in your garments) |
| `LOOPS loop help` | every loop command, with its options |
| `LOOPS learn <garment_X.txt> <name>=top\|bottom\|side\|side_high\|side_low\|N ...` | new loops from a garment's own hems (its open edges): a hem someone cut by hand becomes a loop that cuts every garment |
| `LOOPS try <garment ...> [--with A,B] [--out folder]` | cut, then draw at rest and posed |
| `LOOPS build "<your mod>/M3ATgarments" [garment ...]` | write the garments (all of yours, if none named) as `garment_<Name>.txt` |
| `LOOPS edit [garment] [--out "<your mod>/M3ATgarments"]` | open the loop editor (above) in a Blender window of its own |

Add `--dry` to any loop command to see the result without saving it: the fast way to try a change. Points are numbered as `show` lists them; give several as `1,2,5` or `3-6`.

## Your first garment

A T-shirt with a lower hem, from M3AT's own shirt:

1. See M3AT's: `LOOPS try BasicShirt`. Open the pictures it names.
2. Add a garment to your `garments.json`, like M3AT's but with its own hem:
   ```
   {
    "MyTee": {"like": "BasicShirt", "loops": ["neck_shallow_v", "my_hem", "sleeve_short"], "defs": "MyMod_Apparel_Tee"}
   }
   ```
3. Make the hem: copy M3AT's and lower it. `LOOPS loop copy hem_level my_hem`, then `LOOPS loop move my_hem all --up -1`.
4. `LOOPS try MyTee`, look, change, try again.
5. `LOOPS build "<your mod>/M3ATgarments" MyTee`.

## Seeing what you made

`try` cuts the garments into a folder (`--out`, or `try/<garments>` in your folder) and draws them on the body:

- **rest.png**: from the front, the back and both sides, at rest.
- **posed.png**: walking, running, sitting, crouching, pulling something over the head, a two-handed swing, waving and cowering, each from the front and the back, posed by M3AT's own clips. **Red is skin the garments cover at rest showing through in that pose.** A little at the hems is normal; red patches inside a garment are not.

`--with Pants,BasicShirt` dresses the body in those first, drawn grey under the tried garment's blue (for a coat or a vest worn over them); their skin counts as covered too. Don't name one that goes over the garment you try.

Red that isn't a fault: an open coat shows skin red where it parts if nothing is worn under it; shins below a short hem when sitting.

The cutter prints each hem's numbers as it goes (below), and `build` and `try` list any warnings at the end.

Hems are **pinned** in the game: a hem point on a body edge follows that edge exactly however the joint bends. So a hem may cross the middle of the body's long triangles; it doesn't need to sit on a ring of edges to keep from sinking into the skin.

## garments.json

One garment a line. Its name is the garment's name, as `garment_<Name>.txt`: give yours names no other mod uses (your mod's prefix). Keys:

| Key | Meaning |
|---|---|
| `defs` | the apparel defNames it is drawn for (needed: without it nothing wears it) |
| `layer` | `OnSkin` (0.1 off the skin), `Middle` (0.2), `Shell` (0.3), `Webbing` (0.4): how far off the skin it stands, so it goes over what is under it |
| `offset` | its own distance off the skin instead (rig units): M3AT's socks 0.04, shoes 0.06, boots 0.2 |
| `loops` | the loops that are its hems: neck, waist, sleeves, legs... |
| `seeds` | where the garment is, so the tool knows which side of each loop to keep: a bone whose middle is inside it (`spine.002` for a top; `thigh.L` and `thigh.R` for trousers; `foot.L` and `foot.R` for shoes), or `"bone:share:side"`, the skin at that share along the bone on that side (front, back, left, right, up, down), for a band between two loops that no bone's middle is in (`"spine:0.8:left"`) |
| `lift` | `true`: its hems stand a little further out, for a top worn over trousers |
| `rings` | `["trouser_cuff"]`: loops it is only creased along, not cut off at (M3AT's shoes, so the trousers' cuff lies on a ring of their own) |
| `meet` | `{"ankle": 0.15}`: hem points on that loop stand at that offset (rig units), so two garments cut on one loop meet edge to edge |
| `like` | another garment's name, yours or M3AT's: take its entry and change only what this one gives |
| `skirt` | a coat, robe or skirt hung from it, or a dress (below) |
| `texture` | its image: a PNG (in your folder, or a full path) painted on its texture places, which are the body's own (see below) |
| `tint`, `hide_hair`, `hide_face`, `groups`, `only_on`, `hard` | as the garment kit's settings ([Apparel.md](Apparel.md#settings-reference)) |
| `genes`, `colour_from`, `colour` | a gene part instead of apparel ([GeneParts.md](GeneParts.md)) |
| any other key | written into the garment's file as a line of its own, as it is |
| `for` | a note for people; ignored |

**Texture places.** A garment cut from the body takes the body's own places on an image, so one image painted on M3AT's body layout fits every garment cut from it, and M3AT's own loop-cut garments use the same layout. To see it, import one of them with the kit's **Import garment** (`garment_BasicShirt.txt`, with its image) and look at it in Blender's UV editor, or start from its image. A garment built without `texture` is written without places, drawn in the apparel's colour.

`frills_on` (in M3AT's formal shirt) is made by a script of M3AT's own and isn't built here.

### Coats, robes and skirts that hang

A `skirt` block hangs a skirt from the garment's lowest loop. The top is cut by its loops as usual; the skirt drops in rings from the bottom edge to the hem, clear of both legs, and is weighted from the hips to the thighs and, below the knee, the shins, so it moves with the legs without tearing between them. M3AT's duster:

```
"Duster": {"layer": "Shell", "loops": ["neck_collar", "coat_hip", "sleeve_long"], "seeds": ["spine.002"],
           "skirt": {"opening": "open", "open_top": 0.9, "open_width": 1.7, "open_low": 0.0181, "hem": 0.7386,
                     "vents": {"back": 0.285}, "ease": 0.5, "flare": 0.7, "rings": 5,
                     "thigh": [1.0, 0.5], "shin": [0.7, 0.45], "curve": [0.2, 0.8]}}
```

**Heights follow the body.** A number is a share down the leg: 0 the hip joint, 0.5 the knee, 1 the ankle (below 0 goes on up at the thigh's rate, past 1 on down). `{"bone": "spine.003", "at": 0.35}` is the height that share along a bone. The keys:

- `hem` (needed): the hem's height.
- `opening`: `open` (open down the front, widening from `open_top` at the neck to `open_width` at `open_low`), `v` (a V at the neck down to `open_low`, closed below), or `closed`.
- `open_width` (rig units: half the opening's width) and `open_low` (a height); `open_top` (rig units, `open` only): the opening's half width at the neck, 0 by default (closed at the throat).
- `vents`: `{"back": h, "front": h}`, slits up from the hem to that height, so two legs can part a closed skirt.
- `ease` and `flare`: room at the hem.
- `rings`: rings of vertices down the skirt; `every`: 2 for half the columns (lighter).
- `hood`: a head piece to join on, a `.glb` modelled over the body (a full path; M3AT's burka's is `Models/bases/burkaHood.glb`).
- How it moves, each `[front, back]` from 0 to 1:
  - `thigh` is the legs' share of the weights at the hem; the rest stays with the hips, so a low back share lets a leg swing through the back;
  - `curve` is how soon down the legs take it (1 evenly, under 1 sooner);
  - `shin` is the shin's part of it below `knee` (a height; the knee by default). Set `knee` higher, and a heel kicked back pulls the coat's back with it.

A coat's bottom loop should go round the hips (`coat_hip`): a skirt hung from the waist's hollow creases over the buttocks. A skirt on its own is a narrow band between two loops round the hips, `"opening": "closed"`, with a `bone:share:side` seed between them. The opening always runs down the front middle: a side slit, a wrap's off-centre overlap or open sides (a tabard's) can't be made yet.

### Dresses and skirts from a master

`"skirt": {"master": "skirtknee"}` takes one of M3AT's hand-made skirt tubes (`Tools/Models/bases/skirts/`: `skirtmini`, `skirt`, `skirtknee`, `skirtmidi`, `skirtlong`), or the full path to your own `.glb`. With loops, it is joined onto the top they cut, as a dress: **the top's bottom loop must be `skirt_waist`**, the tubes' own waist ring. Without loops, it is the skirt alone. A tube of your own: a closed tube from M3AT's `skirt_waist` ring down to the hem, modelled in Blender over the body (`work/body_*.blend` in your folder is it, in the rig's units: save your tube from that file).

## loops.json

```
"my_cuff": {"points": [{"bone": "forearm.L", "at": [0.6, 0.95, -0.3]}, ...], "mirror": true, "path": {"snap": 0.7}}
```

- `points`: the control points of a closed curve, in order round the loop. `at` is the point in its bone's frame: x and z across the bone (rig units), y the share along it (0 its head, 1 its tail). Each point is cast from its bone's axis onto the skin, so it keeps its angle round the limb however thick the body is there. Don't write these by hand: use `place`, `move` and `even`. A point may have `"corner": true` (a sharp turn: a V neck's point) and its own `"snap"`.
- `mirror: true`: drawn round the left limb (`.L` bones, +x) and mirrored to the right. Otherwise the loop goes round the middle and is kept symmetric: moving a point moves its mirror too.
- `path`: how the hem is found. `snap` (0 to 1, below) and `slide` (the whole loop moved along its bones by that share of their length: positive is toward the bones' tails, down a limb and up the spine). Raw costs (`off`, `cut`, `turn`, `reach`, `slip`) override what snap gives along the whole loop; leave them out unless snap can't do it.
- `place <loop> forearm.L:0.95` slices at that share of that bone, but each point then hangs on the bone leading the skin under it, so `show` may list it as "hand.L -0.38 of it": the same place, measured on another bone. That is how loops follow the body.
- Necklines: `place <name> spine.004:0.2` rings the neck (higher, the slice runs off the top of the body). A neckline that dips (a scoop, a V) is a neck ring with its front points moved down, a V's lowest point a `corner`; or copy one of M3AT's (`neck_shallow_v`, `neck_v`, `neck_collar`, `neck_vest`, ...).

## How a hem is found, and snapping

The loop's curve is laid on the skin, and the tool picks the best closed path near it made of the body's own edges and of straight steps across body triangles (each step cuts a triangle). This keeps every garment triangle a body face or a piece of one, the rule in [Apparel.md](Apparel.md#cutting-clean-hems-and-necklines). **`snap`** says how far the hem may stray from the curve you drew to run on the body's edges instead:

- 0: on the curve, cutting whatever triangles it crosses;
- 0.3: the default: onto body edges that run right beside the curve;
- 0.7: onto a ring of edges up to about 2 units off;
- 1: onto the nearest ring, up to about 2.6 units off.

Rings are where they are, so snap works in steps: a loop stays on its curve up to some snap and then jumps a whole ring. `show` tells you where the hem went:

```
HEM: 11 cut edges, 7 body vertices on it; off the drawn line 0.02 (most 0.07), zigzag 0.004, slip 0.21
hem vs drawn line -0.01 (-0.07 to +0.03; front +0.00, back -0.00, left -0.01, right -0.01), + is up
```

That hem (M3AT's `hem_level`, the shirt's) cuts 11 body edges and runs through 7 body vertices, on average 0.02 units from the curve and never more than 0.07: where it was drawn. `rings` lists the rings to choose from, with the `slide` that puts the hem exactly on each (`path <loop> slide=<it> snap=1`). To keep a hem where you drew it, `snap=0`.

**Snapping one part only:** a point's own snap blends along the curve to its neighbours. `set my_hem 0,1 snap=0` with `path my_hem snap=1` keeps the front on the curve while the back takes a ring. To move one part of a hem after it has snapped, move those points or give them their own snap.

**A hem lying exactly on a ring of edges can leave a see-through gap at its edge**: the skin under the garment is hidden right up to the hem, and the cloth stands off the skin, so from a low angle you look under the edge. A hem a little off the ring is fine.

What makes a good hem: few triangles; no slivers (the cutter's `angles under 5 deg` count); a smooth line, not zigzagging between rings (a `zigzag` over about 1 shows); symmetric; and above all, where the garment is meant to end. A hem on the body's edges cuts no triangles, which is good, but not at the price of the wrong height.

## Warnings

`LEAK` (a loop doesn't close round the body), `RINGS` (the garment's open edges aren't one ring per loop: two hems touch, or a seed is on the wrong side of a loop), `SEEDS` (no seed inside the garment), `UNPLANNED` (an edge cut away from a hem), `PATH` (no hem found near a loop: it falls back to a rough cut). `build` and `try` list them at the end.

## Recipes

- **Change one of M3AT's garments for your apparel.** Give yours another name, `like` M3AT's, and change what you want (a loop, the layer). Copy a loop before changing it (`copy`): changing one of M3AT's loops by its own name puts the change in your library, and every garment of yours using that loop takes it.
- **A new garment.** A line in `garments.json`, its loops placed or copied, `try`, change, `try` again, `build`.
- **A coat or long skirt.** A `skirt` block; `try <it> --with Pants,BasicShirt`, and look for legs coming through and the skirt tearing between them (vents, `ease`, `thigh`).
- **A hem cut by hand.** Cut a garment by hand in the kit (Apparel.md, Approach 2), export it, and `learn` its hems as loops: from then on they cut every garment you make, on every body.
- **Gene parts lying on the skin** (scales on the forearms): loops at the elbow and the wrist, the forearms as seeds, and the gene part lines (`genes`, `colour_from`: [GeneParts.md](GeneParts.md)) in its entry.

## When the body changes

Run `LOOPS build` again: the same loops cut the new body. Check with `try`, as a hem may land on a different ring. Keep your `loops.json` and `garments.json` with your mod's sources: they are the garment, and the `.txt` files are what the build made from them.

Don't edit the built `garment_*.txt` by hand if you can help it: the next build would undo it. If a garment needs a hand edit, make it a garment of its own (Apparel.md, Approach 3) and keep the edited `.blend`.
