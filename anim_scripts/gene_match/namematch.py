"""Gene parts matched to M3AT's models by the words of their names: the trial of the rule ported to Source/GeneMatcher.cs.

python3 anim_scripts/gene_match/namematch.py <catalogue folder>

The silhouette matcher (match.py) picked the right model for about a third of AFU's pictures, though those models were
made from them: the 2D art and the chibi models differ too much in proportion. The names say what a part is far more
often ("vulpine ears", "gecko tail", "ram horns"). Words are taken from the texture's file name, the gene's defName and
its label. A kind (ear, tail, horn, wing) comes from the texture's words; a model from the first rule of that kind whose
word is among them. Parts with no rule's word stay built from their pictures.

Writes <folder>/namematch.json and <folder>/namematch_<kind>.png (each row the picture's front and side and the
model's front and side silhouettes), and prints the AFU check (check_afu.py's table) and counts.
"""
import json
import os
import re
import sys

from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import match as M  # noqa: E402
from check_afu import GENE as AFU_GENE, PICTURE as AFU_PICTURE  # noqa: E402

# Kept in step by hand with Source/GeneMatcher.cs. Per kind, in order: the first rule with a word in the part's words
# wins; a rule's words may need others with them ("+" words: all must be there) or be refused by some ("-" words).
# Values: a model file in Models/chibi ("#key" a variant), or a vanilla gene's defName drawn as its part.
RULES = {
    "ear": [
        (["lop", "lopped", "floppy", "droopy"], ["rabbit", "bunny", "hare", "lagomorph"], "ears_rabbit.txt#fold"),
        (["dwarf"], ["rabbit", "bunny"], "ears_rabbit.txt#dwarf"),
        (["rabbit", "bunny", "hare", "lagomorph", "leporine"], [], "ears_rabbit.txt"),
        (["fox", "vulpine", "kitsune", "fennec", "bat"], [], "ears_fox.txt"),
        (["rat", "mouse", "murine", "rodent", "ratkin"], [], "ears_rat.txt"),
        (["curly", "maltese", "floppy", "droopy", "lop", "lopped", "spaniel", "beagle"], [], "Ears_Floppy"),
        (["wolf", "canine", "lupine", "dog", "jackal", "husky", "lycan", "lycanthrope", "werewolf", "animus", "furry"], [], "ears_wolf.txt"),
        (["leopard", "snow"], ["cat", "feline"], "ears_cat.txt#maru"),
        (["cat", "feline", "kitty", "lynx", "neko", "tiger", "lion"], [], "Ears_Cat"),
        (["deer", "cervine", "elk", "reindeer", "moose", "fawn"], [], "ears_deer.txt"),
        (["pig", "boar", "swine", "porcine", "hog", "pigskin"], [], "ears_pig.txt"),
        (["fin", "fins", "frilled", "frill", "merfolk", "mermaid", "nereid", "fish", "aquatic", "axolotl", "dragon", "draconic"], [], "ears_fin.txt"),
        (["goblin", "troll", "ogre", "orc", "large", "big", "great", "long"], [], "ears_goblin.txt"),
        (["elf", "elven", "pointed", "pointy", "dryad", "gnome", "fairy", "fae", "demon", "imp", "devil"], [], "Ears_Pointed"),
    ],
    "tail": [
        (["fox", "vulpine", "kitsune", "fennec"], [], "tail_fox.txt"),
        (["wolf", "canine", "lupine", "dog", "jackal", "husky", "lycan", "lycanthrope", "werewolf"], [], "tail_wolf.txt"),
        (["rat", "mouse", "murine", "rodent", "ratkin"], [], "tail_rat.txt"),
        (["rabbit", "bunny", "hare", "lagomorph", "leporine"], [], "tail_rabbit.txt"),
        (["deer", "cervine", "elk", "reindeer", "fawn"], [], "tail_deer.txt"),
        (["pig", "boar", "swine", "porcine", "hog", "curled", "curly", "pigskin"], [], "tail_pig.txt"),
        (["snake", "serpent", "naga", "lamia", "eel"], [], "tail_snake.txt"),
        (["dragon", "draconic", "drakonori", "drake", "wyvern", "kobold", "dino", "spiked"], [], "tail_lizard_spiked.txt"),
        (["lizard", "gecko", "reptile", "reptilian", "saurid", "salamander", "iguana", "crocodile"], [], "tail_lizard.txt"),
        (["devil", "demon", "imp", "succubus", "incubus", "fiend"], [], "tail_devil.txt"),
        (["lion", "whip", "cow", "bovine", "ox", "elephant"], [], "tail_lion.txt"),
        (["furry", "fluffy", "squirrel", "bushy"], [], "Tail_Furry"),
        (["cat", "feline", "kitty", "lynx", "neko", "leopard", "tiger"], [], "Tail_Smooth"),
        (["small", "stub", "stubby", "short"], [], "tail_rabbit_small.txt"),
    ],
    "horn": [
        (["antler", "antlers", "deer", "cervine", "elk", "reindeer", "moose"], [], "horns_antlers.txt"),
        (["centre", "center", "single", "unicorn", "uni", "mono"], [], "horns_center.txt"),
        (["ram", "sheep", "goat", "devilsheep", "ovine", "caprine", "ibex", "rox"], [], "horns_demon.txt#ram"),
        (["dragon", "draconic", "drakonori", "drake", "reptilian", "wyvern"], [], "horns_demon.txt#back"),
        (["spiked", "spiky", "spike"], [], "horns_spiked.txt"),
        (["small", "young", "little"], ["jotun"], "horns_mini.txt"),
        (["demon", "devil", "bull", "yak", "ox", "bovine", "cow", "buffalo", "bison", "minotaur", "bendy", "arching", "jotun"], [], "horns_demon.txt"),
        (["oni", "small", "mini", "little", "nub", "nubs", "imp"], [], "horns_mini.txt"),
    ],
    "wing": [
        (["feather", "feathered", "feathery", "angel", "angelic", "holy", "pegasus", "phoenix", "bird", "avian", "harpy", "fluffy"], [], "wing_feather"),
        (["bat", "demon", "demonic", "devil", "imp", "succubus", "dragon", "draconic", "drakonori", "drake", "wyvern", "hidebound", "membrane", "leathery", "vampire", "gargoyle"], [], "wing_membrane"),
    ],
}

