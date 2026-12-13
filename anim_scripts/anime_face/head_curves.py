"""Design curves for gen_head.py measured from the models (IPD units, from the eyes' middle):
the face's half width and the midline's front depth by height, as medians over the avatars;
the whole head's (cranium included, which the avatars hide under hair) from kitsu. Writes
anim_scripts/anime_head/curves.json."""
import json, numpy as np, study, islands as isl, measure
OUT = "../anime_head/curves.json"
ZS = np.round(np.arange(-1.2, 1.95, 0.05), 3)

def slices(co, T, mid, ipd, zs, xband=0.08):
    """Each height's section through the triangles: half width, the midline's front and back."""
    hw, fr, bk = [], [], []
    for z in zs:
        S = (measure.section(co, T, 2, mid[2] + z * ipd) - mid) / ipd
        if len(S) < 3: hw.append(None); fr.append(None); bk.append(None); continue
        hw.append(float(np.abs(S[:, 0]).max()))
        m = S[np.abs(S[:, 0]) < xband]
        if len(m) == 0:  # few crossings near the middle: the nearest to it each side
            m = S[np.argsort(np.abs(S[:, 0]))[:4]]
        fr.append(float(m[:, 1].min())); bk.append(float(m[:, 1].max()))
    return hw, fr, bk

res = {"z": ZS.tolist(), "avatars": {}}
M = {m["model"]: m for m in json.load(open("../../previews/anime_faces_2026-12-12/inv/measurements.json"))}
for n in ["liqu", "coco", "nyasuka", "raddoll", "chocolat", "haolan_low", "luu"]:
    h = study.Head(n); co = h.posed(); r = isl.islands(h.tri, len(co)); tr = r[h.tri[:, 0]]
    T = h.tri[tr == np.bincount(tr).argmax()]
    m = M[n]; ipd = m["ipd_m"]
    L, R = h.eyes["LeftEye"], h.eyes["RightEye"]
    mid = np.array([0, 0, 0.0]); mid[2] = (L[2] + R[2]) / 2 + m["iris_c"][2] * ipd
    # depth origin: the face plane at the eyes' middle height on the midline
    hw, fr, bk = slices(co, T, mid, ipd, ZS)
    f0 = [f for z, f in zip(ZS, fr) if f is not None and abs(z) < 0.03]
    off = f0[0] if f0 else 0
    res["avatars"][n] = {"half": hw, "front": [None if f is None else f - off for f in fr]}
# kitsu: the whole head
h = study.Head("kitsu", "Character_001"); co = h.posed(); r = isl.islands(h.tri, len(co)); tr = r[h.tri[:, 0]]
cen = co[h.tri].mean(1)
skin = max(np.unique(tr), key=lambda q: (tr == q).sum() if cen[tr == q].mean(0)[2] > 1.5 else 0)
T = h.tri[tr == skin]
mid = np.array([0, -0.184, 1.698]); ipd = 0.1903
hw, fr, bk = slices(co, T, mid, ipd, ZS)
f0 = [f for z, f in zip(ZS, fr) if f is not None and abs(z) < 0.03][0]
res["kitsu"] = {"half": hw, "front": [None if f is None else f - f0 for f in fr], "back": [None if b is None else b - f0 for b in bk]}
def med(key):
    out = []
    for i in range(len(ZS)):
        v = [a[key][i] for a in res["avatars"].values() if a[key][i] is not None]
        out.append(float(np.median(v)) if len(v) >= 3 else None)
    return out
res["median"] = {"half": med("half"), "front": med("front")}
json.dump(res, open(OUT, "w"), indent=0)
print("z     med_half  kitsu_half  med_front  kitsu_front kitsu_back")
for i, z in enumerate(ZS):
    if i % 2: continue
    f = lambda v: "   -  " if v is None else f"{v:6.3f}"
    print(f"{z:5.2f}  {f(res['median']['half'][i])}    {f(res['kitsu']['half'][i])}     {f(res['median']['front'][i])}    {f(res['kitsu']['front'][i])}    {f(res['kitsu']['back'][i])}")
