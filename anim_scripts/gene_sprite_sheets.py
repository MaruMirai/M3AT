"""Sprite sheets of another mod's gene parts, for modelling them by hand.

    python3 anim_scripts/gene_sprite_sheets.py <mod's version folder> <out folder> [--ref <folder>]

e.g. python3 anim_scripts/gene_sprite_sheets.py \
    ~/.local/share/Steam/steamapps/workshop/content/294100/2880942803/1.5 previews/gene_todo

Reads every GeneDef in <mod>/Defs with renderNodeProperties (texPath, texPaths, and Better Gene Graphics Framework's
GraphicsWithAge graphicPaths) and writes, per gene, <out>/sheets/<defName>.png: one row per picture variant (the game
picks one per pawn; with GraphicsWithAge, by age), columns south, east, north, west (west the east one mirrored where
the mod has none, as Graphic_Multi does). Each cell is the part over a faint vanilla head (head parts) or body (body
parts), as the game lays both on the same size of quad, tinted as the gene colours it (Hair a mid brown, Skin a light
skin tone; Custom left as drawn). Also <out>/genes.json: defName, label, head/body, colour type, the variants' names
and the sheet's size; and <out>/index.html from anim_scripts/gene_todo_template.html (the to-do page, whose plan is
AFU's), with any <out>/now/<defName>.jpg still of how M3AT draws it now. The reference head and body are Retextured Apparel's vanilla-style ones (Workshop 2042613316),
or --ref a folder with Male_Average_Normal_<facing>.png and Naked_Male_<facing>.png.
"""
import glob
import json
import os
import sys
import xml.etree.ElementTree as ET

from PIL import Image, ImageChops, ImageOps

CELL = 200                       # px a facing
FACINGS = ["south", "east", "north", "west"]
TINTS = {"Hair": (122, 84, 52), "Skin": (233, 190, 160)}
GHOST = 0.16                     # the reference head/body's opacity
DEFAULT_REF = os.path.expanduser(
    "~/.local/share/Steam/steamapps/workshop/content/294100/2042613316/Textures/Things/Pawn/Humanlike")


def genes(mod):
    found = []
    for f in sorted(glob.glob(os.path.join(mod, "Defs", "**", "*.xml"), recursive=True)):
        try:
            root = ET.parse(f).getroot()
        except ET.ParseError:
            continue
        for g in root.findall("GeneDef"):
            name = g.findtext("defName")
            nodes = g.findall("renderNodeProperties/li")
            if not name or not nodes:
                continue
            n = nodes[0]
            paths = [t.text.strip() for t in n.findall("texPaths/li")]
            if n.findtext("texPath"):
                paths.append(n.findtext("texPath").strip())
            ages = [t.text.strip() for t in g.findall(".//graphicPaths/li")]
            found.append({
                "defName": name,
                "label": g.findtext("label") or name,
                "description": (g.findtext("description") or "").strip(),
                "head": (n.findtext("parentTagDef") or "") == "Head",
                "colour": n.findtext("colorType") or "",
                "paths": ages or paths,
                "byAge": bool(ages),
                "ages": [a.text for a in g.findall(".//ages/li")],
            })
    return found


def picture(tex, path, facing):
    """The facing's picture, or None; west from east mirrored."""
    f = os.path.join(tex, path + "_" + facing + ".png")
    if os.path.exists(f):
        return Image.open(f).convert("RGBA"), False
    if facing == "west":
        e = os.path.join(tex, path + "_east.png")
        if os.path.exists(e):
            return ImageOps.mirror(Image.open(e).convert("RGBA")), True
    return None, False


def tinted(im, colour):
    # Some sprites carry a faint square of nearly clear pixels round the part: cleared, as the game's cutout drops them.
    im.putalpha(im.getchannel("A").point(lambda v: 0 if v < 24 else v))
    if colour not in TINTS:
        return im
    rgb = Image.new("RGBA", im.size, TINTS[colour] + (255,))
    out = ImageChops.multiply(im, rgb)
    out.putalpha(im.getchannel("A"))
    return out


def ghost(ref, head, facing):
    name = ("Male_Average_Normal_" if head else "Naked_Male_") + facing
    sub = "Heads/Male" if head else "Bodies"
    f = os.path.join(ref, sub, name + ".png") if os.path.isdir(os.path.join(ref, sub)) else os.path.join(ref, name + ".png")
    if not os.path.exists(f) and facing == "west":
        im, _ = ghost(ref, head, "east"), None
        return ImageOps.mirror(im) if im else None
    if not os.path.exists(f):
        return None
    im = Image.open(f).convert("RGBA").resize((CELL, CELL), Image.LANCZOS)
    a = im.getchannel("A").point(lambda v: int(v * GHOST))
    grey = Image.new("RGBA", im.size, (90, 100, 120, 255))
    grey.putalpha(a)
    return grey


def main():
    args = sys.argv[1:]
    ref = DEFAULT_REF
    if "--ref" in args:
        i = args.index("--ref")
        ref = args[i + 1]
        del args[i:i + 2]
    mod, out = args
    tex = os.path.join(mod, "Textures")
    os.makedirs(os.path.join(out, "sheets"), exist_ok=True)
    listed = []
    for g in genes(mod):
        rows = [p for p in g["paths"] if any(picture(tex, p, f)[0] for f in FACINGS)]
        if not rows:
            print("no pictures for", g["defName"])
            continue
        sheet = Image.new("RGBA", (CELL * 4, CELL * len(rows)), (0, 0, 0, 0))
        missing = []
        for r, p in enumerate(rows):
            for c, f in enumerate(FACINGS):
                back = ghost(ref, g["head"], f)
                if back:
                    sheet.alpha_composite(back, (c * CELL, r * CELL))
                im, mirrored = picture(tex, p, f)
                if im is None:
                    missing.append(f)
                    continue
                sheet.alpha_composite(tinted(im, g["colour"]).resize((CELL, CELL), Image.LANCZOS), (c * CELL, r * CELL))
        sheet.save(os.path.join(out, "sheets", g["defName"] + ".png"), optimize=True)
        g["variants"] = [os.path.basename(p) for p in rows]
        g["sheet"] = "sheets/" + g["defName"] + ".png"
        g["size"] = [CELL * 4, CELL * len(rows)]
        g["hidden"] = sorted(set(missing))   # facings the part isn't drawn in (behind the head or body there)
        del g["paths"]
        listed.append(g)
        print(g["defName"], len(rows), "variants")
    for g in listed:
        now = os.path.join(out, "now", g["defName"] + ".jpg")   # a still of how M3AT draws it now, if one was put there
        if os.path.exists(now):
            g["now"] = "now/" + g["defName"] + ".jpg"
    with open(os.path.join(out, "genes.json"), "w") as f:
        json.dump(listed, f, indent=1, ensure_ascii=False)
    # The to-do page (AFU's plan is written into the template): genes.json put in its place.
    template = os.path.join(os.path.dirname(__file__), "gene_todo_template.html")
    if os.path.exists(template):
        page = open(template, encoding="utf-8").read().replace("__GENES__", json.dumps(listed, ensure_ascii=False).replace("<", "\\u003c"))
        with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
            f.write(page)


if __name__ == "__main__":
    main()
