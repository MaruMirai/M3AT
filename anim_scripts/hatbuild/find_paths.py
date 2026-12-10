# Prints the wornGraphicPath of each defName given, from the installed Workshop mods and the game (anim_scripts/hatbuild/).
# defName -> wornGraphicPath over installed Workshop mods and the game's Data (follows ParentName once or twice).
import glob, os, re, sys
W = os.path.expanduser('~/.local/share/Steam/steamapps/workshop/content/294100')
G = os.path.expanduser('~/.local/share/Steam/steamapps/common/RimWorld/Data')
defs = {}; abstract = {}
for f in glob.glob(W + '/*/**/Defs/**/*.xml', recursive=True) + glob.glob(G + '/*/Defs/**/*.xml', recursive=True):
    try: t = open(f, encoding='utf-8', errors='ignore').read()
    except: continue
    for m in re.finditer(r'<ThingDef\b([^>]*)>(.*?)</ThingDef>', t, re.S):
        attrs, body = m.group(1), m.group(2)
        dn = re.search(r'<defName>\s*([^<\s]+)', body)
        nm = re.search(r'Name="([^"]+)"', attrs)
        par = re.search(r'ParentName="([^"]+)"', attrs)
        wp = re.search(r'<wornGraphicPath>\s*([^<]+?)\s*<', body)
        rec = (wp.group(1) if wp else None, par.group(1) if par else None, f)
        if dn: defs[dn.group(1)] = rec
        if nm: abstract[nm.group(1)] = rec
for name in sys.argv[1:]:
    r = defs.get(name); hops = 0
    path = r[0] if r else None
    while r and not path and r[1] and hops < 4:
        r = abstract.get(r[1]); hops += 1
        path = r[0] if r else None
    print(name, path or '-', defs.get(name, ('', '', '-'))[2])
