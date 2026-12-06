"""The grip review page: every weapon with the spots its hands hold it by, to check and set by eye instead of posing.

    ./autotest.sh gripsheet                      (the game writes autotest-latest/grip_review.json)
    python3 anim_scripts/grip_review.py [grip_review.json] [out.html]

Writes previews/grip_review.html (one file, the art and models inside it; open it in a browser). Each weapon's card has its
art and IsoRim's model as the game lays it into the art (rotate it by dragging), with the holding hand's spot (M, red) and
the other hand's (O, blue) as the game holds it now (Source/WeaponAnchors.cs). The model is drawn in the game's colours with its outline, and each spot as a pin through it (dots where it
enters and leaves the model, the marker at its middle). Faint marks are where they come from: the
posed table (rings, weapon_anchors.txt, from the stances), detection on the art (crosses, GripFinder) and the spots set
by hand (weapon_spots.txt). Drag a spot to move it; "Looks right" keeps it as it is; "One hand" says there is no other
hand. Save downloads weapon_spots.txt with every spot set: put it in "M3AT: Maru's 3D Animated Toons/Models/", where the
game reads it before the posed table. A spot is set for both ways of drawing the weapon ('any') unless the card's
"this way only" is ticked; "Use model detection" ticks it (model only, so the sprite keeps its grips). Save keeps every
line the file already had as it was (read from the mod's Models/weapon_spots.txt when the page is made), replacing only
a line for the same weapon, hand and way that was changed here.

Spots are places on the weapon's art: 0..1 across and up, in the sprite's own axes (before equippedAngleOffset turns it).
The art is found in weapon_sprites/<pack>/ (the game's, by texture path), else in the mod's own Textures folder, else
pulled from the game's Assets.zip (game_sprite.py)."""
import base64, glob, io, json, os, subprocess, sys
from PIL import Image
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "grip_detect"))
import model_detect   # noqa: E402  the 3D model grip detector (diamonds on the page)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MOD = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons")
SPRITES = os.path.join(ROOT, 'weapon_sprites')
PREFIX = 'Things/Item/Equipment/'
GAME_DATA = os.path.expanduser('~/.local/share/Steam/steamapps/common/RimWorld/Data')
CACHE = os.path.join(ROOT, 'previews', 'grip_review_art')
ART_SIZE = 256   # px: the art is shrunk to at most this for the page
KIND_ORDER = ['rifle', 'heavy', 'launcher', 'pistol', 'melee', 'bow']


def find_png(base, name):
    """base.png, or in base's folder a PNG named name (the texture the game drew: a stack's Beer_a, a unique look),
    either ignoring case; or base as a folder of looks: the one named name, else the first. None for none."""
    folder, stem = os.path.dirname(base), os.path.basename(base)
    if os.path.isdir(base):
        pngs = sorted(p for p in glob.glob(os.path.join(base, '*.png')) if not p.endswith('_m.png'))
        for p in pngs:
            if name and os.path.basename(p).lower().startswith(name.lower()):
                return p
        return pngs[0] if pngs else None
    if os.path.isdir(folder):
        files = {f.lower(): os.path.join(folder, f) for f in os.listdir(folder)}
        for want in ((name or '') + '.png', (name or '') + '.png.png', stem + '.png', stem + '.png.png', stem + '_a.png', stem + '_a.png.png'):
            if want.lower() in files and not want.startswith('.'):
                return files[want.lower()]
    return None


