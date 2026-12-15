# M3AT modding docs

Guides for making things for M3AT: Maru's 3D Animated Toons without changing M3AT itself.

- [Compatibility.csv](Compatibility.csv) (at a glance) and [Compatibility.md](Compatibility.md) (detail): which other mods M3AT supports, how well, and what each needs.
- [Apparel.md](Apparel.md): 3D garments for apparel (your mod's, the game's or another mod's), and retextures of M3AT's own garments. Read this first.
- [Loops.md](Loops.md): garments cut from the body along loops (their hems), in Blender with the loop editor or from the command line: shirts, trousers, vests, underwear, coats, robes, skirts and dresses. The recommended way to make anything that lies on the skin, and the one AI assistants should use.
- [GeneParts.md](GeneParts.md): meshes drawn for a gene (scales, spikes, crests, tusks).
- [Methods.md](Methods.md): for scripts changing garments the loop tool can't make: the rule for cuts, lifting a hem over the garment beneath, moving a hem's texture, and the checks to run.
- [AGENTS.md](AGENTS.md): for AI assistants making content for M3AT (and the people using them): how to make garments that fit and cost little, the budgets, and what not to do.
- [Examples/M3ATgarments/](Examples/M3ATgarments/): a retexture and a gene part, as they would sit in a mod's `M3ATgarments` folder.

The tools come with M3AT, in its mod folder's `Tools/modding/` (nothing to download; they match the M3AT they came with). They are also in M3AT's repository, https://github.com/MaruMirai/M3AT, in `modding/`, which follows the work in progress:
- `m3at_loops.py`: the loop tool, on M3AT's own loops and garments (`anim_scripts/loop_garments/`): from the command line, or its loop editor in Blender's window (`edit`).
- `m3at_garment_kit.py`: the Blender add-on: opens the loop editor and builds your loop-cut garments, and everything by hand.
- `m3at_headless_garment.py`: a quick garment from the body's faces by bone, from the command line.

**M3AT has a new body (V2).** It has more faces round the joints, rings of edges where hems go, and helper bones that keep elbows, knees and shoulders in shape. Garments made on the first body are flagged in the log and most need remaking: see [When M3AT's body changes](Apparel.md#when-m3ats-body-changes). Garments made with loops are the safest bet: if the body changes again, the same loops cut it again.

In short: put `garment_<Name>.txt` files (and their images) in a folder named `M3ATgarments` at your mod's root. Each file gives a mesh's shape and which apparel or genes it is for. M3AT fits the rest to its body in the game.
