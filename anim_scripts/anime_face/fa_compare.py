"""FA lid covers beside the procedural eyes made from their measurements (fa_params.py)."""
import json, numpy as np, study, face_art as fa, fa_params
from PIL import Image
res = json.load(open("../../previews/anime_faces_2026-12-12/inv/fa_lids.json"))
pick = res[::max(1, len(res) // 18)][:18]
ims, lab = [], []
S = 220
for m in pick:
    im = np.asarray(Image.open(m["file"]).convert("RGBA")).astype(np.float32) / 255
    sep = m["sep_px"]; W = im.shape[1]; cy = m["eye_v_px"]
    half = 1.3 * sep / 2 * 2  # 1.3 IPD each way
    x0, x1 = int(W / 2 - half), int(W / 2 + half); y0, y1 = int(cy - half * 0.6), int(cy + half * 1.4)
    crop = im[max(y0, 0):y1, max(x0, 0):x1]
    bg = np.ones_like(crop[..., :3]) * np.array([1.0, 0.86, 0.78])
    # the cover's own skin is drawn by FA from the head; show its alpha with the lash ink
    a = crop[..., 3:4]
    comp = bg * (1 - a) + crop[..., :3] * np.array([1.0, 0.86, 0.78]) * a  # FA tints the cover with the skin
    hole = fa_params.holes(crop[..., 3])
    comp[hole] = (0.97, 0.97, 1.0)
    comp[hole & (np.arange(hole.shape[1])[None, :] < hole.shape[1] // 2)] = (0.80, 0.86, 1.0)  # the measured one
    ims.append(np.asarray(Image.fromarray((comp * 255).astype(np.uint8)).resize((S, S))))
    p = fa_params.to_params(m); p.update(mouth_v=-5, nose=0, blush=0)
    ims.append(fa.flat_preview(p, size=S, span=2.6, centre_v=-0.3))
    name = m["file"].split("Lids/")[1].replace("/normal_cover_south.png", "")
    lab += ["FA " + name[:26], f"proc w{p['open_w']:.2f} h{p['open_h']:.2f} t{p['tilt']:.0f}"]
study.sheet(ims, 6, lab).save("../../previews/anime_faces_2026-12-12/renders/fa_vs_proc.png")
