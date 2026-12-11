"""Fits the autotest camera to a game picture by a prop's outline, to find which of the camera's numbers (AutoTest.Pose:
look point, height, distance, yaw, pitch, field of view) differ from the game's when prop_lineup.py's render doesn't
line up.

  python3 camera_fit.py [--write] <spec .json> [<spec .json> ...] [-- param ...]   (camera; default dx dz height)
  python3 camera_fit.py --figure <spec .json> [...] [-- param ...]                  (the figure; default fx fz fsize)

The prop (the spec's first) is projected as the game's camera would (Unity's Euler(pitch, yaw, 0), vertical field of
view), its triangles filled (PIL) into a silhouette, and scored by how dark the game picture is along the silhouette's
edge: IsoRim draws a black toon outline round every model. A plain downhill simplex over the freed numbers."""
import sys, os, json, math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
_argv = sys.argv; sys.argv = sys.argv[:1]
import prop_lineup
sys.argv = _argv

SCALE = 0.5   # the picture is scored at half size

def camera(spec, p=None):
    """The game's camera for the spec (AutoTest.Pose): eye, forward, right, up (game axes) and the tangent of half the
    vertical field of view. p: corrections (dx, dz, height, dyaw, dpitch added; dist, fov factors); None: the spec's camfit."""
    p = spec.get('camfit', {}) if p is None else p
    yaw = math.radians(spec['yaw'] + (90.0 if spec.get('view', 'a') == 'b' else 0.0) + p.get('dyaw', 0.0))
    pitch = math.radians(spec.get('pitch', 22.0) + p.get('dpitch', 0.0))
    d = spec.get('dist', 4.5) * p.get('dist', 1.0)
    fwd = np.array([math.sin(yaw) * math.cos(pitch), -math.sin(pitch), math.cos(yaw) * math.cos(pitch)])
    right = np.array([math.cos(yaw), 0.0, -math.sin(yaw)])
    up = np.cross(fwd, right)   # (pitched down, up leans forward)
    lx, lz = spec['look']
    target = np.array([lx + p.get('dx', 0.0), spec.get('height', 0.6) + p.get('height', 0.0), lz + p.get('dz', 0.0)])
    flat = np.array([math.sin(yaw), 0.0, math.cos(yaw)])
    eye = target - flat * d * math.cos(pitch) + np.array([0, 1.0, 0]) * d * math.sin(pitch)
    return eye, fwd, right, up, math.tan(math.radians(spec.get('fov', 50.0) * p.get('fov', 1.0)) / 2)

def project(spec, p, pts, W, H):
    eye, fwd, right, up, th = camera(spec, p)
    c = pts - eye; z = c @ fwd
    x = (c @ right) / z / (th * W / H); y = (c @ up) / z / th
    return np.stack([(x + 1) * W / 2, (1 - y) * H / 2], 1), z

def silhouette(spec, p, verts, faces, W, H):
    uv, z = project(spec, p, verts, W, H)
    im = Image.new('L', (W, H), 0); dr = ImageDraw.Draw(im)
    for f in faces:
        if min(z[f]) <= 0.05: continue
        dr.polygon([tuple(uv[i]) for i in f], fill=255)
    return np.asarray(im) > 0

def grow(m, n=3):
    for _ in range(n):
        g = m.copy(); g[1:] |= m[:-1]; g[:-1] |= m[1:]; g[:, 1:] |= m[:, :-1]; g[:, :-1] |= m[:, 1:]; m = g
    return m

def rim_score(dark, m, keep=None, width=4):
    """How well a silhouette's edge sits inside IsoRim's black outline, which is drawn round a model's edge outward (about
    width pixels at the scoring size): the picture's darkness in a band that wide just outside the silhouette (lower is
    better). Too small a silhouette puts the band on the model's own light faces, too large on the ground beyond the
    outline, so neither the place nor the size is biased (darkness on the edge itself pulled fits ~4% too big).
    keep: rows from which on to count (None: all)."""
    out = grow(m, width) & ~m
    if keep is not None: out[:keep] = False
    return -dark[out].mean() if out.any() else 0.0

def edge(m):
    e = np.zeros_like(m)
    e[1:, :] |= m[1:, :] != m[:-1, :]; e[:, 1:] |= m[:, 1:] != m[:, :-1]
    return e

