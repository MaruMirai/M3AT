"""Puts the modders' tools into the mod's own folder (Tools/), so a modder has them with the M3AT they have installed,
with no clone of this repository, and they always match the body that M3AT ships.

    python3 anim_scripts/bundle_tools.py            (re)writes "M3AT: Maru's 3D Animated Toons/Tools"
    python3 anim_scripts/bundle_tools.py --check    says whether Tools/ is as the sources would write it (exit 1 if not)

Tools/ is laid out as the repository is (modding/, anim_scripts/, Models/bases/), so m3at_loops.py runs the same scripts
from it, from Tools/ as its root, as it does from a clone; it finds the mod it is in (Tools/..) as its default --m3at.
Only what the tools run or read is copied (FILES): m3at_loops.py runs loop_cut.py, loop_tool.py, learn_loops.py,
make_duster.py and reweight_skirt.py in Blender, which import common.py and loop_editor.py; it reads M3AT's own
loops.json and garments.json, and the skirt and dress bases (Models/bases/skirts) and the burka's hood. When a tool
comes to need another file, add it here (a missing one shows as an import or file error from the tools run in Tools/).

Tools/ is not in git (it is a copy): it is written for a release, and workshop_i18n.py's publish stops when it is
missing or out of date. dev_notes/tools.md, Publishing a release.
"""
import filecmp, os, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOD = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons")
OUT = os.path.join(MOD, 'Tools')

FILES = [
    'modding/m3at_loops.py',
    'modding/m3at_garment_kit.py',
    'modding/m3at_headless_garment.py',
    'anim_scripts/loop_garments/common.py',
    'anim_scripts/loop_garments/loop_cut.py',
    'anim_scripts/loop_garments/loop_tool.py',
    'anim_scripts/loop_garments/loop_editor.py',
    'anim_scripts/loop_garments/learn_loops.py',
    'anim_scripts/loop_garments/loops.json',
    'anim_scripts/loop_garments/garments.json',
    'anim_scripts/make_duster.py',
    'anim_scripts/reweight_skirt.py',
    'Models/bases/burkaHood.glb',
] + ['Models/bases/skirts/' + n for n in sorted(os.listdir(os.path.join(ROOT, 'Models', 'bases', 'skirts')))
     if n.endswith('.glb')]

README = """# M3AT's modding tools

The tools for making garments and gene parts for M3AT, as this copy of M3AT's body has them. They come with the mod, so
what you make with them fits the M3AT you have installed. Nothing here is loaded by the game.

- `modding/m3at_loops.py`: the loop tool. Cuts garments from M3AT's body along loops (their hems), from the command
  line, the way M3AT's own clothes are made. Guide: `Docs/Loops.md` (in the mod's folder, beside this one).

      blender -b --python "<this folder>/modding/m3at_loops.py" -- --lib <your folder> <command> ...

  It finds this M3AT by itself (give `--m3at` for another). Your loops and garments go in your own `--lib` folder,
  never in here: Steam replaces this folder when M3AT updates.
- `modding/m3at_garment_kit.py`: a Blender add-on for work by hand (import M3AT's body and rig, retexture or cut
  garments, gene parts, power armour frames, export). Guide: `Docs/Apparel.md`.
- `modding/m3at_headless_garment.py`: a quick garment from the body's faces by bone, from the command line.

`anim_scripts/` and `Models/` hold the scripts and parts the loop tool runs: leave them where they are.
Blender 4.2 or newer. The same tools, with the history of every change, are on GitHub
(https://github.com/MaruMirai/M3AT, `modding/`); that copy follows M3AT's work in progress, this one the release.
"""


def wanted():
    """{path in Tools/: bytes or source path}."""
    out = {rel: os.path.join(ROOT, rel) for rel in FILES}
    out['README.md'] = README.encode()
    return out


def differences():
    """What Tools/ lacks, has changed or has over what the sources would write."""
    want = wanted()
    have = set()
    for top, dirs, names in os.walk(OUT):
        for n in names:
            have.add(os.path.relpath(os.path.join(top, n), OUT).replace(os.sep, '/'))
    diff = []
    for rel, src in sorted(want.items()):
        path = os.path.join(OUT, rel)
        if rel not in have:
            diff.append('missing ' + rel)
        elif isinstance(src, bytes):
            if open(path, 'rb').read() != src:
                diff.append('changed ' + rel)
        elif not filecmp.cmp(src, path, shallow=False):
            diff.append('changed ' + rel)
    diff += ['extra ' + rel for rel in sorted(have - set(want))]
    return diff


def write():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    total = 0
    for rel, src in wanted().items():
        path = os.path.join(OUT, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if isinstance(src, bytes):
            with open(path, 'wb') as f:
                f.write(src)
        else:
            shutil.copyfile(src, path)
        total += os.path.getsize(path)
    print('bundle_tools: %d files, %.0f KB, in %s' % (len(wanted()), total / 1024, OUT))


if __name__ == '__main__':
    if '--check' in sys.argv:
        d = differences()
        if d:
            print('bundle_tools: Tools/ is out of date (python3 anim_scripts/bundle_tools.py):\n  ' + '\n  '.join(d))
            sys.exit(1)
        print('bundle_tools: Tools/ is up to date')
    else:
        write()