def art_file(e):
    """The PNG of an entry's art, or None."""
    tex, name = e['texPath'], (e.get('texName') or '').split('/')[-1]
    pack = os.path.basename(e['root'].rstrip('/')) if e['official'] else None
    roots = []
    if e['official']:
        rel = tex[len(PREFIX):] if tex.startswith(PREFIX) else tex
        roots += [os.path.join(SPRITES, pack, rel), os.path.join(CACHE, pack, tex)]
    else:
        for tdir in glob.glob(os.path.join(e['root'], '**', 'Textures'), recursive=True) + [os.path.join(e['root'], 'Textures')]:
            roots.append(os.path.join(tdir, tex))
    for base in roots:
        found = find_png(base, name)
        if found:
            return found
    if e['official']:   # not extracted yet: from the game's packed assets (Core's at the game's root, a DLC's in Data/<pack>)
        out = os.path.join(CACHE, pack)
        os.makedirs(out, exist_ok=True)
        zipf = os.path.join(GAME_DATA, pack, 'Assets.zip')
        if not os.path.isfile(zipf):
            zipf = os.path.join(os.path.dirname(GAME_DATA), 'Assets.zip')
        if os.path.isfile(zipf):
            subprocess.run([sys.executable, os.path.join(HERE, 'game_sprite.py'), zipf, tex, out],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            leaf = tex.split('/')[-1].lower()
            found = sorted(p for p in glob.glob(os.path.join(out, '**', '*.png'), recursive=True)
                           if os.path.basename(p).lower().startswith((name or leaf).lower()) and '_m.png' not in p)
            found = found or sorted(p for p in glob.glob(os.path.join(out, '**', '*.png'), recursive=True)
                                    if leaf in os.path.basename(p).lower() and '_m.png' not in p)
            if found:
                return found[0]
    return None


def art_data(path):
    """The art as a PNG data URL, shrunk to ART_SIZE at most."""
    im = Image.open(path).convert('RGBA')
    if max(im.size) > ART_SIZE:
        im.thumbnail((ART_SIZE, ART_SIZE))
    buf = io.BytesIO()
    im.save(buf, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()


SPOTS_FILE = os.path.join(ROOT, "M3AT: Maru's 3D Animated Toons", 'Models', 'weapon_spots.txt')


def read_spots(path=SPOTS_FILE):
    """weapon_spots.txt's lines as they are, by weapon: [way, spot, 'u v' or 'none none'], so Save keeps each line for the
    way of drawing it was set for (the gripsheet only says what applies to each way, not which line it came from), and
    keeps lines for weapons not in this run."""
    out = {}
    if os.path.exists(path):
        for line in open(path):
            f = line.split()
            if len(f) == 5 and not f[0].startswith('#') and f[1] in ('any', 'slab', 'model') and f[2] in ('main', 'off'):
                out.setdefault(f[0], []).append([f[1], f[2], f[3] + ' ' + f[4]])
    return out


def model_spots(e, scales):
    """The spots grip_detect/model_detect.py finds on the weapon's 3D model (model-drawn weapons only), else nulls."""
    none = {'main': None, 'off': None, 'how': ''}
    if e['variant'] != 'model' or not e.get('tris') or e.get('thrown') or e.get('type') == 'grenade':
        return none
    try:
        m, o, how, v = model_detect.detect(e, e.get('scale') or scales.get(e['def'], 0.6))
    except Exception as x:   # a model the detector can't read: no marks, the page still works
        return dict(none, how='failed: %s' % x)
    r = lambda p: [round(c, 4) for c in v.uv(p)] if p is not None else None
    return {'main': r(m), 'off': r(o), 'how': how}


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'autotest-latest', 'grip_review.json')
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'previews', 'grip_review.html')
    with open(src) as f:
        entries = json.load(f)
    weapons, order, missing = {}, [], []
    scales = model_detect.read_scales()
    for e in entries:
        w = weapons.get(e['def'])
        if w is None:
            path = art_file(e)
            if path is None:
                missing.append(e['def'])
            w = weapons[e['def']] = {k: e[k] for k in ('def', 'label', 'mod', 'kind', 'type', 'offset', 'thrown', 'drawSize')}
            w['tex'] = e['texPath']
            w['art'] = art_data(path) if path else None
            w['variants'] = {}
            order.append(e['def'])
        t = e['tris']
        w['variants'][e['variant']] = {k: e[k] for k in ('stance', 'posed', 'set', 'used', 'detected')}
        w['variants'][e['variant']]['tris'] = [round(x, 3) for x in t]
        w['variants'][e['variant']]['cols'] = e.get('cols', [])
        w['variants'][e['variant']]['mdet'] = model_spots(e, scales)
    # turrets' and mortars' guns are weapons no pawn holds; the rest by kind (KIND_ORDER), then name
    data = [weapons[d] for d in order if not weapons[d]['tex'].startswith('Things/Building/')]
    data.sort(key=lambda w: (KIND_ORDER.index(w['kind']) if w['kind'] in KIND_ORDER else len(KIND_ORDER), w['type'], w['label'] or w['def']))
    html = PAGE.replace('/*DATA*/null', json.dumps(data, separators=(',', ':')))
    html = html.replace('/*SPOTS*/null', json.dumps(read_spots(), separators=(',', ':')))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w') as f:
        f.write(html)
    print('%d weapons to %s%s' % (len(data), out, ('; no art for ' + ', '.join(missing)) if missing else ''))