def prop_points(spec):
    """Every prop's vertices about its own place (game model space, turned), each vertex's place, and the faces (one
    list over all props), so a fit can scale each about its own place."""
    local, at, faces, n = [], [], [], 0
    for pr in spec.get('props', []):
        v, fs = prop_lineup.read_obj(pr['obj'])
        local.append(prop_lineup.unity_yaw(v * pr.get('scale', 1.0), pr.get('yaw', 0.0))); at.append(np.tile(np.array(pr['at'], dtype=float), (len(v), 1)))
        faces += [[i + n for i in f] for f in fs]; n += len(v)
    return np.concatenate(local), np.concatenate(at), faces

def placed(local, at, p):
    s = np.array([p.get('pscale', 1.0), p.get('pscale', 1.0) * p.get('pheight', 1.0), p.get('pscale', 1.0)])
    return local * s + at + np.array([p.get('px', 0.0), 0.0, p.get('pz', 0.0)])

def load_view(spec_path):
    spec = json.load(open(spec_path))
    pic = Image.open(spec['picture']).convert('L'); W, H = int(pic.width * SCALE), int(pic.height * SCALE)
    dark = 1.0 - np.asarray(pic.resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(2)), dtype=float) / 255.0
    return spec, dark, W, H

def fit_figure(paths, free):
    """With each view's camera as fitted (its spec's camfit), fits where the figure is drawn, the same in every view: fx,
    fz (cells moved), fsize (a factor about its feet). Scored as the prop is but only along the edge below the neck: the
    game's figure has hair, clothes and a pack that the bare render lacks, which the head and shoulders would fit to.
    The posed figure is <spec's folder>/<spec name>/figure_mesh.npz (prop_lineup.py)."""
    views = []
    for path in paths:
        spec, dark, W, H = load_view(path); at = np.array(spec['figure']['at'], dtype=float)
        d = np.load(os.path.join(os.path.splitext(path)[0], 'figure_mesh.npz'))
        views.append((path, spec, dark, W, H, at, d['v'], d['f'], at + np.array([0.0, float(os.environ.get('FIG_FROM', '0.72')) * (d['v'][:, 1].max() - at[1]), 0.0])))
    start = {'fx': 0.0, 'fy': 0.0, 'fz': 0.0, 'fsize': 1.0}; steps = {'fx': 0.08, 'fy': 0.05, 'fz': 0.08, 'fsize': 0.05}

    def moved(pts, at, p):
        return (pts - at) * p.get('fsize', 1.0) + at + np.array([p.get('fx', 0.0), p.get('fy', 0.0), p.get('fz', 0.0)])

    def mask(view, p):
        """The figure's silhouette moved by p, and the picture row its neck is at."""
        path, spec, dark, W, H, at, v0, faces, neck = view
        uv, z = project(spec, None, moved(v0, at, p), W, H)
        im = Image.new('L', (W, H), 0); dr = ImageDraw.Draw(im)
        for f in faces:
            dr.polygon([tuple(uv[i]) for i in f], fill=255)
        return np.asarray(im) > 0, project(spec, None, moved(neck[None], at, p), W, H)[0][0, 1]

    def score(x):
        p = dict(start); p.update(zip(free, x)); t = 0.0
        for view in views:
            m, row = mask(view, p); t += rim_score(view[2], m, int(max(row, 0)))
        return t / len(views)

    x = np.array([start[k] for k in free])
    for rnd in range(3):
        x = simplex(score, x, free, steps)
    best = dict(start); best.update(zip(free, x))
    print('figure at the spec: %.4f, fitted: %.4f' % (score(np.array([start[k] for k in free])), score(x)), json.dumps({k: round(float(v), 4) for k, v in zip(free, x)}))
    for view in views:
        rgb = np.asarray(Image.open(view[1]['picture']).convert('RGB').resize((view[3], view[4]), Image.LANCZOS)).copy()
        rgb[edge(mask(view, start)[0])] = (255, 40, 40); rgb[edge(mask(view, best)[0])] = (40, 255, 40)
        out = os.path.splitext(view[0])[0] + '_figfit.png'; Image.fromarray(rgb).save(out); print(out)
    return best

