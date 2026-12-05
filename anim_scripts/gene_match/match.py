"""Trial of a gene part matcher: how well do other mods' gene pictures match M3AT's premade part models?

python3 anim_scripts/gene_match/match.py <catalogue folder> [--kinds ear,tail,horn,wing] [--sheet name]

Reads catalogue.py's catalogue.json, sorts each node texture into a kind by the words of its file name (ear, tail, horn,
wing; anything else is 'other' and not matched), and compares its pictures with every model of that kind in the mod's
Models/chibi (each shape key a model of its own; the feather wings as a pair). Both are made silhouettes: the picture's
opaque pixels; the model drawn flat from the front (south) and the side (east), orthographic. Each silhouette is cropped
to its box and laid in a square keeping its proportions, so size and place don't count, only shape. The score is the
mean over the views both have of the intersection over union (IoU) of the two, front counted double (the side picture is
often a guess by the artist, and a tail's front view is mostly hidden: for tails the side counts double instead).

Writes <folder>/matches.json (every part, its kind and the three best models with scores) and contact sheets
<folder>/sheet_<kind>_<n>.png: each row the picture's front and side, then the best model's, with the score.
"""
import json
import os
import re
import sys

import numpy as np
from PIL import Image, ImageDraw

CHIBI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "M3AT: Maru's 3D Animated Toons", "Models", "chibi")
N = 40            # silhouette square, pixels
ALPHA = 128       # opaque from this alpha


