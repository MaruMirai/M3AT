"""Gathers the gene parts other mods draw, from their XML and textures, for the gene part matcher trial.

python3 anim_scripts/gene_match/catalogue.py <out folder> [workshop id ...]

For each GeneDef with renderNodeProperties in the named Workshop mods (default: the gene mods installed on
2026-12-04), writes <out>/catalogue.json: the gene's defName, label, mod, exclusion tags, and per render node its
texture paths, parent tag (Head or Body), node class and the PNGs found for each facing (south, east, north; the west is
the east mirrored, as the game draws it). Defs are read from every load folder; a later version's def of the same name
wins. ParentName is followed within the mod.
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

WORKSHOP = os.path.expanduser("~/.local/share/Steam/steamapps/workshop/content/294100")
GENE_MODS = ["2891845502", "2910172297", "2920751126", "3260509684", "2880990495", "3114453100", "2883216840",
             "2878084431", "2884018485", "3165847953", "3236303965", "2927323805", "3164798809", "3264902258",
             "3528715850", "2880942803"]
FACINGS = ["south", "east", "north"]


def version_rank(path):
    m = re.search(r"/(1\.\d)/", path)
    return float(m.group(1)) if m else 0.0


def mod_name(folder):
    try:
        t = ET.parse(os.path.join(folder, "About", "About.xml")).getroot()
        return (t.findtext("name") or os.path.basename(folder)).strip()
    except Exception:
        return os.path.basename(folder)


def xml_files(folder):
    for root, _, files in os.walk(folder):
        if "/Defs" not in root and "/Patches" not in root:
            continue
        if "/Patches" in root:
            continue
        for f in files:
            if f.lower().endswith(".xml"):
                p = os.path.join(root, f)
                if version_rank(p) > 1.7:
                    continue
                yield p


def textures_index(folder):
    """Every PNG under a Textures folder, by its path below Textures (no extension), newest version last."""
    found = {}
    for root, _, files in os.walk(folder):
        i = root.find("/Textures")
        if i < 0:
            continue
        rel_root = root[i + len("/Textures"):].lstrip("/")
        for f in files:
            if f.lower().endswith((".png", ".dds")):
                key = os.path.join(rel_root, os.path.splitext(f)[0]).lower()
                prev = found.get(key)
                p = os.path.join(root, f)
                if prev is None or version_rank(p) >= version_rank(prev) and f.lower().endswith(".png"):
                    found[key] = p
    return found


def resolve(el, by_name):
    """The element with its ParentName chain merged under it (children of the child win by tag; lists kept from the
    nearest that has them)."""
    chain = [el]
    seen = set()
    while chain[-1].get("ParentName") and chain[-1].get("ParentName") not in seen:
        seen.add(chain[-1].get("ParentName"))
        parent = by_name.get(chain[-1].get("ParentName"))
        if parent is None:
            break
        chain.append(parent)
    merged = {}
    for e in reversed(chain):
        for c in e:
            merged[c.tag] = c
    return merged


def textures_of(node):
    paths = []
    for c in node.iter():
        tag = c.tag
        if tag.lower().startswith("texpath") and c.text and c.text.strip():
            paths.append(c.text.strip())
        elif tag == "li" and c.text and "/" in c.text and len(list(c)) == 0:
            paths.append(c.text.strip())
    seen = []
    for p in paths:
        if p not in seen:
            seen.append(p)
    return seen


def pictures(tex, index):
    out = {}
    for f in FACINGS:
        p = index.get((tex + "_" + f).lower())
        if p:
            out[f] = p
    if not out:
        p = index.get(tex.lower())
        if p:
            out["south"] = p
    return out


def main():
    out = sys.argv[1]
    mods = sys.argv[2:] or GENE_MODS
    os.makedirs(out, exist_ok=True)
    genes = {}
    for mid in mods:
        folder = os.path.join(WORKSHOP, mid)
        if not os.path.isdir(folder):
            continue
        name = mod_name(folder)
        index = textures_index(folder)
        defs = []
        by_name = {}
        for path in sorted(xml_files(folder), key=version_rank):
            try:
                root = ET.parse(path).getroot()
            except Exception:
                continue
            for el in root:
                if not isinstance(el.tag, str) or not el.tag.endswith("GeneDef"):
                    continue
                if el.get("Name"):
                    by_name[el.get("Name")] = el
                defs.append((path, el))
        for path, el in defs:
            if el.get("Abstract", "").lower() == "true":
                continue
            m = resolve(el, by_name)
            dn = m.get("defName")
            rnp = m.get("renderNodeProperties")
            if dn is None or rnp is None:
                continue
            nodes = []
            for li in rnp.findall("li"):
                texs = textures_of(li)
                parent = (li.findtext("parentTagDef") or "").strip()
                found = [{"tex": t, "pictures": pictures(t, index)} for t in texs]
                nodes.append({"class": li.get("Class", ""), "parent": parent, "textures": found,
                              "drawSize": (li.findtext("drawSize") or "").strip()})
            ex = [x.text.strip() for x in (m["exclusionTags"].findall("li") if "exclusionTags" in m else []) if x.text]
            genes[dn.text.strip()] = {"defName": dn.text.strip(), "label": (m["label"].text or "").strip() if "label" in m else "",
                                      "mod": name, "workshop": mid, "file": path, "exclusionTags": ex, "nodes": nodes}
    with open(os.path.join(out, "catalogue.json"), "w") as f:
        json.dump(genes, f, indent=1)
    n_pic = sum(1 for g in genes.values() for n in g["nodes"] for t in n["textures"] if t["pictures"])
    print("%d genes with render nodes, %d node textures with pictures" % (len(genes), n_pic))
    per = {}
    for g in genes.values():
        per[g["mod"]] = per.get(g["mod"], 0) + 1
    for k, v in sorted(per.items(), key=lambda kv: -kv[1]):
        print("  %3d  %s" % (v, k))


if __name__ == "__main__":
    main()