PAGE = r'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>M3AT grip review</title>
<style>
:root { --bg:#1d1f23; --card:#2a2d33; --ink:#e8e6e1; --dim:#9aa0a8; --main:#ff5a4f; --off:#4fa3ff; --ok:#5bc37a; }
body { margin:0; font:14px/1.4 system-ui, sans-serif; background:var(--bg); color:var(--ink); }
header { position:sticky; top:0; z-index:5; background:#15171a; padding:10px 16px; display:flex; gap:12px; align-items:center; flex-wrap:wrap; border-bottom:1px solid #333; }
header h1 { font-size:16px; margin:0 8px 0 0; }
header input[type=search] { background:#2a2d33; color:var(--ink); border:1px solid #444; border-radius:4px; padding:5px 8px; width:220px; }
button, select { background:#3a3e46; color:var(--ink); border:1px solid #555; border-radius:4px; padding:4px 10px; cursor:pointer; font:inherit; }
button:hover { background:#474c56; }
button.primary { background:#2f6b3f; border-color:#3f8a52; }
.legend span { margin-right:12px; color:var(--dim); }
.legend b.m { color:var(--main); } .legend b.o { color:var(--off); }
main { display:grid; grid-template-columns:repeat(auto-fill, minmax(560px, 1fr)); gap:14px; padding:14px; }
.card { background:var(--card); border-radius:8px; padding:10px; border:2px solid transparent; }
.card.done { border-color:var(--ok); }
.card.edited { border-color:#d9a441; }
.card h2 { font-size:15px; margin:0; }
.card .sub { color:var(--dim); font-size:12px; margin-bottom:6px; }
.views { display:flex; gap:8px; }
canvas { background:#3b3f47; border-radius:4px; touch-action:none; }
canvas.art { cursor:crosshair; }
canvas.model { cursor:grab; background:#9aa0a8; }
.row { display:flex; gap:6px; flex-wrap:wrap; align-items:center; margin-top:6px; font-size:12px; }
.src { color:var(--dim); font-size:12px; margin-top:4px; }
.src b.m { color:var(--main); } .src b.o { color:var(--off); }
#out { position:fixed; inset:10% 15%; background:#111; border:1px solid #555; padding:10px; display:none; z-index:9; }
#out textarea { width:100%; height:85%; background:#000; color:#cfc; font:12px monospace; }
</style></head><body>
<header>
<h1>M3AT grip review</h1>
<input type="search" id="filter" placeholder="Filter by name, mod, kind">
<select id="show"><option value="all">All</option><option value="todo">Not set yet</option><option value="two">Two-handed</option><option value="edited">Changed here</option></select>
<span id="count"></span>
<button class="primary" id="save">Save weapon_spots.txt</button>
<button id="text">Show text</button>
<span class="legend"><span><b class="m">M</b> holding hand</span><span><b class="o">O</b> other hand</span><span>ring: posed</span><span>cross: detected on the art</span><span>diamond: detected on the model</span><span>drag on the art to move a spot; drag the model to turn it, wheel to zoom, double-click to reset</span></span>
</header>
<main id="cards"></main>
<div id="out"><textarea readonly></textarea><div class="row"><button id="close">Close</button></div></div>
<script>
const DATA = /*DATA*/null;
const SPOTS = /*SPOTS*/null || {};   // weapon_spots.txt as it was: def -> [[way, spot, 'u v'], ...]
const S = 256;   // canvas size, px
const cards = document.getElementById('cards');
const state = {};   // def -> {main, off, approved, edited, only}

function variantOf(w, v) { return w.variants[v] || w.variants.model || w.variants.slab; }
function startSpot(var_, which) {
  // as the game holds it now; else detected
  return var_.used[which] || var_.detected[which] || null;
}
function sourceOf(var_, which, st) {
  const v = st[which];
  const same = (a) => a && v && Math.abs(a[0]-v[0]) < 1e-3 && Math.abs(a[1]-v[1]) < 1e-3;
  if (st.edited && st.touched && st.touched[which]) return 'changed here';
  if (v === 'none') return 'one hand';
  if (!v) return 'none';
  if (v === 'none' || same(var_.set[which])) return v === 'none' ? 'one hand' : 'set (weapon_spots.txt)';
  if (same(var_.posed[which])) return 'posed (from the stance)';
  if (same(var_.detected[which])) return 'detected on the art';
  if (var_.mdet && same(var_.mdet[which])) return 'detected on the model';
  return 'from its kind';
}

function drawArt(c, w, var_, st) {
  const g = c.getContext('2d');
  g.clearRect(0, 0, S, S);
  if (w.img && w.img.complete) g.drawImage(w.img, 0, 0, S, S);
  if (c.dataset.wire === '1' && var_.tris.length) {
    g.strokeStyle = 'rgba(255,255,255,0.18)'; g.lineWidth = 0.6; g.beginPath();
    const t = var_.tris;
    for (let i = 0; i < t.length; i += 9) {
      g.moveTo((t[i]+0.5)*S, (0.5-t[i+1])*S); g.lineTo((t[i+3]+0.5)*S, (0.5-t[i+4])*S);
      g.lineTo((t[i+6]+0.5)*S, (0.5-t[i+7])*S); g.closePath();
    }
    g.stroke();
  }
  const ring = (p, col) => { if (!p) return; g.strokeStyle = col; g.lineWidth = 1.5; g.globalAlpha = 0.55; g.beginPath(); g.arc(p[0]*S, (1-p[1])*S, 9, 0, 7); g.stroke(); g.globalAlpha = 1; };
  const cross = (p, col) => { if (!p) return; const x = p[0]*S, y = (1-p[1])*S; g.strokeStyle = col; g.lineWidth = 1.5; g.globalAlpha = 0.6; g.beginPath(); g.moveTo(x-6,y-6); g.lineTo(x+6,y+6); g.moveTo(x+6,y-6); g.lineTo(x-6,y+6); g.stroke(); g.globalAlpha = 1; };
  ring(var_.posed.main, '#ff5a4f'); ring(var_.posed.off, '#4fa3ff');
  cross(var_.detected.main, '#ff5a4f'); cross(var_.detected.off, '#4fa3ff');
  // detected on the 3D model: diamonds
  const diamond = (p, col) => { if (!p) return; const x = p[0]*S, y = (1-p[1])*S; g.fillStyle = col; g.strokeStyle = '#fff'; g.lineWidth = 1.5;
    g.beginPath(); g.moveTo(x, y-7); g.lineTo(x+7, y); g.lineTo(x, y+7); g.lineTo(x-7, y); g.closePath(); g.globalAlpha = 0.75; g.fill(); g.globalAlpha = 1; g.stroke(); };
  if (var_.mdet) { diamond(var_.mdet.main, '#ff5a4f'); diamond(var_.mdet.off, '#4fa3ff'); }
  const dot = (p, col, label) => {
    if (!p || p === 'none') return;
    const x = p[0]*S, y = (1-p[1])*S;
    g.fillStyle = col; g.strokeStyle = '#000'; g.lineWidth = 2;
    g.beginPath(); g.arc(x, y, 8, 0, 7); g.fill(); g.stroke();
    g.fillStyle = '#fff'; g.font = 'bold 10px sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(label, x, y+0.5);
  };
  dot(st.main, '#ff5a4f', 'M'); dot(st.off, '#4fa3ff', 'O');
}

function depthAt(t, u, v) {
  // the model's surface middle (z) under a spot on the art: the nearest and furthest faces over it
  const x = u - 0.5, y = v - 0.5; let lo = Infinity, hi = -Infinity;
  for (let i = 0; i < t.length; i += 9) {
    const ax=t[i],ay=t[i+1],bx=t[i+3],by=t[i+4],cx=t[i+6],cy=t[i+7];
    const d = (by-cy)*(ax-cx)+(cx-bx)*(ay-cy); if (Math.abs(d) < 1e-9) continue;
    const l1 = ((by-cy)*(x-cx)+(cx-bx)*(y-cy))/d, l2 = ((cy-ay)*(x-cx)+(ax-cx)*(y-cy))/d, l3 = 1-l1-l2;
    if (l1 < -0.02 || l2 < -0.02 || l3 < -0.02) continue;
    const z = l1*t[i+2]+l2*t[i+5]+l3*t[i+8]; lo = Math.min(lo, z); hi = Math.max(hi, z);
  }
  return lo === Infinity ? 0 : (lo+hi)/2;
}

function edgesOf(var_) {
  // the model's edges, each with the faces either side (by corners rounded to 1e-3), for the outline: kept per model
  if (var_.edges) return var_.edges;
  const t = var_.tris, key = (i) => `${Math.round(t[i]*1000)},${Math.round(t[i+1]*1000)},${Math.round(t[i+2]*1000)}`;
  const map = new Map();
  for (let f = 0; f * 9 < t.length; f++) {
    const k = [key(f*9), key(f*9+3), key(f*9+6)], c = [f*9, f*9+3, f*9+6];
    for (let e = 0; e < 3; e++) {
      const a = k[e], b = k[(e+1)%3], id = a < b ? a + '|' + b : b + '|' + a;
      let rec = map.get(id);
      if (!rec) { rec = { a: c[e], b: c[(e+1)%3], faces: [] }; map.set(id, rec); }
      rec.faces.push(f);
    }
  }
  var_.edges = [...map.values()];
  return var_.edges;
}

function drawModel(c, w, var_, st) {
  const g = c.getContext('2d');
  g.clearRect(0, 0, S, S);
  const t = var_.tris, cols = var_.cols || [];
  if (!t.length) { g.fillStyle = '#9aa0a8'; g.font = '12px sans-serif'; g.textAlign = 'center'; g.fillText('drawn as its sprite (no model)', S/2, S/2); return; }
  const yaw = +c.dataset.yaw, pitch = +c.dataset.pitch;
  const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
  const zoom = +(c.dataset.zoom || 1);
  const P = (x, y, z) => { const x1 = cy*x + sy*z, z1 = -sy*x + cy*z; const y2 = cp*y - sp*z1, z2 = sp*y + cp*z1; return [(x1*0.95*zoom+0.5)*S, (0.5-y2*0.95*zoom)*S, z2]; };
  // light from the upper left front, as IsoRim's sun-ish key light; flat faces, a soft wrap so dark sides keep colour
  const L = [-0.35, 0.6, 0.72];
  const faces = [], facing = [];
  const n = t.length / 9;
  for (let f = 0; f < n; f++) {
    const i = f * 9;
    const a = P(t[i],t[i+1],t[i+2]), b = P(t[i+3],t[i+4],t[i+5]), d = P(t[i+6],t[i+7],t[i+8]);
    // the face's normal in view space
    const ux=b[0]-a[0], uy=-(b[1]-a[1]), uz=b[2]-a[2], vx=d[0]-a[0], vy=-(d[1]-a[1]), vz=d[2]-a[2];
    let nx = uy*vz-uz*vy, ny = uz*vx-ux*vz, nz = ux*vy-uy*vx; const len = Math.hypot(nx,ny,nz) || 1; nx/=len; ny/=len; nz/=len;
    const towards = nz;   // screen-facing sign (the soup's winding isn't trusted for culling: both sides lit)
    facing.push(towards);
    if (nz < 0) { nx = -nx; ny = -ny; nz = -nz; }
    const lit = 0.55 + 0.45 * Math.max(0, nx*L[0] + ny*L[1] + nz*L[2]);
    const r = cols.length ? cols[f*3] : 190, gr = cols.length ? cols[f*3+1] : 190, bl = cols.length ? cols[f*3+2] : 196;
    faces.push([(a[2]+b[2]+d[2])/3, a, b, d, `rgb(${Math.round(r*lit)},${Math.round(gr*lit)},${Math.round(bl*lit)})`]);
  }
  const order = faces.map((_, k) => k).sort((p, q) => faces[q][0] - faces[p][0]);
  for (const k of order) {
    const f = faces[k];
    g.fillStyle = f[4]; g.strokeStyle = f[4]; g.lineWidth = 0.7;   // (the stroke closes hairline gaps between faces)
    g.beginPath(); g.moveTo(f[1][0], f[1][1]); g.lineTo(f[2][0], f[2][1]); g.lineTo(f[3][0], f[3][1]); g.closePath(); g.fill(); g.stroke();
  }
  // outlines, as IsoRim's: the silhouette (an edge between a face turned toward and one turned away, or with one face)
  // dark and heavy, creases (faces meeting sharply) thin
  const normals = [];
  for (let f = 0; f < n; f++) {
    const i = f*9, ux=t[i+3]-t[i], uy=t[i+4]-t[i+1], uz=t[i+5]-t[i+2], vx=t[i+6]-t[i], vy=t[i+7]-t[i+1], vz=t[i+8]-t[i+2];
    let nx = uy*vz-uz*vy, ny = uz*vx-ux*vz, nz = ux*vy-uy*vx; const len = Math.hypot(nx,ny,nz) || 1; normals.push([nx/len, ny/len, nz/len]);
  }
  g.lineCap = 'round';
  for (const e of edgesOf(var_)) {
    let kind = 0;
    if (e.faces.length === 1) kind = 2;
    else {
      const [f0, f1] = e.faces;
      if ((facing[f0] > 0) !== (facing[f1] > 0)) kind = 2;
      else { const a = normals[f0], b = normals[f1]; if (Math.abs(a[0]*b[0]+a[1]*b[1]+a[2]*b[2]) < 0.75) kind = 1; }
    }
    if (!kind) continue;
    const p = P(t[e.a], t[e.a+1], t[e.a+2]), q = P(t[e.b], t[e.b+1], t[e.b+2]);
    g.strokeStyle = kind === 2 ? 'rgba(10,10,12,0.95)' : 'rgba(20,20,24,0.55)'; g.lineWidth = kind === 2 ? 2.2 : 1;
    g.beginPath(); g.moveTo(p[0], p[1]); g.lineTo(q[0], q[1]); g.stroke();
  }
  // the spots: a pin straight through the weapon at the spot (from its front face to its back), dots where it goes in
  // and out, and the marker on the surface facing the view: the game puts the palm on the weapon's surface there (on
  // whichever face is toward that hand; the model is the same both sides)
  const mark = (p, col, label) => {
    if (!p || p === 'none') return;
    const span = spanAt(t, p[0], p[1]);
    const x = p[0]-0.5, y = p[1]-0.5;
    const z0 = span ? span[0] - 0.04 : -0.05, z1 = span ? span[1] + 0.04 : 0.05;
    const near = span ? (P(x, y, span[0])[2] < P(x, y, span[1])[2] ? span[0] : span[1]) : 0;   // smaller depth is nearer
    const a = P(x, y, z0), b = P(x, y, z1), m = P(x, y, near);
    g.strokeStyle = '#000'; g.lineWidth = 4; g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke();
    g.strokeStyle = col; g.lineWidth = 2; g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke();
    if (span) for (const z of span) { const q = P(x, y, z); g.fillStyle = col; g.strokeStyle = '#000'; g.lineWidth = 1.5; g.beginPath(); g.arc(q[0], q[1], 3.5, 0, 7); g.fill(); g.stroke(); }
    g.fillStyle = col; g.strokeStyle = '#fff'; g.lineWidth = 2;
    g.beginPath(); g.arc(m[0], m[1], 8, 0, 7); g.fill(); g.stroke();
    g.fillStyle = '#fff'; g.font = 'bold 10px sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(label, m[0], m[1]+0.5);
  };
  mark(st.main, '#ff5a4f', 'M'); mark(st.off, '#4fa3ff', 'O');
}

function spanAt(t, u, v) {
  // the model's nearest and furthest faces over a spot on the art (z), or null where none is over it
  const x = u - 0.5, y = v - 0.5; let lo = Infinity, hi = -Infinity;
  for (let i = 0; i < t.length; i += 9) {
    const ax=t[i],ay=t[i+1],bx=t[i+3],by=t[i+4],cx=t[i+6],cy=t[i+7];
    const d = (by-cy)*(ax-cx)+(cx-bx)*(ay-cy); if (Math.abs(d) < 1e-9) continue;
    const l1 = ((by-cy)*(x-cx)+(cx-bx)*(y-cy))/d, l2 = ((cy-ay)*(x-cx)+(ax-cx)*(y-cy))/d, l3 = 1-l1-l2;
    if (l1 < -0.01 || l2 < -0.01 || l3 < -0.01) continue;
    const z = l1*t[i+2]+l2*t[i+5]+l3*t[i+8]; lo = Math.min(lo, z); hi = Math.max(hi, z);
  }
  return lo === Infinity ? null : [lo, hi];
}

function fmt(p) { return p === 'none' ? 'none' : p ? `(${p[0].toFixed(3)}, ${p[1].toFixed(3)})` : '—'; }

function render(card) {
  const w = card.w, st = state[w.def], var_ = variantOf(w, card.dataset.variant);
  drawArt(card.art, w, var_, st);
  drawModel(card.model, w, var_, st);
  card.src.innerHTML = `<b class="m">M</b> ${fmt(st.main)} ${sourceOf(var_, 'main', st)} &nbsp; <b class="o">O</b> ${fmt(st.off)} ${sourceOf(var_, 'off', st)}`
    + `<br>stance ${var_.stance || '—'}; detected M ${fmt(var_.detected.main)}, O ${fmt(var_.detected.off)}; posed M ${fmt(var_.posed.main)}, O ${fmt(var_.posed.off)}`
    + (var_.mdet && var_.mdet.main ? `<br>on the model M ${fmt(var_.mdet.main)}, O ${fmt(var_.mdet.off)} (${var_.mdet.how})` : '');
  card.classList.toggle('edited', !!st.edited && !st.approved);
  card.classList.toggle('done', !!st.approved || (!!var_.set.main && !st.edited));
  updateCount();
}

function makeCard(w) {
  const vs = Object.keys(w.variants);
  const v0 = w.variants.model ? 'model' : vs[0];
  const var_ = w.variants[v0];
  state[w.def] = { main: startSpot(var_, 'main'), off: var_.set.off === 'none' ? 'none' : var_.used.off, touched: {} };
  const card = document.createElement('div');
  card.className = 'card'; card.w = w; card.dataset.variant = v0;
  card.innerHTML = `<h2>${w.label || w.def}</h2><div class="sub">${w.def} · ${w.mod} · ${w.kind}, ${w.type}${w.offset ? ' · drawn turned ' + w.offset + '°' : ''}</div>`;
  const views = document.createElement('div'); views.className = 'views';
  const art = document.createElement('canvas'); art.width = art.height = S; art.className = 'art'; art.dataset.wire = '0';
  const model = document.createElement('canvas'); model.width = model.height = S; model.className = 'model';
  model.dataset.yaw = '0.6'; model.dataset.pitch = '0.35';
  views.append(art, model); card.append(views);
  card.art = art; card.model = model;
  const src = document.createElement('div'); src.className = 'src'; card.append(src); card.src = src;
  const row = document.createElement('div'); row.className = 'row';
  const btn = (label, fn, title) => { const b = document.createElement('button'); b.textContent = label; b.title = title || ''; b.onclick = fn; row.append(b); return b; };
  btn('Looks right', () => { state[w.def].approved = true; render(card); }, 'Keep both spots as they are now (Save writes them)');
  btn('Use detected', () => { const v = variantOf(w, card.dataset.variant); const st = state[w.def];
      if (v.detected.main) { st.main = v.detected.main; st.touched.main = 1; } if (v.detected.off) { st.off = v.detected.off; st.touched.off = 1; }
      st.edited = true; st.approved = false; render(card); }, 'Both spots from what the game finds on the art');
  btn('Use model detection', () => { const v = variantOf(w, card.dataset.variant); const st = state[w.def];
      if (!v.mdet || !v.mdet.main) return;
      st.main = v.mdet.main; st.touched.main = 1; st.off = v.mdet.off || 'none'; st.touched.off = 1;
      // found on the model, so saved for the model only: the sprite keeps its own grips
      st.only = 'model'; if (card.onlyBox) card.onlyBox.checked = true;
      st.edited = true; st.approved = false; render(card); }, 'Both spots from what the detector finds on the 3D model (diamonds); saved for the model only');
  btn('One hand', () => { const st = state[w.def]; st.off = 'none'; st.touched.off = 1; st.edited = true; st.approved = false; render(card); }, 'No other hand on it');
  btn('Add other hand', () => { const st = state[w.def]; const v = variantOf(w, card.dataset.variant);
      st.off = v.detected.off || v.posed.off || [Math.min(0.95, (st.main ? st.main[0] : 0.4) + 0.3), st.main ? st.main[1] : 0.5];
      st.touched.off = 1; st.edited = true; st.approved = false; render(card); }, 'Put a spot for the other hand to move');
  btn('Undo', () => { const v = variantOf(w, card.dataset.variant); state[w.def] = { main: startSpot(v, 'main'), off: v.used.off, touched: {} };
      if (card.onlyBox) card.onlyBox.checked = false; render(card); }, 'Back to what the game holds it by now');
  const wire = document.createElement('label'); wire.innerHTML = '<input type="checkbox"> model on the art';
  wire.firstChild.onchange = (e) => { art.dataset.wire = e.target.checked ? '1' : '0'; render(card); }; row.append(wire);
  if (vs.length > 1) {
    const sel = document.createElement('select');
    for (const v of vs) { const o = document.createElement('option'); o.value = v; o.textContent = v === 'model' ? 'as its model' : "as its sprite's slab"; sel.append(o); }
    sel.value = v0; sel.onchange = () => { card.dataset.variant = sel.value; render(card); }; row.append(sel);
    const only = document.createElement('label'); only.innerHTML = '<input type="checkbox"> this way only'; only.title = 'Save for this way of drawing it only, not both';
    only.firstChild.onchange = (e) => { state[w.def].only = e.target.checked ? card.dataset.variant : null; }; row.append(only);
    card.onlyBox = only.firstChild;
  }
  card.append(row);
  // dragging a spot on the art
  let drag = null;
  const at = (e) => { const r = art.getBoundingClientRect(); return [Math.min(1, Math.max(0, (e.clientX - r.left)/r.width)), Math.min(1, Math.max(0, 1 - (e.clientY - r.top)/r.height))]; };
  art.onpointerdown = (e) => {
    const p = at(e), st = state[w.def];
    const d = (q) => q && q !== 'none' ? Math.hypot(q[0]-p[0], q[1]-p[1]) : 9;
    drag = d(st.main) <= d(st.off) ? 'main' : 'off';
    if (drag === 'off' && (!st.off || st.off === 'none')) drag = 'main';
    art.setPointerCapture(e.pointerId); st[drag] = p; st.touched[drag] = 1; st.edited = true; st.approved = false; render(card);
  };
  art.onpointermove = (e) => { if (drag) { state[w.def][drag] = at(e); render(card); } };
  art.onpointerup = () => { drag = null; };
  // turning the model
  let turn = null;
  model.onpointerdown = (e) => { turn = [e.clientX, e.clientY, +model.dataset.yaw, +model.dataset.pitch]; model.setPointerCapture(e.pointerId); };
  model.onpointermove = (e) => { if (!turn) return; model.dataset.yaw = turn[2] + (e.clientX - turn[0]) * 0.01;
    model.dataset.pitch = Math.max(-1.5, Math.min(1.5, turn[3] + (e.clientY - turn[1]) * 0.01)); render(card); };
  model.onpointerup = () => { turn = null; };
  model.onwheel = (e) => { e.preventDefault(); model.dataset.zoom = Math.max(0.6, Math.min(4, (+(model.dataset.zoom || 1)) * (e.deltaY < 0 ? 1.15 : 1/1.15))); render(card); };
  model.ondblclick = () => { model.dataset.yaw = '0.6'; model.dataset.pitch = '0.35'; model.dataset.zoom = '1'; render(card); };
  if (w.art) { w.img = new Image(); w.img.onload = () => render(card); w.img.src = w.art; }
  cards.append(card);
  render(card);
  return card;
}

// a spot set as none (no other hand) comes as (-1, -1)
for (const w of DATA) for (const v of Object.values(w.variants)) for (const k of ['main', 'off']) if (v.set[k] && v.set[k][0] < 0) v.set[k] = 'none';
const all = DATA.map(makeCard);

function updateCount() {
  const n = Object.values(state).filter(s => s.approved || s.edited).length;
  document.getElementById('count').textContent = `${DATA.length} weapons, ${n} to save`;
}

function filter() {
  const q = document.getElementById('filter').value.toLowerCase(), show = document.getElementById('show').value;
  for (const c of all) {
    const w = c.w, st = state[w.def], v = variantOf(w, c.dataset.variant);
    let ok = !q || [w.def, w.label, w.mod, w.kind, w.type].join(' ').toLowerCase().includes(q);
    if (show === 'todo') ok = ok && !v.set.main;
    if (show === 'two') ok = ok && st.off && st.off !== 'none';
    if (show === 'edited') ok = ok && (st.edited || st.approved);
    c.style.display = ok ? '' : 'none';
  }
}
document.getElementById('filter').oninput = filter;
if (location.hash.length > 1) { document.getElementById('filter').value = decodeURIComponent(location.hash.slice(1)); filter(); }
document.getElementById('show').onchange = filter;

function spotsText() {
  const lines = ['# M3AT weapon spots set by hand: <defName> <any|slab|model> <main|off> <u> <v> (or none), places on the weapon\'s art,',
    '# 0..1 across and up. Written by the grip review page (anim_scripts/grip_review.py); read by the game before the posed',
    '# table (weapon_anchors.txt). Put in "M3AT: Maru\'s 3D Animated Toons/Models/".'];
  // Every line already in the file stays as it was (its way of drawing included), for weapons not in this run too; a
  // spot changed here replaces only the line for the same hand and the same way (any, slab or model).
  const out = {};
  for (const def of Object.keys(SPOTS)) out[def] = SPOTS[def].map(l => l.slice());
  for (const w of DATA) {
    const st = state[w.def];
    if (!(st.approved || st.edited)) continue;
    const way = st.only || 'any';
    const mine = out[w.def] = out[w.def] || [];
    for (const k of ['main', 'off']) {
      let text = null;
      if (st[k] === 'none') text = 'none none';
      else if (st[k]) text = `${st[k][0].toFixed(4)} ${st[k][1].toFixed(4)}`;
      else if (k === 'off' && st.touched.off) text = 'none none';
      if (text === null) continue;
      const i = mine.findIndex(l => l[0] === way && l[1] === k);
      if (i >= 0) mine[i][2] = text; else mine.push([way, k, text]);
    }
  }
  for (const def of Object.keys(out).sort()) for (const [way, k, text] of out[def]) lines.push(`${def} ${way} ${k} ${text}`);
  return lines.join('\n') + '\n';
}
document.getElementById('save').onclick = () => {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([spotsText()], { type: 'text/plain' }));
  a.download = 'weapon_spots.txt'; a.click();
};
document.getElementById('text').onclick = () => { const o = document.getElementById('out'); o.querySelector('textarea').value = spotsText(); o.style.display = 'block'; };
document.getElementById('close').onclick = () => { document.getElementById('out').style.display = 'none'; };
updateCount();
</script></body></html>
'''

if __name__ == '__main__':
    main()
