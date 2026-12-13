"""Offline study of anime avatar faces (dev_notes/anime_faces.md): load export_head.py's npz,
pose it with shape keys, and draw it with its textures by a small numpy rasteriser, the same
way for every model. Blender space as exported: Z up, the face looking down -Y.

Only for study: the models are licensed for their owner's use, so nothing they hold (mesh,
texture) goes into the mod.
"""
import json, os, sys
import numpy as np
from PIL import Image

INV = os.path.join(os.path.dirname(__file__), "../../previews/anime_faces_2026-12-12/inv")
MODELS = "/media/t/1A/3D Objects/Model/"
TEX = {  # material name -> texture file, under MODELS (the FBXs' own paths don't load)
    "bea": {"*": "Bea_1.3/PNG/tex_2048.png"},
    "chocolat": {"Chocolat_Face": "Chocolat_v1.02/Texture/Chocolat_Face.png",
                 "Chocolat_Face_effect": "Chocolat_v1.02/Texture/Chocolat_Face_effect.png"},
    "coco": {"RinalyCoco_Parts": "NFD_Rinaly_Coco_V2.00/tex/RinalyCoco_Parts.png",
             "RinalyCoco_Parts_Alpha": "NFD_Rinaly_Coco_V2.00/tex/RinalyCoco_Parts.png",
             "*": "NFD_Rinaly_Coco_V2.00/tex/RinalyCoco_Face.png"},
    "haolan": {"HAOLAN_Hair": "HAOLAN_Ver1/Texture/HAOLAN_Hair.png", "HAOLAN_Body": "HAOLAN_Ver1/Texture/HAOLAN_Body.png",
               "Face_Transparent": "HAOLAN_Ver1/Texture/Face_Transparent.png", "*": "HAOLAN_Ver1/Texture/HAOLAN_Face.png"},
    "liqu": {"M_fx": "Liqu_v1.4/Texture/Color/FX_D.png", "*": "Liqu_v1.4/Texture/Color/Face_D.png"},
    "luu": {"*": "大神ルゥ_Ver1.00/PNG/Face.png"},
    "nyasuka": {"Facial": "VRChat向け3Dモデル『ニャスカ！-Nyasuka!-』Ver1.00/png/Facial_option.png",
                "Hair_Shadow_Stencil": "VRChat向け3Dモデル『ニャスカ！-Nyasuka!-』Ver1.00/png/Facial_option.png",
                "*": "VRChat向け3Dモデル『ニャスカ！-Nyasuka!-』Ver1.00/png/Body.png"},
    "raddoll": {"Rad_Trans": "RadDollV2_v1.20/tex/Trans_Tex.png", "Rad_Eye": "RadDollV2_v1.20/tex/Eye_Tex.png",
                "*": "RadDollV2_v1.20/tex/Body_Tex.png"},
}
TEX["haolan_low"] = TEX["haolan"]
TEX["kitsu"] = {"*": os.path.abspath(os.path.join(os.path.dirname(__file__), "../../previews/anime_faces_2026-12-12/tex/kitsu_Character_001.png"))}
_texcache = {}


def texture(path):
    if path not in _texcache:
        im = Image.open(os.path.join(MODELS, path)).convert("RGBA")
        if im.size[0] > 2048:
            im = im.resize((2048, 2048), Image.LANCZOS)
        _texcache[path] = np.asarray(im).astype(np.float32) / 255
    return _texcache[path]


class Head:
    def __init__(self, name, mesh="Body"):
        self.name = name
        d = np.load(os.path.join(INV, name + ".npz"))
        meta = json.loads(bytes(d["meta"]))
        m = next(x for x in meta["meshes"] if x["name"] == mesh)
        t = m["tag"]
        self.eyes = {k.replace("_", ""): np.array(v) for k, v in meta["eyes"].items()}
        self.co = d[t + "__co"]
        self.tri = d[t + "__tri"]
        self.mat = d[t + "__mat"]
        self.uv = d[t + "__uv"]
        self.w = d[t + "__w"]
        self.matnames = [x["name"] for x in m["materials"]]
        self.keys = {}
        for i, k in enumerate(m["keys"]):
            self.keys[k] = (d[f"{t}__k{i}_i"], d[f"{t}__k{i}_d"])
        tm = TEX.get(name, {})
        self.tex = [tm.get(n, tm.get("*")) for n in self.matnames]

    def posed(self, weights=None):
        c = self.co.copy()
        for k, w in (weights or {}).items():
            i, dd = self.keys[k]
            c[i] += w * dd
        return c

    def head_mask(self):
        return self.w[:, 0] > 0.5


