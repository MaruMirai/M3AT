"""Puts kit builds into a test mod's M3AThair/ folder under the names the game looks for (a HairDef's texPath less
Things/Pawn/Humanlike/Hairs/, SkinnedFigure.Hair), so they are drawn in place of the built hair.

    python3 anim_scripts/hair_kit/install_test.py <styles.tsv> <kit folder> <mod folder> [grep pattern]

<mod folder> is previews/hair_kit/testmod (About.xml there); turn it on for an autotest run with
M3AT_ADD_MODS="marumirai.m3athairkittest=previews/hair_kit/testmod". The old M3AThair/ is emptied first.
"""
import os, re, shutil, sys

PREFIX = 'Things/Pawn/Humanlike/Hairs/'


def main():
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    tsv, kit, mod = sys.argv[1:4]
    pat = re.compile(sys.argv[4], re.I) if len(sys.argv) > 4 else None
    skip = set(open(os.environ['KIT_FALLBACK']).read().split()) if os.environ.get('KIT_FALLBACK') else set()   # fallback.py
    out = os.path.join(mod, 'M3AThair')
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    n = 0
    for line in open(tsv):
        src, name, dn, tex, base = line.rstrip('\n').split('\t')
        sid = re.sub(r'[^A-Za-z0-9_.\-]', '_', src + '__' + dn)
        if pat and not pat.search(line):
            continue
        if sid in skip:
            continue
        mesh = os.path.join(kit, sid + '.txt')
        if not os.path.exists(mesh):
            continue
        style = tex[len(PREFIX):] if tex.startswith(PREFIX) else tex
        dst = os.path.join(out, style)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.exists(dst + '.txt'):
            continue   # the first source listed wins (the game's own before a mod's copy)
        shutil.copy(mesh, dst + '.txt')
        shutil.copy(os.path.join(kit, sid + '.png'), dst + '.png')
        n += 1
    print('install_test: %d styles in %s' % (n, out))


if __name__ == '__main__':
    main()
