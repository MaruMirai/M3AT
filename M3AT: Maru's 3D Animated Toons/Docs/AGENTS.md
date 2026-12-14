# For AI assistants making content for M3AT

This page is for AI coding assistants (Claude, ChatGPT, Copilot, Cursor and the like) asked to make garments, race packs or other content for **M3AT: Maru's 3D Animated Toons**. Read it before writing any code or mesh. People using an assistant can point it here.

M3AT draws every colonist as an animated 3D figure. Everything you add is drawn **for every pawn, every frame**. A heavy garment doesn't only make one pawn look different: it slows the whole game for every player of your mod. M3AT shows players what each piece of content costs, optimizes anything over its budget, and gives packs a report card. Making content light from the start is the most useful thing you can do for your players.

## Recommendations

M3AT is open source under the MIT licence (`LICENSE` in its folder): you are free to use, change and share any of it, M3AT's own meshes, loops and code included. What follows isn't a set of rules. It is what has worked best for players, and why, so you can make an informed choice.

1. **Make garments with the loop tool** ([Loops.md](Loops.md); the tool is `modding/m3at_loops.py` in M3AT's repository, https://github.com/MaruMirai/M3AT). It is made for you: everything runs from the command line, and you can see every result.
   - A garment is a line of JSON naming its hems (loops round the body). The tool cuts it from M3AT's body's own faces and pushes it off the skin. It has about as many triangles as the skin it covers, bends with the body's own weights (it can't clip at elbows or knees), follows every body type by itself, and is cut again if M3AT's body changes. M3AT's own clothes are made this way, and its loops and garments are there to start from (`like` one of them, copy a loop and move it).
   - Coats, robes, skirts and dresses are the same, with a `skirt` block: the length, opening and vents, with heights that follow the body.
   - **Look before you call it done.** `try` draws the garment at rest and in hard poses, with skin showing through marked red. Read the PNG files. Iterate on a hem with `loop show` and `--dry` (seconds), then `try`.
   - Work in your own library folder (`--lib`), never in M3AT's.

   Other ways that work well:
   - **Approach 1, retexture** ([Apparel.md](Apparel.md#approach-1-retexture-a-m3at-garment)): a `base <Name>` line and your image on one of M3AT's own garments. No mesh at all; the cheapest possible.
   - **A separate mesh** ([Apparel.md](Apparel.md#approach-3-a-separate-mesh)) for what stands off the body: hats, helmets, armour plates, belts, packs. Keep it within the budget.
   - For a shape the loop tool can't describe (one-sided, an opening down the side), select the body's faces by hand ([Apparel.md](Apparel.md#by-selecting-faces)), cut along the body's edges, and follow [Methods.md](Methods.md).
   - **Meshes generated from sprites, image-to-3D services, sculpts, shrink-wrapped scans, or 2D art extruded into slabs** tend to work poorly here. The first race packs made that way came out 6 to 100 times heavier than M3AT's own garments (helmets of 17,000 to 20,000 triangles, when the whole figure is 1,540). They clipped in poses, and M3AT optimizes anything over its budget as it loads, which can spoil the shape. They can work for bulky, hard armour that stands well off the body (M3AT's power armours started that way), but only with heavy decimation and a great deal of skilled hand editing after: see [Apparel.md](Apparel.md#keep-it-low-poly).

2. **Aim for about what M3AT's own garment has, well under the budget:**

   | | Aim for | Budget (upper limit) | M3AT's own |
   | --- | --- | --- | --- |
   | Small apparel: covers neither the torso, the legs nor the whole head (hats, masks, glasses, gloves, footwear, belts) | about as many triangles as M3AT's own for the same thing | 1,000 triangles | simple helmet 118, hats 42-396 |
   | Full body: covers both the torso and the legs (armour suits, robes, dresses, jumpsuits) | the same | 3,000 triangles | long dress 524, power armour 1,044, heaviest 1,494 |
   | Everything else: clothes, helmets covering the whole head, gene parts | the same | 2,000 triangles | shirt 366, trousers 328, jacket 498, duster 622, parka 672, power armour helmet 508 |
   | An image | 1,024 pixels on its longer side | 1,024 pixels | 1,024 or less |

   **The budget is an upper limit, not a target.** Each is about twice M3AT's heaviest garment of that size, to give rougher work some leeway. A garment cut with loops comes out close to M3AT's own, so that is the figure to aim for. Over budget, M3AT optimizes the garment or shrinks the image as it loads, so the game stays smooth. Players see it marked red, "M3AT auto-optimized from N", in M3AT's content switcher, and can turn Auto Optimization off if they want it kept as made.

3. **Put the detail in the image, not the mesh.** The figure is small on screen and outlined. Stitching, buttons, folds, trim and logos read better in the texture. To match the look of M3AT's own garments, use **the tailor** (below): it paints a garment's image from rules on the body, with seams, hems, grain, pockets and buttons in M3AT's inked style.

4. **Prefer M3AT's API to patches on its private code.** Garments go in an `M3ATgarments` folder ([Apparel.md](Apparel.md)). A race's ears, tail, face, hair and skin colour are registered with `ExpansionApi.RegisterPack` ([RacePacks.md](RacePacks.md)). The API is kept stable across updates; private methods are renamed and changed freely, so patches on them tend to break. Players can switch patches off part by part, and the pack report lists each one with the API call that does the same. If the API lacks something you need, ask for it: that is how most of it came about.

5. **Keep a race's changes to that race's pawns.** Changing M3AT's body or other mods' garments as they load changes them for every pawn of every race. One pack cut the chest of M3AT's first body and of every garment finer, whether its race was in the game or not: the body went from 1,194 triangles to 3,200 and M3AT's shirt from 194 to 1,957, for every pawn. M3AT turns such changes off by default and marks them red, so players can choose. Giving a race its own proportions as a shape key on M3AT's mesh, applied to that race's pawns only, gets the same look without the cost.

6. **M3AT has a new body (V2)** ([Apparel.md](Apparel.md#when-m3ats-body-changes)). Garments made on the first body are flagged in the log, and those made from its faces need remaking. Its vertex and triangle numbers, edges, exact skin and helper bones can still change; its main bone names, rest pose and the garment file format are likely to stay the same. So never hard-code a body vertex or triangle number; prefer loops, which are cut again by running the build; keep the library or the command that made each garment; and leave the `body` line in the files you export, as it is how M3AT tells a garment made on an older body. When something seems to fight you, tell the person you're helping rather than forcing it.

7. **Depending on M3AT usually works better than bundling it.** You're free to copy and change M3AT's files. But a pack that loads with M3AT (as a dependency, or after it when optional) and uses the player's copy keeps getting M3AT's fixes and new body types, and can't end up with two versions of the body that disagree. Garments you've made from M3AT's, by cutting or reshaping them, are yours to ship.

8. **Mind other mods' art.** M3AT's licence covers M3AT only. If your garments' images come from another mod's sprites, check that mod's terms, or make them at load time from its installed files, as the Miho pack does.

## Checking your work

- **`m3at_loops.py try`** ([Loops.md](Loops.md#seeing-what-you-made)): pictures at rest and posed, skin showing through marked red; the cutter's numbers for each hem and its warnings as it builds.
- **The garment kit** (`modding/m3at_garment_kit.py` in M3AT's repository) shows a live bar of triangles against the budget, and warns about images over 1,024 pixels.
- **The pack report:** in game with development mode on, open M3AT's content switcher (the M3AT button on the bottom bar, or the Content tab of M3AT's options) and press **Pack report** under your pack. It writes `pack_report_<packageId>.md` to RimWorld's config folder, under `M3AT/`. It lists:
  - each garment against the budget, with what to do about it;
  - each patch on M3AT's code, with the API call to use instead;
  - your measured cost, and a line for your Workshop page.
- **The benchmark** (M3AT's options, Problems, Benchmark M3AT impact) measures your pack's cost apart from M3AT's own, with some pawns wearing your content in view.
- **Look at every body type and pose:** female, male, thin, fat, hulk and a child, standing, walking, sitting and lying (the kit's body shapes in Blender, and in the game).

## A garment from the command line

With loops (recommended):

```
blender -b --python "<repository>/modding/m3at_loops.py" -- --m3at "<M3AT>" --lib "<your library>" try MyShirt
blender -b --python "<repository>/modding/m3at_loops.py" -- --m3at "<M3AT>" --lib "<your library>" build "<your mod>/M3ATgarments" MyShirt
```

with `MyShirt` a line in your library's `garments.json`, for example `"MyShirt": {"like": "BasicShirt", "defs": "MyMod_Shirt"}`. [Loops.md](Loops.md) has the rest.

The quick way, by bones (no hems of your choosing, so rougher):

```
blender -b --python "<repository>/modding/m3at_headless_garment.py" -- \
    --chibi "<M3AT>/Models/chibi" --out "<your mod>/M3ATgarments" \
    --name MyShirt --defs MyMod_Shirt --layer OnSkin \
    --bones spine.001 spine.002 spine.003 spine.004 shoulder.L shoulder.R upper_arm.L upper_arm.R \
    --image my_shirt.png
```

- `--bones` says which part of the body it covers: the faces weighted to those bones become the garment.
- `--layer` sets how far off the skin it sits.
- `--extra` pushes it further out, for a bulkier garment.
- `--image` is projected from the front as a start. Paint or bake a better image onto the garment's texture places in Blender if you can, or have the tailor paint one (next).
- `--body Humanoid` models on M3AT Humanoid body style instead of the chibi (a `made_on` line), and `--only-on Humanoid` (or `chibi`) draws it on those bodies only. Made on either, a garment fits every body; see [Apparel.md](Apparel.md#other-bodies-made-on-only-on). To set its shape on the other body by hand (armour), give the garment a shape key named for that body (`Humanoid`, or `chibi` when made on Humanoid; the kit's **Add key for another body** starts one): Export writes it as `own_bodies`, and the game draws it there exactly so.

A skirt, a hood or a collar is best as a separate mesh when the body has no faces where it goes. Keep it within the budget, and see [Apparel.md](Apparel.md#approach-3-a-separate-mesh).

## Painting the image: the tailor

M3AT's own garment images are painted by a script, the tailor. It draws seams where a real garment's would be (side and shoulder seams, set-in sleeves, inseams), hems and bands at the garment's open edges, a fabric grain laid along each piece, and pockets, collars, buttons and zips on top. It lays each piece out flat first, so the lines follow the cloth across texture seams. It isn't shipped with the mod. Get it from M3AT's GitHub repository (https://github.com/MaruMirai/M3AT), in `anim_scripts/tailor/`. Its script's header says how to run it.

- It paints a `.glb` of a garment made on M3AT's body (the loop tool keeps the ones it cut in `<your library>/work/built/`), and keeps the garment's own texture places. A garment without any can be given them by `blender -b Models/v2body.blend --python anim_scripts/paint_cloth.py -- <garment.glb> --kind wrap --keep <folder for the old copy>` (it rewrites the file in place).
- A garment of M3AT's own is painted by its design in `patterns.py`. Anything else is painted by its openings (trousers, or a top with or without sleeves), or `--design <M3AT garment>` borrows the design of the closest one.
- Run everything from the repository's root. Python 3 with numpy and Pillow is all the tailor itself needs (about 8 seconds a garment). It needs the body's data once, made from the repository's own files: `blender -b Models/v2body.blend --python anim_scripts/tailor/dump_rig.py -- Models/unused/tailor/rig.npz`. Make it again after pulling a change to the body.
- It paints grey tones, which the game multiplies by the apparel's colour. `--colour` keeps the colours of the garment's existing image instead.
- It is new and still changing, like the rest of the clothing tools. Check what it paints on the figure, and tell the person you're helping if it gets a garment wrong.
