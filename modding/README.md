# Tools for making M3AT content

For modders and AI assistants making garments and gene parts for M3AT: Maru's 3D Animated Toons. The guides are in the mod itself, in its `Docs/` folder (start with `Docs/README.md`; AI assistants, `Docs/AGENTS.md`).

**These tools also come with the mod**, in its `Tools/` folder, with the loop scripts and library they need, as they were at that release: use that copy (no clone needed), so what you make fits the body players have. This folder follows M3AT's work in progress, which can be ahead of the release (`anim_scripts/bundle_tools.py` copies it into the mod for each release).

- `m3at_loops.py`: the loop tool. Cuts garments from M3AT's body along loops (their hems), the way M3AT's own clothes are made, from the command line or in its loop editor (`edit`: Blender's window, loops moved and placed by hand with the garment cut live); draws them at rest and posed. Guide: `Docs/Loops.md`. It runs this repository's own loop scripts (`anim_scripts/loop_garments/`, `anim_scripts/make_duster.py`, `anim_scripts/reweight_skirt.py`) on M3AT's own library, so it needs them beside it: the whole repository, or the mod's `Tools/`, which holds just those.
- `m3at_garment_kit.py`: a Blender add-on. At its top, loops: your library, **Open loop editor** (the loop tool's `edit`) and **Build all yours**. Below, everything by hand: import M3AT's body and rig, retexture or cut garments, separate meshes, gene parts, power armour frames, export. Guide: `Docs/Apparel.md`.
- `m3at_headless_garment.py`: a quick garment from the body's faces by bone, from the command line.

All of them read the body from an installed M3AT (`--m3at` / `--chibi`, or the kit's M3AT folder setting): give them the M3AT players have, so what you make fits it. Run from a mod's `Tools/`, they take that M3AT by default. Blender 4.2 or newer.