# Words that keep a part out of matching whatever else it says: not the animal's part, or more to it than one model.
NEVER = {"tentacle", "tentacles", "tentacled", "eldritch", "flesh", "crown", "quadruple", "quad", "chin", "malformed",
         "megaspider", "spelopede", "insect", "insectoid", "moth", "wasp", "bumbledrone", "drainer", "rainbow", "nereid"}


def words_of(*names):
    out = []
    for n in names:
        for part in re.split(r"[^A-Za-z0-9]+", n or ""):
            out += M.words(part)
    return set(w for w in out if w)


def match(kind, words):
    if words & NEVER:
        return None
    for anyof, need, model in RULES.get(kind, []):
        if words & set(anyof) and (not need or words & set(need)):
            return model
    return None


def model_file(model):
    """The model file a value is drawn as, for the sheet; None for a vanilla gene with no file here."""
    return {"Ears_Cat": "ears_cat.txt", "Tail_Smooth": "tail_cat.txt", "Ears_Floppy": "ears_floppy.txt",
            "Tail_Furry": "tail_furry.txt", "Ears_Pointed": None}.get(model, model)


def main():
    folder = sys.argv[1]
    cat = json.load(open(os.path.join(folder, "catalogue.json")))
    lib = M.library()
    views = {k: dict(v) for k, v in lib.items()}
    rows, seen = [], set()
    for g in cat.values():
        for node in g["nodes"]:
            for t in node["textures"]:
                if not t["pictures"] or t["tex"] in seen:
                    continue
                seen.add(t["tex"])
                file = t["tex"].split("/")[-1]
                kind = M.kind_of(t["tex"])
                w = words_of(file, g["defName"], g["label"])
                rows.append({"gene": g["defName"], "label": g["label"], "mod": g["mod"], "tex": t["tex"], "kind": kind,
                             "model": match(kind, w) if kind != "other" else None, "pictures": t["pictures"]})
    json.dump(rows, open(os.path.join(folder, "namematch.json"), "w"), indent=1)
    # AFU check.
    n = ok = 0
    for r in rows:
        if r["mod"].startswith("AFU"):
            want = AFU_PICTURE.get(r["tex"].split("/")[-1]) or AFU_GENE.get(r["gene"])
            if want is None:
                continue
            n += 1
            got = model_file(r["model"]) if r["model"] else None
            if got and got.split("#")[0] == want.split("#")[0]:
                ok += 1
            else:
                print("  AFU miss %-26s want %-24s got %s" % (r["tex"].split("/")[-1], want, r["model"]))
    print("AFU: right file by name %d of %d" % (ok, n))
    for kind in ("ear", "tail", "horn", "wing"):
        ks = [r for r in rows if r["kind"] == kind and not r["mod"].startswith("AFU")]
        hit = [r for r in ks if r["model"]]
        print("%s: %d of %d other mods' pictures matched" % (kind, len(hit), len(ks)))
        rows_k = sorted(ks, key=lambda r: (r["model"] is None, r["model"] or "", r["tex"]))
        N = M.N
        sheet = Image.new("RGB", (4 * (N + 2) + 330, len(rows_k) * (N + 4) + 4), (235, 235, 235))
        d = ImageDraw.Draw(sheet)
        for i, r in enumerate(rows_k):
            y = 2 + i * (N + 4)
            x = 2
            for view in ("south", "east"):
                p = r["pictures"].get(view)
                if p:
                    im = Image.open(p).convert("RGBA")
                    im.thumbnail((N, N))
                    bg = Image.new("RGBA", (N, N), (255, 255, 255, 255))
                    bg.alpha_composite(im, ((N - im.width) // 2, (N - im.height) // 2))
                    sheet.paste(bg.convert("RGB"), (x, y))
                x += N + 2
            mf = model_file(r["model"]) if r["model"] else None
            key = mf + "_L.txt+R" if mf in ("wing_feather", "wing_membrane") else mf
            if key and key in views[kind]:
                sheet.paste(M.to_rgb(views[kind][key]["south"], (90, 90, 160)), (x, y))
                sheet.paste(M.to_rgb(views[kind][key]["east"], (90, 140, 90)), (x + N + 2, y))
            x += 2 * (N + 2) + 4
            d.text((x, y + 2), "%s  (%s)" % (r["tex"].split("/")[-1][:30], r["label"][:24]), fill=(0, 0, 0))
            d.text((x, y + 14), r["mod"][:40], fill=(90, 90, 90))
            d.text((x, y + 26), r["model"] or "(built from its pictures)", fill=(0, 0, 170) if r["model"] else (170, 0, 0))
        sheet.save(os.path.join(folder, "namematch_%s.png" % kind))


if __name__ == "__main__":
    main()