def view_matrix(yaw=0.0, pitch=0.0):
    """Rows: screen right, screen up, towards the viewer. yaw turns the camera round the head
    (degrees, + to the model's left), pitch lifts it (degrees, + from above)."""
    y, p = np.radians(yaw), np.radians(pitch)
    fwd = np.array([np.sin(y) * np.cos(p), np.cos(y) * np.cos(p), -np.sin(p)])  # camera looks along +Y at yaw 0
    to_viewer = -fwd
    right = np.cross(fwd, [0, 0, 1]); right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    return np.array([right, up, to_viewer])


def render(head, co, yaw=0, pitch=0, size=640, centre=None, span=None, bg=(0.35, 0.38, 0.42),
           wire=False, flat=None, cull=True, shade=0.0, ball=None, lit=None, sun=(0.35, -0.55, 0.75)):
    """Draw the head; returns an RGB uint8 array. span: world size shown across the picture."""
    R = view_matrix(yaw, pitch)
    if centre is None:
        hm = head.head_mask()
        centre = (co[hm].min(0) + co[hm].max(0)) / 2
    if span is None:
        hm = head.head_mask()
        span = (co[hm].max(0) - co[hm].min(0)).max() * 1.1
    p = (co - centre) @ R.T
    sx = (p[:, 0] / span + 0.5) * size
    sy = (0.5 - p[:, 1] / span) * size
    z = p[:, 2]
    img = np.zeros((size, size, 3), np.float32); img[:] = bg
    zb = np.full((size, size), -1e9, np.float32)
    T = head.tri
    a, b, c = co[T[:, 0]], co[T[:, 1]], co[T[:, 2]]
    n = np.cross(b - a, c - a)
    nl = np.linalg.norm(n, axis=1) + 1e-12
    facing = (n @ R[2]) / nl
    light = np.clip((n / nl[:, None]) @ np.array([0.3, -0.6, 0.75]), 0, 1)
    order = np.argsort(z[T].mean(1))  # far to near, for the blended pass
    for pass_ in (0, 1):
        for ti in order:
            if cull and facing[ti] <= 0:
                continue
            i0, i1, i2 = T[ti]
            xs = np.array([sx[i0], sx[i1], sx[i2]]); ys = np.array([sy[i0], sy[i1], sy[i2]])
            x0, x1 = int(max(np.floor(xs.min()), 0)), int(min(np.ceil(xs.max()), size - 1))
            y0, y1 = int(max(np.floor(ys.min()), 0)), int(min(np.ceil(ys.max()), size - 1))
            if x1 < x0 or y1 < y0:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            d = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
            if abs(d) < 1e-9:
                continue
            l0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / d
            l1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / d
            l2 = 1 - l0 - l1
            inside = (l0 >= -1e-4) & (l1 >= -1e-4) & (l2 >= -1e-4)
            if not inside.any():
                continue
            zz = l0 * z[i0] + l1 * z[i1] + l2 * z[i2]
            sub = zb[y0:y1 + 1, x0:x1 + 1]
            vis = inside & (zz > sub - (0 if pass_ == 0 else 1e-5))
            if not vis.any():
                continue
            if flat is not None:
                col = np.broadcast_to(np.array(flat(ti), np.float32), vis.shape + (3,)); al = np.ones(vis.shape, np.float32)
            else:
                tp = head.tex[head.mat[ti]]
                if tp is None:
                    col = np.broadcast_to(np.array([0.9, 0.2, 0.9], np.float32), vis.shape + (3,)); al = np.ones(vis.shape, np.float32)
                else:
                    tx = texture(tp)
                    uvt = head.uv[ti]
                    u = l0 * uvt[0, 0] + l1 * uvt[1, 0] + l2 * uvt[2, 0]
                    v = l0 * uvt[0, 1] + l1 * uvt[1, 1] + l2 * uvt[2, 1]
                    H, W = tx.shape[:2]
                    px = np.clip(((u % 1.0) * W).astype(int), 0, W - 1)
                    py = np.clip(((1 - v % 1.0) * H).astype(int), 0, H - 1)
                    s = tx[py, px]
                    col, al = s[..., :3], s[..., 3]
            if ball is not None and (lit is None or lit[ti]):
                # the game's face shading: a ball's normal, two tones
                P = l0[..., None] * co[i0] + l1[..., None] * co[i1] + l2[..., None] * co[i2]
                nb = P - ball; nb /= np.linalg.norm(nb, axis=-1, keepdims=True) + 1e-12
                lam = nb @ (np.asarray(sun) / np.linalg.norm(sun))
                col = col * np.where(lam > 0.05, 1.0, 0.84)[..., None]
            elif shade and (lit is None or lit[ti]):
                col = col * (1 - shade + shade * light[ti])
            tgt = img[y0:y1 + 1, x0:x1 + 1]
            if pass_ == 0:
                m = vis & (al >= 0.5)
                tgt[m] = col[m]; sub[m] = zz[m]
            else:
                m = vis & (al > 0.01) & (al < 0.5)
                if m.any():
                    tgt[m] = tgt[m] * (1 - al[m, None]) + col[m] * al[m, None]
    out = img
    if wire:
        from PIL import ImageDraw
        im = Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8))
        dr = ImageDraw.Draw(im)
        for ti in range(len(T)):
            if cull and facing[ti] <= 0:
                continue
            i0, i1, i2 = T[ti]
            zt = max(z[i0], z[i1], z[i2])
            # only edges not hidden: test the triangle centre against the z-buffer
            cx, cy = int((sx[i0] + sx[i1] + sx[i2]) / 3), int((sy[i0] + sy[i1] + sy[i2]) / 3)
            if 0 <= cx < size and 0 <= cy < size and zb[cy, cx] > zt + span * 0.01:
                continue
            dr.line([(sx[i0], sy[i0]), (sx[i1], sy[i1]), (sx[i2], sy[i2]), (sx[i0], sy[i0])], fill=wire if isinstance(wire, tuple) else (20, 20, 20), width=1)
        return np.asarray(im)
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)


