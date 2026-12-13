# Tools for making M3AT content

For modders and AI assistants making garments and gene parts for M3AT: Maru's 3D Animated Toons. The guides are in the mod itself, in its `Docs/` folder (start with `Docs/README.md`; AI assistants, `Docs/AGENTS.md`).

- `m3at_loops.py`: the loop tool. Cuts garments from M3AT's body along loops (their hems), from the command line, the way M3AT's own clothes are made; draws them at rest and posed. Guide: `Docs/Loops.md`. It runs this repository's own loop scripts (`anim_scripts/loop_garments/`, `anim_scripts/make_duster.py`, `anim_scripts/reweight_skirt.py`) on M3AT's own library, so it needs the whole repository, not this folder alone.
- `m3at_garment_kit.py`: a Blender add-on for everything by hand: import M3AT's body and rig, retexture or cut garments, separate meshes, gene parts, power armour frames, export. Guide: `Docs/Apparel.md`.
- `m3at_headless_garment.py`: a quick garment from the body's faces by bone, from the command line.

All of them read the body from an installed M3AT (`--m3at` / `--chibi`, or the kit's M3AT folder setting): give them the M3AT players have, so what you make fits it. Blender 4.2 or newer.