def fit_camera(paths, free, write=False):
    """Fits camera corrections (and prop ones, if freed) shared by every view to their props' outlines; with write, puts
    the camera's into each spec as its camfit."""
    views = []
    for path in paths:
        spec, dark, W, H = load_view(path); local, at, faces = prop_points(spec)
        views.append((path, spec, dark, W, H, local, at, faces))
    start = {'dx': 0.0, 'dz': 0.0, 'height': 0.0, 'dist': 1.0, 'fov': 1.0, 'dyaw': 0.0, 'dpitch': 0.0, 'pscale': 1.0, 'pheight': 1.0, 'px': 0.0, 'pz': 0.0}
    steps = {'dx': 0.15, 'dz': 0.15, 'height': 0.15, 'dist': 0.08, 'fov': 0.06, 'dyaw': 2.0, 'dpitch': 2.0, 'pscale': 0.06, 'pheight': 0.06, 'px': 0.1, 'pz': 0.1}

    def score(x):
        p = dict(start); p.update(zip(free, x))
        return sum(rim_score(v[2], silhouette(v[1], p, placed(v[5], v[6], p), v[7], v[3], v[4])) for v in views) / len(views)

    x0 = np.array([start[k] for k in free])
    for rnd in range(int(os.environ.get('FIT_ROUNDS', '4'))):
        x0 = simplex(score, x0, free, steps)
        print('round %d: %.4f' % (rnd, score(x0)), json.dumps({k: round(float(v), 4) for k, v in zip(free, x0)}))
    best = dict(start); best.update(zip(free, x0))
    print('at the spec: %.4f, fitted: %.4f' % (score(np.array([start[k] for k in free])), score(x0)))
    cam = {k: round(float(best[k]), 4) for k in free if k in ('dx', 'dz', 'height', 'dist', 'fov', 'dyaw', 'dpitch')}
    for path, spec, dark, W, H, local, at, faces in views:
        rgb = np.asarray(Image.open(spec['picture']).convert('RGB').resize((W, H), Image.LANCZOS)).copy()
        rgb[edge(silhouette(spec, start, placed(local, at, start), faces, W, H))] = (255, 40, 40)
        rgb[edge(silhouette(spec, best, placed(local, at, best), faces, W, H))] = (40, 255, 40)
        out = os.path.splitext(path)[0] + '_camfit.png'; Image.fromarray(rgb).save(out); print(out)
        if write:
            raw = json.load(open(path)); raw['camfit'] = cam; json.dump(raw, open(path, 'w'), indent=1)
    return best

def main():
    """camera_fit.py [--figure] [--write] spec.json [spec.json ...] [-- param ...]: several specs are views of one scene,
    fitted together (one set of corrections). Params default to dx dz height (camera) or fx fz fsize (--figure)."""
    args = sys.argv[1:]; free = []
    if '--' in args: i = args.index('--'); free = args[i + 1:]; args = args[:i]
    figure = '--figure' in args; write = '--write' in args; paths = [a for a in args if not a.startswith('--')]
    if figure: fit_figure(paths, free or ['fx', 'fz', 'fsize'])
    else: fit_camera(paths, free or ['dx', 'dz', 'height'], write)

def simplex(score, x0, free, steps):
    pts = [x0] + [x0 + np.eye(len(free))[i] * steps[free[i]] for i in range(len(free))]
    vals = [score(x) for x in pts]
    for it in range(250):
        o = np.argsort(vals); pts = [pts[i] for i in o]; vals = [vals[i] for i in o]
        c = np.mean(pts[:-1], 0); xr = c + (c - pts[-1]); fr = score(xr)
        if fr < vals[0]:
            xe = c + 2 * (c - pts[-1]); fe = score(xe)
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]: pts[-1], vals[-1] = xr, fr
        else:
            xc = c + 0.5 * (pts[-1] - c); fc = score(xc)
            if fc < vals[-1]: pts[-1], vals[-1] = xc, fc
            else:
                pts = [pts[0]] + [pts[0] + 0.5 * (q - pts[0]) for q in pts[1:]]; vals = [vals[0]] + [score(q) for q in pts[1:]]
        if np.ptp(vals) < 1e-5 and it > 30: break
    return pts[int(np.argmin(vals))]

if __name__ == '__main__':
    main()