def sheet(images, cols, labels=None, pad=4):
    from PIL import ImageDraw
    h, w = images[0].shape[:2]
    rows = (len(images) + cols - 1) // cols
    S = Image.new("RGB", (cols * (w + pad) + pad, rows * (h + pad + 18) + pad), (30, 30, 30))
    dr = ImageDraw.Draw(S)
    for i, im in enumerate(images):
        x = pad + (i % cols) * (w + pad); y = pad + (i // cols) * (h + pad + 18)
        S.paste(Image.fromarray(im), (x, y + 18))
        if labels:
            dr.text((x + 2, y + 2), labels[i], fill=(230, 230, 230))
    return S


def gbuffer(head, co, yaw=0, pitch=0, size=640, centre=None, span=None, smooth=True):
    """Rasterise positions and normals only (deferred shading): returns (pos, nrm, mask), each
    size x size, positions in the head's own space. smooth: vertex normals, else the facets'."""
    R = view_matrix(yaw, pitch)
    p = (co - centre) @ R.T
    sx = (p[:, 0] / span + 0.5) * size
    sy = (0.5 - p[:, 1] / span) * size
    z = p[:, 2]
    T = head.tri
    a, b, c = co[T[:, 0]], co[T[:, 1]], co[T[:, 2]]
    fn = np.cross(b - a, c - a)
    facing = fn @ R[2]
    fn = fn / (np.linalg.norm(fn, axis=1, keepdims=True) + 1e-12)
    vn = np.zeros_like(co)
    for k in range(3):
        np.add.at(vn, T[:, k], fn)
    vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12
    pos = np.zeros((size, size, 3), np.float32); nrm = np.zeros((size, size, 3), np.float32)
    zb = np.full((size, size), -1e9, np.float32)
    for ti in np.nonzero(facing > 0)[0]:
        i0, i1, i2 = T[ti]
        xs = np.array([sx[i0], sx[i1], sx[i2]]); ys = np.array([sy[i0], sy[i1], sy[i2]])
        x0, x1 = int(max(np.floor(xs.min()), 0)), int(min(np.ceil(xs.max()), size - 1))
        y0, y1 = int(max(np.floor(ys.min()), 0)), int(min(np.ceil(ys.max()), size - 1))
        if x1 < x0 or y1 < y0:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        d = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
        if abs(d) < 1e-9:
            continue
        l0 = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / d
        l1 = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / d
        l2 = 1 - l0 - l1
        inside = (l0 >= -1e-4) & (l1 >= -1e-4) & (l2 >= -1e-4)
        zz = l0 * z[i0] + l1 * z[i1] + l2 * z[i2]
        sub = zb[y0:y1 + 1, x0:x1 + 1]
        m = inside & (zz > sub)
        if not m.any():
            continue
        sub[m] = zz[m]
        P = l0[..., None] * co[i0] + l1[..., None] * co[i1] + l2[..., None] * co[i2]
        if smooth:
            N = l0[..., None] * vn[i0] + l1[..., None] * vn[i1] + l2[..., None] * vn[i2]
        else:
            N = np.broadcast_to(fn[ti], P.shape)
        pos[y0:y1 + 1, x0:x1 + 1][m] = P[m]; nrm[y0:y1 + 1, x0:x1 + 1][m] = N[m]
    return pos, nrm, zb > -1e8