def words(name):
    return [w.lower() for w in re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+", name)]


def kind_of(tex):
    w = set(words(tex.split("/")[-1]))
    if w & {"ear", "ears"}:
        return "ear"
    if w & {"tail", "tails"}:
        return "tail"
    if w & {"wing", "wings"}:
        return "wing"
    if w & {"horn", "horns", "antler", "antlers", "roothorns"}:
        return "horn"
    return "other"


def read_model(path):
    verts, faces, keys = [], [], {}
    key = None
    with open(path) as f:
        for line in f:
            p = line.split()
            if not p:
                continue
            if p[0] == "v":
                verts.append([float(x) for x in p[1:4]])
            elif p[0] == "f":
                faces.append([int(x) for x in p[1:4]])
            elif p[0] == "key":
                key = p[1]
                keys[key] = {}
            elif p[0] == "d" and key:
                keys[key][int(p[1])] = [float(x) for x in p[2:5]]
    v = np.array(verts)
    out = {"": v}
    for k, d in keys.items():
        vk = v.copy()
        for i, dv in d.items():
            vk[i] += dv
        out[k] = vk
    return out, np.array(faces)


def raster(pts2, faces, n=N):
    """Fills the triangles of pts2 (x across, y up) into a mask, cropped to their box, kept in proportion."""
    lo = pts2.min(axis=0)
    hi = pts2.max(axis=0)
    span = max((hi - lo).max(), 1e-6)
    big = 4 * n
    img = Image.new("L", (big, big), 0)
    d = ImageDraw.Draw(img)
    off = (span - (hi - lo)) / 2
    for t in faces:
        q = [(((pts2[i][0] - lo[0] + off[0]) / span) * (big - 1), (1 - (pts2[i][1] - lo[1] + off[1]) / span) * (big - 1)) for i in t]
        d.polygon(q, fill=255)
    return np.array(img.resize((n, n), Image.BILINEAR)) >= 128


def model_views(v, faces):
    # Front (south): the picture's right is the figure's left (-x). Side (east): the picture's right is its front (-z).
    south = raster(np.stack([-v[:, 0], v[:, 1]], 1), faces)
    east = raster(np.stack([-v[:, 2], v[:, 1]], 1), faces)
    return {"south": south, "east": east}


def picture_mask(path, n=N):
    im = Image.open(path).convert("RGBA")
    a = np.array(im)[:, :, 3]
    ys, xs = np.nonzero(a >= ALPHA)
    if len(xs) == 0 or len(xs) > 0.97 * a.size:
        return None   # nothing drawn, or a picture with no transparency (a placeholder)
    crop = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = crop.shape
    s = max(h, w)
    sq = np.zeros((s, s), np.uint8)
    sq[(s - h) // 2:(s - h) // 2 + h, (s - w) // 2:(s - w) // 2 + w] = crop
    return np.array(Image.fromarray(sq).resize((n, n), Image.BILINEAR)) >= ALPHA


def chamfer(a, b):
    """Symmetric mean distance between two silhouettes, in parts of the square's side: each pixel of one to the nearest of
    the other, both ways. A thin curl inside a round blob is far from most of the blob, so a blob no longer matches
    everything, as it did by IoU."""
    pa = np.argwhere(a).astype(np.float32)
    pb = np.argwhere(b).astype(np.float32)
    if len(pa) == 0 or len(pb) == 0:
        return 1.0
    d = np.sqrt(((pa[:, None, :] - pb[None, :, :]) ** 2).sum(-1))
    return float((d.min(1).mean() + d.min(0).mean()) * 0.5 / a.shape[0])


def iou(a, b):
    u = np.logical_or(a, b).sum()
    return np.logical_and(a, b).sum() / u if u else 0.0


def library():
    lib = {"ear": [], "tail": [], "horn": [], "wing": []}
    for f in sorted(os.listdir(CHIBI)):
        if not f.endswith(".txt"):
            continue
        k = {"ears": "ear", "tail": "tail", "horns": "horn"}.get(f.split("_")[0])
        if k is None:
            continue
        shapes, faces = read_model(os.path.join(CHIBI, f))
        for key, v in shapes.items():
            lib[k].append((f + ("#" + key if key else ""), model_views(v, faces)))
    # The wings as pairs.
    for stem in ("wing_feather", "wing_membrane"):
        vs, fs, base = [], [], 0
        for side in ("L", "R"):
            shapes, faces = read_model(os.path.join(CHIBI, "%s_%s.txt" % (stem, side)))
            vs.append(shapes[""])
            fs.append(faces + base)
            base += len(shapes[""])
        lib["wing"].append((stem + "_L.txt+R", model_views(np.concatenate(vs), np.concatenate(fs))))
    return lib


def score(pic, model, kind):
    # The views that carry the shape: an ear's or horn's side picture is a blob over the head, and a tail's front one
    # is mostly hidden behind the body, so each kind is judged by one view (the other only if that one is missing).
    w = VIEWS[kind]
    tot = wsum = 0.0
    for view in ("south", "east"):
        if pic.get(view) is not None and w[view] > 0:
            tot += w[view] * max(0.0, 1.0 - 4.0 * chamfer(pic[view], model[view]))
            wsum += w[view]
    if wsum == 0:
        for view in ("south", "east"):
            if pic.get(view) is not None:
                tot += max(0.0, 1.0 - 4.0 * chamfer(pic[view], model[view]))
                wsum += 1.0
    return tot / wsum if wsum else 0.0


VIEWS = {"ear": {"south": 1.0, "east": 0.0}, "horn": {"south": 1.0, "east": 0.0},
         "wing": {"south": 1.0, "east": 0.0}, "tail": {"south": 0.0, "east": 1.0}}


def to_rgb(mask, colour):
    im = np.full((N, N, 3), 255, np.uint8)
    im[mask] = colour
    return Image.fromarray(im)


def main():
    folder = sys.argv[1]
    kinds = ["ear", "tail", "horn", "wing"]
    if "--kinds" in sys.argv:
        kinds = sys.argv[sys.argv.index("--kinds") + 1].split(",")
    cat = json.load(open(os.path.join(folder, "catalogue.json")))
    lib = library()
    results = []
    seen = set()
    for g in cat.values():
        for node in g["nodes"]:
            for t in node["textures"]:
                if not t["pictures"] or t["tex"] in seen:
                    continue
                seen.add(t["tex"])
                k = kind_of(t["tex"])
                if k not in kinds:
                    results.append({"gene": g["defName"], "mod": g["mod"], "tex": t["tex"], "kind": k})
                    continue
                pic = {v: picture_mask(p) for v, p in t["pictures"].items()}
                ranked = sorted(((score(pic, m, k), name) for name, m in lib[k]), reverse=True)[:3]
                results.append({"gene": g["defName"], "mod": g["mod"], "tex": t["tex"], "kind": k,
                                "pictures": t["pictures"], "best": [[n, round(s, 3)] for s, n in ranked]})
    json.dump(results, open(os.path.join(folder, "matches.json"), "w"), indent=1)
    libviews = {k: dict(v) for k, v in lib.items()}
    for k in kinds:
        rows = [r for r in results if r["kind"] == k and r.get("best")]
        rows.sort(key=lambda r: -r["best"][0][1])
        per = 40
        for page in range(0, len(rows), per):
            chunk = rows[page:page + per]
            cw = N * 2 + 8
            sheet = Image.new("RGB", (4 * cw + 2 * (N * 2 + 8) + 10, len(chunk) * (N + 6) + 4), (235, 235, 235))
            d = ImageDraw.Draw(sheet)
            for i, r in enumerate(chunk):
                y = 2 + i * (N + 6)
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
                x += 6
                for name, s in r["best"][:2]:
                    mv = libviews[k][name]
                    sheet.paste(to_rgb(mv["south"], (90, 90, 160)), (x, y))
                    sheet.paste(to_rgb(mv["east"], (90, 140, 90)), (x + N + 2, y))
                    d.text((x + 2, y + N - 11), "%.2f" % s, fill=(200, 0, 0))
                    x += 2 * N + 10
                d.text((x + 4, y + 4), r["tex"].split("/")[-1][:34], fill=(0, 0, 0))
                d.text((x + 4, y + 18), r["mod"][:34], fill=(80, 80, 80))
                d.text((x + 4, y + 32), r["best"][0][0][:34], fill=(0, 0, 160))
                d.text((x + 4, y + 46), r["best"][1][0][:34] if len(r["best"]) > 1 else "", fill=(0, 100, 0))
            sheet.save(os.path.join(folder, "sheet_%s_%d.png" % (k, page // per)))
    cnt = {}
    for r in results:
        cnt[r["kind"]] = cnt.get(r["kind"], 0) + 1
    print(cnt)
    for k in kinds:
        s = sorted(r["best"][0][1] for r in results if r["kind"] == k and r.get("best"))
        if s:
            print(k, "n=%d median best %.2f, >=0.6: %d, >=0.5: %d" % (len(s), s[len(s) // 2], sum(x >= 0.6 for x in s), sum(x >= 0.5 for x in s)))


if __name__ == "__main__":
    main()
