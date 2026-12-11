"""Every hairstyle installed (the game and its expansions, and every mod on disk, active or not), with where its sprites
are, for running the hair kit over all of them (anim_scripts/hair_kit/run_all.sh).

    python3 anim_scripts/hair_kit/styles.py <out.tsv>

Columns: source (the game's pack or the mod's Workshop id / folder), the mod's name, defName, texPath, sprite base
(an absolute path less _south.png, or zip:<texPath> for the game's packed art). A style whose sprites can't be found
is listed with base '-'. A retexture mod's art over another's is not applied here: each style is read from the mod
that defines it (or the game's zips).
"""
import glob, os, re, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import hair_sprites

GAME = hair_sprites.GAME
WORKSHOP = hair_sprites.WORKSHOP


def defs_in(root):
    """(defName, texPath) of every HairDef in the XML under root."""
    out = []
    for path in glob.glob(os.path.join(root, '**', '*.xml'), recursive=True):
        try:
            text = open(path, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        if '<HairDef' not in text:
            continue
        for m in re.finditer(r'<HairDef\b([^>]*)>(.*?)</HairDef>', text, re.S):
            attrs, body = m.group(1), m.group(2)
            if re.search(r'Abstract\s*=\s*"[Tt]rue"', attrs):
                continue
            dn = re.search(r'<defName>\s*([^<\s]+)', body)
            tp = re.search(r'<texPath>\s*([^<]+?)\s*</texPath>', body)
            if dn and tp:
                out.append((dn.group(1), tp.group(1)))
    return out


def textures_of(root):
    """Every Textures/ folder in a mod, any version's."""
    return [d for d in glob.glob(os.path.join(root, '**', 'Textures'), recursive=True) if os.path.isdir(d)]


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    rows = []
    seen = set()
    for pack in sorted(glob.glob(os.path.join(GAME, 'Data', '*'))):
        for dn, tp in defs_in(os.path.join(pack, 'Defs')):
            if tp in seen:
                continue
            seen.add(tp)
            rows.append((os.path.basename(pack), os.path.basename(pack), dn, tp, 'zip:' + tp))
    for root in sorted(glob.glob(os.path.join(WORKSHOP, '*')) + glob.glob(os.path.join(GAME, 'Mods', '*'))):
        about = os.path.join(root, 'About', 'About.xml')
        if not os.path.exists(about):
            continue
        defs = defs_in(root)
        if not defs:
            continue
        m = re.search(r'<name>\s*([^<]+?)\s*</name>', open(about, encoding='utf-8', errors='replace').read())
        name = m.group(1) if m else os.path.basename(root)
        texdirs = textures_of(root)
        for dn, tp in defs:
            key = (os.path.basename(root), tp)
            if key in seen:
                continue
            seen.add(key)
            base = '-'
            for td in texdirs:
                cand = os.path.join(td, tp)
                if os.path.exists(cand + '_south.png') and (os.path.exists(cand + '_east.png') or os.path.exists(cand + '_west.png')):
                    base = cand
                    break
            if base == '-':   # the game's own art, or another mod's (looked for in the active mods, then the game's zips)
                base = 'zip:' + tp
            rows.append((os.path.basename(root), name, dn, tp, base))
    with open(sys.argv[1], 'w') as f:
        for r in rows:
            f.write('\t'.join(r) + '\n')
    found = sum(1 for r in rows if r[4] != '-')
    print('%d hairstyles, %d with sprites found, from %d sources' % (len(rows), found, len({r[0] for r in rows})))


if __name__ == '__main__':
    main()
