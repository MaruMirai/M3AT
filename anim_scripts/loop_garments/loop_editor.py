"""The loop editor: loops.json's loops as rings of points on the body, to move, add, remove and place by hand in Blender,
with the hem the cutter would take and the garment it would cut shown live as you go. Then saved back to loops.json
(and garments.json, if a garment's loops or seeds changed), for build_v2.sh and loop_cut.py.

    anim_scripts/loop_garments/loop_editor.sh [rig .blend]       (default Models/v2body.blend; run from anywhere)

It opens Blender on the rig and saves a copy straight away as Models/unused/loop_editor.blend, so Ctrl+S never writes
into the rig; loops.json is the truth, and each start begins from it. The panel is in the 3D view's sidebar (N), tab
"Loops".

What is shown (all from the cutter's own code, loop_cut.py and common.py, so what you see is what it cuts):
- yellow: the active loop's curve as laid on the body (common.lay_loop; a middle loop evened out, a mirrored loop's
  right side drawn too); orange: the shown garment's other loops; grey: every loop (Show all loops).
- cyan: the hem the cutter picks near that curve (choose_path: on the body's own edges where it can, across triangles
  where it must), with its numbers in the panel (slip over 0.3 has sunk into bent joints).
- the garment, cut on the loops as they are now (unsaved), re-cut a moment after each change.
- the control points: white, corners red; green, with "Snap each vertex" ticked: the body vertices hem points went onto.

A loop is a mesh of points joined in a ring (a mirrored loop: its left, +x, side only; the right is its mirror). Edit
points: G to move (they snap to the skin), select two neighbours and Subdivide to add one, X > Dissolve Vertices to
remove one, "Toggle corner" for a sharp point (a V neck). A loop round the middle is kept symmetric (mesh X mirror),
once "Make symmetric" has been run on it; a newly placed one is symmetric from the start.

Place a loop: hover over the body and the ring that would be placed is shown (the body sliced by a plane through the
pointer, round the trunk or round the limb under it) with the hem the cutter would cut on it; tilt it, click to place.

For modders it is started by their loop tool (modding/m3at_loops.py edit, or the garment kit's "Open loop editor"), on
a stand-in body built from the installed M3AT's files and on M3AT's library with theirs over it (LOOP_LIB, its work/lib).
Then Save also writes what changed into their own library (m3at_loops.write_back), and the panel has New garment, the
garment's Defs and Layer, and Try and Build, which run their loop tool (MODDER below).
"""
import bpy, bmesh, gpu, json, math, os, sys, time, io, contextlib, shutil, subprocess, threading, importlib.util
from mathutils import Vector, Matrix
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import common as _common
LOOPS_JSON = _common.LOOPS_JSON       # (LOOP_LIB=<folder> edits a copy of the library)
GARMENTS_JSON = _common.GARMENTS_JSON
EDITOR_BLEND = os.environ.get('LOOP_EDITOR_BLEND') or os.path.join(ROOT, 'Models', 'unused', 'loop_editor.blend')
BACKUPS = os.environ.get('LOOP_BACKUPS') or os.path.join(ROOT, 'Models', 'unused', 'loop_editor_backups')
# Started by the modders' loop tool (m3at_loops.py edit): its path, the modder's library, the M3AT's Models/chibi, the
# garment to show first and their M3ATgarments folder. Unset (loop_editor.sh), the editor edits M3AT's own library.
MODDER = os.environ.get('M3AT_LOOPS') or None
USER_LIB = os.environ.get('M3AT_LOOPS_LIB') or None
CHIBI = os.environ.get('M3AT_LOOPS_CHIBI') or None
LOG_TEXT = 'Loop tool log'
LOG_LINES = 8      # lines of the loop tool's output shown in the panel
if HERE not in sys.path:
    sys.path.insert(0, HERE)

COLL = 'Loops'
PREVIEW_COLL = 'Garment preview'
SPACING = 1.4      # rig units of curve between control points (learn_loops.py's)
MIN_POINTS = 8
LIFT = 0.15        # rig units: lines drawn this far off the skin (over an on-skin garment's 0.1)
CENTRE = 0.02      # rig units: a control point this near x = 0 is on the middle
SLIP_BAD = 0.3     # a hem's slip over this has been seen to sink into bent joints (dev_notes, "Slip")
GARMENT_DELAY = 0.25   # seconds after the last change before the garment is cut again
TILT_STEP = 5.0    # degrees a wheel step or arrow key tilts the placed ring (1 with Shift on the arrows)


class RingError(Exception):
    pass


class Info:
    """One loop as worked out for the drawing and the panel."""
    def __init__(self):
        self.entry = None          # the loop as loops.json would hold it now
        self.changed = False       # differs from the file
        self.curves = []           # [(points, normals)]: the laid curve (and its mirror)
        self.hems = []             # [(points, normals)]: the cutter's hem (and its mirror)
        self.ctrl = []             # control points on the skin (left side)
        self.corners = []
        self.error = None
        self.ok = False
        self.stats = None          # (mean off, most off, zigzag, worst slip)
        self.crossings = 0
        self.on = 0
        self.snapped = None        # body vertices hem points were snapped to one by one (None: that mode is off)
        self.snapped_at = []
        self.leak = False
        self.grazed = 0


class State:
    lc = None              # loop_cut, imported once the body is ready
    garments = {}          # garments.json as edited
    garments_changed = False
    file_loops = {}        # loops.json as loaded or last saved
    cache = {}             # loop name -> Info
    stale = set()          # loop names to work out again
    all_stale = False
    garment_due = None     # time to cut the garment again
    garment_report = []    # lines from the cutter
    garment_error = None
    place = None           # the placing tool's preview
    rig_name = ''
    busy = False
    loading = False        # loading the loops: property updates wait
    syncing = False
    version = 0            # bumped when anything drawn changes
    batches = {}           # version-keyed GPU batches
    garment_items = []
    handlers = []
    own = {}               # (modders) M3AT's own loops.json and garments.json, as their library goes over them
    user_stamps = None     # (modders) their library's files as last read or written: changed since, saving is refused
    job = None             # (modders) the loop tool running: Try or Build
    pictures = None        # (modders) the folder of the last Try's pictures


S = State()


# ---------------------------------------------------------------------------------------------- the body and the cutter

def lc():
    return S.lc


def body():
    return S.lc.body


def quiet(fn, *a, **k):
    """fn with its prints caught: (result, printed text)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn(*a, **k)
    return r, buf.getvalue()


def flip(p):
    return Vector((-p.x, p.y, p.z))


def loop_coll():
    return bpy.data.collections.get(COLL)


def loop_objects():
    c = loop_coll()
    return list(c.objects) if c else []


def active_loop(context=None):
    context = context or bpy.context
    o = context.view_layer.objects.active if context.view_layer else None
    return o if o is not None and o.name in (loop_coll().objects if loop_coll() else ()) else None


def path_defaults():
    m = S.lc
    import common
    return {'snap': common.SNAP_DEFAULT, 'off': m.PATH_OFF, 'turn': m.PATH_TURN, 'cut': m.PATH_CUT,
            'slip': m.PATH_SLIP, 'reach': m.PATH_REACH, 'slide': 0.0, 'each': 0.4}


# ---------------------------------------------------------------------------------------------------------- the rings

def read_ring(obj):
    """The object's points in ring order, in world space, and their corner flags."""
    W = obj.matrix_world
    if obj.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bm.verts.index_update()
        layer = bm.verts.layers.float.get('corner')
        co = [W @ v.co for v in bm.verts]
        corner = [layer is not None and v[layer] > 0.75 for v in bm.verts]
        edges = [(e.verts[0].index, e.verts[1].index) for e in bm.edges]
    else:
        me = obj.data
        co = [W @ v.co for v in me.vertices]
        a = me.attributes.get('corner')
        corner = [a is not None and a.data[i].value > 0.75 for i in range(len(co))]
        edges = [tuple(e.vertices) for e in me.edges]
    n = len(co)
    if n < 3:
        raise RingError('a loop needs three points at least')
    adj = [[] for _ in range(n)]
    for a, b in edges:
        if a != b and b not in adj[a]:
            adj[a].append(b)
            adj[b].append(a)
    if any(len(x) > 2 for x in adj):
        raise RingError('a point has more than two neighbours: keep the points in one ring')
    ends = [i for i in range(n) if len(adj[i]) < 2]
    start = ends[0] if ends else 0
    order, prev, cur = [start], None, start
    while True:
        nxt = [j for j in adj[cur] if j != prev and j != start]
        if not nxt:
            break
        prev, cur = cur, nxt[0]
        order.append(cur)
        if len(order) > n:
            break
    if len(order) != n:
        raise RingError('the points are in %d pieces: join them in one ring' % (1 + n - len(order)))
    return [co[i] for i in order], [corner[i] for i in order]


def write_ring(obj, pts, corners):
    """Replaces the object's points by pts (world space), joined in a ring."""
    was_edit = obj.mode == 'EDIT'
    if was_edit:
        with bpy.context.temp_override(active_object=obj, object=obj):
            bpy.ops.object.mode_set(mode='OBJECT')
    me = obj.data
    me.clear_geometry()
    Mi = obj.matrix_world.inverted()
    n = len(pts)
    me.from_pydata([tuple(Mi @ p) for p in pts], [(i, (i + 1) % n) for i in range(n)], [])
    a = me.attributes.get('corner') or me.attributes.new('corner', 'FLOAT', 'POINT')
    a.data.foreach_set('value', [1.0 if c else 0.0 for c in corners])
    me.update()
    if was_edit:
        with bpy.context.temp_override(active_object=obj, object=obj):
            bpy.ops.object.mode_set(mode='EDIT')
    S.stale.add(obj.name)


def signature(pts, corners, mirror):
    return json.dumps([[round(c, 3) for c in p] for p in pts] + [list(map(int, corners)), int(mirror)])


def on_skin(p):
    return body().nearest(p)[0]


def entry_from_ring(pts, corners, mirror):
    """The ring as loops.json's control points: each on the skin, on the bone the cutter's rule picks
    (common.anchor_bone: the spine round the trunk, the limb leading the weights on a mirrored loop)."""
    import common
    b = body()
    out = []
    for p, c in zip(pts, corners):
        if mirror and p.x < 0:
            p = flip(p)
        at, no, tri, bc = b.nearest(p)
        bone = common.anchor_bone(b, tri, bc, at, trunk=not mirror)
        cp = {'bone': bone, 'at': common.to_bone(b, bone, at)}
        if c:
            cp[common.CORNER] = True
        out.append(cp)
    return {'points': out, 'mirror': bool(mirror), 'from': 'loop_editor', 'body': S.rig_name}


def keep_point_snaps(orig, entry):
    """A point's own "snap" (loops.json; the editor has no control for it yet) carried over to the new point nearest it
    when the ring is edited, so moving points doesn't drop it."""
    import common
    if not any('snap' in cp for cp in orig['points']):
        return
    b = body()
    old = [(common.from_bone(b, cp['bone'], cp['at']), cp['snap']) for cp in orig['points'] if 'snap' in cp]
    taken = set()
    for cp in entry['points']:
        p = common.from_bone(b, cp['bone'], cp['at'])
        k = min(range(len(old)), key=lambda i: (old[i][0] - p).length)
        if k not in taken and (old[k][0] - p).length < 2.0:
            cp['snap'] = old[k][1]
            taken.add(k)


def ctrl_points(entry):
    """The entry's control points on the skin, where the cutter starts from (without a path's slide)."""
    import common
    b = body()
    pts = [common.onto_skin_from_axis(b, cp['bone'], common.from_bone(b, cp['bone'], cp['at']))
           for cp in entry['points']]
    return pts, [bool(cp.get(common.CORNER)) for cp in entry['points']]


def resample(pts, m, corner_pts=()):
    """A closed polyline resampled to m points evenly along it, through the corners (learn_loops.py's way)."""
    n = len(pts)
    seg = [(pts[(i + 1) % n] - pts[i]).length for i in range(n)]
    total = sum(seg)
    cum = [0.0]
    for s in seg:
        cum.append(cum[-1] + s)
    targets = [total * k / m for k in range(m)]
    corner_at = []
    for c in corner_pts:
        i = min(range(n), key=lambda k: (pts[k] - c).length)
        corner_at.append(cum[i])
    for c in corner_at:
        j = min(range(m), key=lambda k: min(abs(targets[k] - c), total - abs(targets[k] - c)))
        targets[j] = c
    out, flags = [], []
    for t in sorted(set(targets)):
        i = max(k for k in range(n) if cum[k] <= t + 1e-9)
        s = (t - cum[i]) / seg[i] if seg[i] > 0 else 0.0
        out.append(on_skin(pts[i].lerp(pts[(i + 1) % n], s)))
        flags.append(any(abs(t - c) < 1e-6 for c in corner_at))
    return out, flags


def auto_count(pts):
    n = len(pts)
    total = sum((pts[(i + 1) % n] - pts[i]).length for i in range(n))
    return max(MIN_POINTS, round(total / SPACING))


def symmetrize(pts, corners):
    """A ring round the middle made exactly symmetric: its left (+x) half kept, the right made its mirror, and a point
    put on the middle at each end of the half. None if the ring doesn't cross the middle twice."""
    n = len(pts)
    cross = []   # (before index, after index, point, corner)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        if abs(a.x) < CENTRE:
            cross.append(((i - 1) % n, (i + 1) % n, Vector((0.0, a.y, a.z)), corners[i]))
        elif abs(b.x) >= CENTRE and a.x * b.x < 0:
            t = a.x / (a.x - b.x)
            p = a.lerp(b, t)
            cross.append((i, (i + 1) % n, Vector((0.0, p.y, p.z)), False))
    if len(cross) != 2:
        return None

    def arc(c0, c1):
        out, i = [], c0[1]
        guard = 0
        while guard <= n:
            if abs(pts[i].x) >= CENTRE:
                out.append(i)
            if i == c1[0]:
                break
            i = (i + 1) % n
            guard += 1
        return out
    A, B = cross
    left = arc(A, B)
    if not left or sum(pts[i].x for i in left) < 0:
        A, B = B, A
        left = arc(A, B)
    left = [i for i in left if pts[i].x > 0]
    if not left:
        return None

    def mid(p):
        q = on_skin(p)
        return Vector((0.0, q.y, q.z))
    ring = [mid(A[2])] + [pts[i] for i in left] + [mid(B[2])] + [flip(pts[i]) for i in reversed(left)]
    flags = [A[3]] + [corners[i] for i in left] + [B[3]] + [corners[i] for i in reversed(left)]
    return ring, flags


def ring_is_symmetric(pts):
    kd = {tuple(round(c, 3) for c in p) for p in pts}
    return all(tuple(round(c, 3) for c in flip(p)) in kd for p in pts)


# ------------------------------------------------------------------------------------------- working a loop out, live

def lift(pts):
    """pts lifted off the skin along the body's smooth normals (its vertex normals blended over the triangle, as the
    garments are pushed out). Not the nearest triangle's own normal: a hem point on a body edge has two nearest
    triangles, and a point and its mirror could take unlike ones, so mirror-exact hems were drawn lopsided."""
    b = body()
    out = []
    for p in pts:
        at, _, tri, bc = b.nearest(p)
        n = sum((b.normals[v] * w for v, w in zip(b.tris[tri], bc)), Vector()).normalized()
        out.append(p + n * LIFT)
    return out


def compute_info(name, entry):
    """The loop laid and cut as loop_cut.py's build() does it, for one loop."""
    import common
    m = S.lc
    b = body()
    info = Info()
    info.entry = entry
    mirror = bool(entry.get('mirror'))
    Sm, Nm = common.lay_loop(b, entry)
    if mirror:
        R, RN = common.lay_loop(b, entry, mirror=True)
    elif m.symmetric and not entry.get('asymmetric'):
        Sm, Nm = m.evened(Sm)
    info.curves = [(Sm, Nm)] + ([(R, RN)] if mirror else [])
    info.ctrl, info.corners = ctrl_points(entry)
    L = m.Laid(name + ('.L' if mirror else ''), Sm, Nm)
    L.middle = (not mirror) and m.symmetric and not entry.get('asymmetric')
    m.set_costs(L, entry)   # the path's snap and costs, and the points' own snaps, as the cutter has them
    L.cross()
    L.flood()
    info.leak = len(set(L.part)) < 2
    info.grazed = len(L.leaks)
    ok = quiet(m.choose_path, L)[0] if m.USE_PATH else False
    info.ok = bool(ok)
    info.crossings = len(L.crossed)
    info.on = len(getattr(L, 'on', ()))
    if ok:
        info.stats = L.hem
        if L.each > 0:
            info.snapped = len(L.snapped)
            info.snapped_at = [m.V[v].copy() for v in sorted(L.snapped)]
            if L.middle:
                info.snapped_at += [flip(p) for p in info.snapped_at if abs(p.x) > 1e-3]
        info.landed = getattr(L, 'landed', None)
        hem = L.hem_points
        if L.middle:
            hems = [hem + [flip(p) for p in reversed(hem)]]
        elif mirror:
            hems = [hem, [flip(p) for p in reversed(hem)]]
        else:
            hems = [hem]
        info.hems = hems
    return info


def path_of(obj):
    p = obj.loop_path
    out = {}
    for k in ('snap', 'each', 'off', 'turn', 'cut', 'slip', 'reach', 'slide'):
        if getattr(p, 'use_' + k):
            out[k] = round(getattr(p, k), 5)
    if p.exact:
        out['exact'] = 1
    return out


def refresh(obj):
    """Works one loop object out again from its points."""
    name = obj.name
    try:
        pts, corners = read_ring(obj)
    except RingError as e:
        info = Info()
        info.error = str(e)
        S.cache[name] = info
        return
    mirror = bool(obj.get('loop_mirror'))
    sig = signature(pts, corners, mirror)
    orig = json.loads(obj['loop_entry']) if obj.get('loop_entry') else None
    if orig is not None and sig == obj.get('loop_sig'):
        entry = dict(orig)
        moved = False
    else:
        entry = entry_from_ring(pts, corners, mirror)
        if orig is not None:
            keep_point_snaps(orig, entry)
        moved = True
    entry.pop('path', None)
    path = path_of(obj)
    if path:
        entry['path'] = path
    try:
        info = compute_info(name, entry)
    except Exception as e:   # a bad ring (all points in one place...) shouldn't stop the editor
        info = Info()
        info.error = 'could not lay it: %s' % e
        info.entry = entry
    info.changed = moved or orig is None or path != orig.get('path', {}) or obj.get('loop_saved_name') != name
    S.cache[name] = info


def mark(obj=None):
    if obj is None:
        S.all_stale = True
    else:
        S.stale.add(obj.name)


def schedule_garment():
    S.garment_due = time.time() + GARMENT_DELAY


def bump():
    S.version += 1
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == 'VIEW_3D':
                a.tag_redraw()


# ------------------------------------------------------------------------------------- the modders' library and tool

_tool = []


def tool():
    """m3at_loops.py as a module (it runs nothing on import)."""
    if not _tool:
        spec = importlib.util.spec_from_file_location('m3at_loops', MODDER)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        _tool.append(m)
    return _tool[0]


def work_folder():
    return os.path.dirname(_common.LIB)   # (the tool's work/: LOOP_LIB is its work/lib)


def user_stamps():
    out = []
    for f in ('loops.json', 'garments.json'):
        p = os.path.join(USER_LIB, f)
        out.append(os.path.getmtime(p) if os.path.isfile(p) else None)
    return out


def own_loop(name):
    """(modders) A loop of M3AT's that their library doesn't change: an edit to it is saved as theirs."""
    return MODDER is not None and name in S.own.get('loops.json', {}) and S.file_loops.get(name) == S.own['loops.json'][name]


def own_garment(name):
    return MODDER is not None and name in S.own.get('garments.json', {}) and S.garments.get(name) == S.own['garments.json'][name]


def unsaved():
    return S.garments_changed or any(i.changed for i in S.cache.values()) or \
        {o.name for o in loop_objects()} != set(S.file_loops)


class Job:
    """The loop tool run in a Blender without a window, its output read as it comes (a thread, so the window stays live)."""
    def __init__(self, label, args, done=None):
        self.label, self.done, self.lines, self.code = label, done, [], None
        self.started = time.time()
        cmd = [bpy.app.binary_path, '-b', '--python', MODDER, '--', '--m3at', CHIBI, '--lib', USER_LIB] + args
        self.p = subprocess.Popen(cmd, cwd=os.path.dirname(os.path.dirname(MODDER)), stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL)
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.p.stdout:
            line = line.rstrip()
            if line and not line.startswith(('Blender ', 'Read blend', 'Blender quit', 'Info: Saved')) and 'add-on' not in line \
                    and not (len(line) > 10 and line[2] == ':' and line[5] == '.' and line[:2].isdigit()):   # (Blender's own log: "00:03.018  render | Saved...")
                self.lines.append(line)
        self.code = self.p.wait()


def log_text():
    t = bpy.data.texts.get(LOG_TEXT) or bpy.data.texts.new(LOG_TEXT)
    return t


def poll_job():
    j = S.job
    if j is None:
        return
    if j.code is None:
        if int(time.time() * 2) % 2 == 0:
            bump()   # (the panel's running line)
        return
    t = log_text()
    t.clear()
    t.write('%s (%s, %.0f s)\n\n' % (j.label, 'done' if j.code == 0 else 'FAILED', time.time() - j.started))
    t.write('\n'.join(j.lines) + '\n')
    S.job = None
    if j.done:
        try:
            j.done(j)
        except Exception as e:
            print('loop_editor: %s' % e)
    bump()


def show_picture(path):
    """The picture in an image editor: one already open, or a new window."""
    img = bpy.data.images.get(os.path.basename(path))
    if img is not None and bpy.path.abspath(img.filepath) == path:
        img.reload()
    else:
        img = bpy.data.images.load(path, check_existing=False)
    wm = bpy.context.window_manager
    for w in wm.windows:
        for a in w.screen.areas:
            if a.type == 'IMAGE_EDITOR':
                a.spaces.active.image = img
                a.tag_redraw()
                return
    win = wm.windows[0]
    area = next((a for a in win.screen.areas if a.type == 'VIEW_3D'), win.screen.areas[0])
    before = set(wm.windows[:])
    with bpy.context.temp_override(window=win, area=area):
        bpy.ops.wm.window_new()
    new = [w for w in wm.windows if w not in before]
    if not new:
        return
    a = max(new[0].screen.areas, key=lambda x: x.width * x.height)
    a.type = 'IMAGE_EDITOR'
    a.spaces.active.image = img
    for other in new[0].screen.areas:
        if other != a and other.type == 'VIEW_3D':
            other.spaces.active.show_region_ui = False


# --------------------------------------------------------------------------------------------- the garment, cut live

def current_entries():
    out = {}
    for o in loop_objects():
        info = S.cache.get(o.name)
        if info is not None and info.entry is not None and info.error is None:
            out[o.name] = info.entry
        elif o.get('loop_entry'):
            out[o.name] = json.loads(o['loop_entry'])
    return out


def garment_name(context=None):
    g = (context or bpy.context).scene.loop_garment
    return g if g in S.garments else None


def clear_preview():
    c = bpy.data.collections.get(PREVIEW_COLL)
    if c:
        for o in list(c.objects):
            bpy.data.objects.remove(o)


def gspec(g):
    """The garment's entry as the cutter reads it: its "like" filled in (common.resolved)."""
    import common
    try:
        return common.resolved(S.garments, g)
    except KeyError:
        return dict(S.garments[g])


def cut_garment():
    S.garment_due = None
    clear_preview()
    S.garment_report, S.garment_error = [], None
    scene = bpy.context.scene
    g = garment_name()
    if g is None or not scene.loop_show_garment:
        bump()
        return
    spec = gspec(g)
    if not spec.get('loops'):
        S.garment_error = ('it has no loops yet: pick one in the list and Add it' if MODDER and not spec.get('skirt')
                           else 'it has no loops (a skirt made from a master alone: %s makes it)' % ('Try' if MODDER else 'build.sh'))
        bump()
        return
    entries = current_entries()
    missing = [l for l in spec.get('loops', []) if l not in entries]
    if missing:
        S.garment_error = 'no loop named %s' % ', '.join(missing)
        bump()
        return
    m = S.lc
    m.LOOPS = entries
    S.busy = True
    try:
        obj, text = quiet(m.build, g, spec)
    except Exception as e:
        S.garment_error = 'the cut failed: %s' % e
        bump()
        return
    finally:
        S.busy = False
    keep = ('LOOPCUT', 'LEAK', 'RINGS', 'SEEDS', 'UNPLANNED', 'PATH', 'EASED')
    S.garment_report = [l.strip() for l in text.splitlines() if l.strip().startswith(keep)]
    c = bpy.data.collections.get(PREVIEW_COLL)
    for u in list(obj.users_collection):
        u.objects.unlink(obj)
    c.objects.link(obj)
    obj.name = g
    obj.hide_select = True
    obj.color = (0.25, 0.6, 0.95, 1.0)
    obj.show_wire = True
    obj.show_all_edges = True
    bump()


# ------------------------------------------------------------------------------------------------------- the drawing

def lines_of(polys, close=True):
    out = []
    for pts in polys:
        n = len(pts)
        for i in range(n if close else n - 1):
            out += [pts[i], pts[(i + 1) % n]]
    return out


XRAY = [False]


def passes(color):
    """Drawn twice: faintly through whatever hides it (the garment, the far side), then fully where it shows."""
    if XRAY[0]:
        return [('NONE', color)]
    return [('NONE', color[:3] + (color[3] * 0.3,)), ('LESS_EQUAL', color)]


def draw_lines(shader, pts, color, width):
    if not pts:
        return
    batch = batch_for_shader(shader, 'LINES', {'pos': [tuple(p) for p in pts]})
    region = bpy.context.region
    for depth, c in passes(color):
        gpu.state.depth_test_set(depth)
        shader.bind()
        shader.uniform_float('color', c)
        shader.uniform_float('lineWidth', width)
        shader.uniform_float('viewportSize', (region.width, region.height))
        batch.draw(shader)


def draw_points(shader, pts, color, size):
    if not pts:
        return
    gpu.state.point_size_set(size)
    batch = batch_for_shader(shader, 'POINTS', {'pos': [tuple(p) for p in pts]})
    for depth, c in passes(color):
        gpu.state.depth_test_set(depth)
        shader.bind()
        shader.uniform_float('color', c)
        batch.draw(shader)


def geometry(info):
    """The info's lines lifted off the skin, worked out once per version."""
    key = (id(info), 'geo')
    g = S.batches.get(key)
    if g is None:
        curves = lines_of([lift(c[0]) for c in info.curves])
        hems = lines_of([lift(h) for h in info.hems])
        ctrl = lift(info.ctrl)
        g = (curves, hems, [p for p, c in zip(ctrl, info.corners) if not c], [p for p, c in zip(ctrl, info.corners) if c])
        S.batches[key] = g
    return g


def draw():
    try:
        if S.lc is None or loop_coll() is None:
            return
        scene = bpy.context.scene
        line = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
        point = gpu.shader.from_builtin('POINT_UNIFORM_COLOR')
        gpu.state.blend_set('ALPHA')
        XRAY[0] = scene.loop_xray
        act = active_loop()
        g = garment_name()
        in_garment = set(gspec(g).get('loops', [])) if g else set()
        live = {k: v for k, v in S.cache.items() if k in loop_coll().objects}
        if scene.loop_show_all:
            for name, info in live.items():
                if (act is None or name != act.name) and name not in in_garment:
                    draw_lines(line, geometry(info)[0], (0.7, 0.7, 0.7, 0.5), 1.5)
        for name in in_garment:
            info = live.get(name)
            if info is not None and (act is None or name != act.name):
                c, h, _, _ = geometry(info)
                draw_lines(line, c, (1.0, 0.55, 0.1, 0.9), 2.5)
                draw_lines(line, h, (0.2, 0.85, 1.0, 0.9), 2.5)
        if act is not None and act.name in live and S.place is None:
            c, h, pts, corners = geometry(live[act.name])
            draw_lines(line, c, (1.0, 0.9, 0.1, 1.0), 4.0)
            draw_lines(line, h, (0.1, 0.95, 1.0, 1.0), 4.0)
            draw_points(point, lift(live[act.name].snapped_at), (0.2, 1.0, 0.3, 1.0), 13.0)
            draw_points(point, pts, (1.0, 1.0, 1.0, 1.0), 9.0)
            draw_points(point, corners, (1.0, 0.15, 0.15, 1.0), 13.0)
        if S.place is not None:
            P = S.place
            if P.get('contour'):
                draw_lines(line, lines_of([lift(P['contour'])]), (1.0, 0.2, 0.9, 0.8), 2.0)
            info = P.get('info')
            if info is not None:
                c, h, pts, corners = geometry(info)
                draw_lines(line, c, (1.0, 0.9, 0.1, 1.0), 4.0)
                draw_lines(line, h, (0.1, 0.95, 1.0, 1.0), 4.0)
                draw_points(point, pts, (1.0, 1.0, 1.0, 1.0), 9.0)
            if P.get('hit') is not None:
                draw_points(point, [P['hit']], (1.0, 0.2, 0.9, 1.0), 12.0)
        gpu.state.depth_test_set('NONE')
        gpu.state.blend_set('NONE')
        gpu.state.point_size_set(1.0)
    except Exception as e:   # never let a drawing error spam every redraw
        print('loop_editor: drawing failed: %s' % e)


# --------------------------------------------------------------------------------------------- keeping it all in step

def on_depsgraph(scene, depsgraph):
    if S.busy or S.lc is None or loop_coll() is None:
        return
    objs = loop_objects()
    by_mesh = {o.data: o for o in objs}
    names = {o.name for o in objs}
    for u in depsgraph.updates:
        idv = getattr(u.id, 'original', u.id)
        if isinstance(idv, bpy.types.Object) and idv.name in names and (u.is_updated_geometry or u.is_updated_transform):
            S.stale.add(idv.name)
        elif isinstance(idv, bpy.types.Mesh) and idv in by_mesh:
            S.stale.add(by_mesh[idv].name)
    if S.stale:
        tick(garment=False)   # no objects made from inside a depsgraph handler: the timer cuts the garment


def on_undo(*_):
    S.all_stale = True


def tick(garment=True):
    """Works out what changed; runs from a timer and after each depsgraph update."""
    if S.lc is None or loop_coll() is None or S.loading:
        return 0.2
    try:
        objs = loop_objects()
        changed = False
        g = garment_name()
        in_garment = set(gspec(g).get('loops', [])) if g else set()
        for o in objs:
            # A renamed loop: the garments using it follow.
            was = o.get('loop_cur_name')
            if was and was != o.name:
                for spec in S.garments.values():
                    if was in spec.get('loops', []):
                        spec['loops'] = [o.name if l == was else l for l in spec['loops']]
                        S.garments_changed = True
                S.cache.pop(was, None)
                S.stale.add(o.name)
            if was != o.name:
                o['loop_cur_name'] = o.name
            if S.all_stale or o.name in S.stale or o.name not in S.cache:
                refresh(o)
                changed = True
                if o.name in in_garment:
                    schedule_garment()
        S.stale.clear()
        S.all_stale = False
        if garment:
            poll_job()
        if garment and S.garment_due is not None and time.time() >= S.garment_due:
            cut_garment()
            changed = True
        if changed:
            S.batches.clear()
            bump()
    except Exception as e:
        print('loop_editor: %s' % e)
    return 0.1


# ---------------------------------------------------------------------------------------------- making loop objects

def new_loop_object(name, pts, corners, mirror, entry=None):
    was, S.loading = S.loading, True
    try:
        return _new_loop_object(name, pts, corners, mirror, entry)
    finally:
        S.loading = was


def _new_loop_object(name, pts, corners, mirror, entry=None):
    c = loop_coll()
    me = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, me)
    c.objects.link(obj)
    if obj.name != name:   # something else had the name
        other = bpy.data.objects[name]
        other.name = name + '_was'
        obj.name = name
    obj.show_in_front = True
    obj['loop_mirror'] = bool(mirror)
    obj['loop_cur_name'] = obj.name
    write_ring(obj, pts, corners)
    if entry is not None:
        p, c2 = read_ring(obj)
        obj['loop_entry'] = json.dumps(entry)
        obj['loop_sig'] = signature(p, c2, mirror)
        obj['loop_saved_name'] = name
        path = entry.get('path', {})
        d = path_defaults()
        obj.loop_path.exact = bool(path.get('exact'))
        for k in d:
            setattr(obj.loop_path, 'use_' + k, k in path)
            setattr(obj.loop_path, k, path.get(k, d[k]))
    else:
        d = path_defaults()
        for k in d:
            setattr(obj.loop_path, k, d[k])
    me.use_mirror_x = (not mirror) and ring_is_symmetric(pts)
    S.stale.add(obj.name)
    return obj


def load_loops():
    """One object for each loop in loops.json. A middle loop's ring is shown made symmetric (the cutter evens it out
    anyway); its entry in the file is kept as it was until its points are moved."""
    S.file_loops = json.load(open(LOOPS_JSON))
    S.garments = json.load(open(GARMENTS_JSON))
    S.garments_changed = False
    if MODDER:
        S.own = {f: tool().read_json(os.path.join(tool().OWN_LIB, f)) for f in ('loops.json', 'garments.json')}
        S.user_stamps = user_stamps()
    c = loop_coll()
    for o in list(c.objects):
        bpy.data.objects.remove(o)
    S.cache.clear()
    S.loading = True
    try:
        _load_each()
    finally:
        S.loading = False
    S.all_stale = True


def _load_each():
    for name, entry in S.file_loops.items():
        pts, corners = ctrl_points(entry)
        mirror = bool(entry.get('mirror'))
        if not mirror and S.lc.symmetric:
            sym = symmetrize(pts, corners)
            if sym:
                pts, corners = sym
        o = new_loop_object(name, pts, corners, mirror, entry)
        o.hide_set(True)


def unique_name(base):
    names = {o.name for o in bpy.data.objects} | set(S.file_loops)
    if base not in names:
        return base
    k = 1
    while '%s_%d' % (base, k) in names:
        k += 1
    return '%s_%d' % (base, k)


def show_only(obj):
    for o in bpy.context.view_layer.objects:
        if o.select_get() and o.mode != 'EDIT':
            o.select_set(False)
    for o in loop_objects():
        if o is not obj:
            if o.mode == 'EDIT':
                continue
            o.select_set(False)
            o.hide_set(True)
    if obj is not None:
        obj.hide_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        names = [o.name for o in loop_coll().objects]
        if obj.name in names:
            S.syncing = True
            bpy.context.scene.loop_index = names.index(obj.name)
            S.syncing = False


# --------------------------------------------------------------------------------------------------------- properties

def path_changed(self, context):
    if S.loading:
        return
    o = self.id_data
    if isinstance(o, bpy.types.Object):
        S.stale.add(o.name)
        tick()


class LoopPath(bpy.types.PropertyGroup):
    use_snap: bpy.props.BoolProperty(name='Snap', update=path_changed,
                                     description='How hard the hem is drawn onto the body\'s own rings: 0 follows the '
                                                 'drawn line (cutting triangles), 1 jumps to the nearest ring; the '
                                                 'costs below, where ticked, override it')
    snap: bpy.props.FloatProperty(name='Snap', default=0.3, min=0.0, max=1.0, update=path_changed)
    use_each: bpy.props.BoolProperty(name='Snap each vertex', update=path_changed,
                                     description='Each hem point goes onto the body vertex nearest it, if one is within '
                                                 'this distance, and the rest stay on the drawn line (Snap, unticked, '
                                                 'is then 0: the loop is not pulled onto a ring as a whole)')
    each: bpy.props.FloatProperty(name='Distance', default=0.4, min=0.0, soft_max=2.0, step=5, precision=2,
                                  description='Rig units: how far a hem point may move to a body vertex',
                                  update=path_changed)
    exact: bpy.props.BoolProperty(name='The points are the hem', update=path_changed,
                                  description='Each point is a hem point on the body edge or vertex it lies on, joined '
                                              'in order; nothing is snapped. Neighbours must share a body triangle. '
                                              'For loops round a limb')
    use_off: bpy.props.BoolProperty(name='Off the curve', update=path_changed,
                                    description='Cost of the hem running off the drawn curve (a small value lets it '
                                                'move onto a nearby ring of the body)')
    off: bpy.props.FloatProperty(name='Off', default=8.0, min=0.0, update=path_changed)
    use_turn: bpy.props.BoolProperty(name='Zigzag', update=path_changed,
                                     description='Cost of the hem turning away from the curve\'s way (against zigzags)')
    turn: bpy.props.FloatProperty(name='Turn', default=16.0, min=0.0, update=path_changed)
    use_cut: bpy.props.BoolProperty(name='Cut a triangle', update=path_changed,
                                    description='Cost of each step across a body triangle (a small value keeps the hem '
                                                'on the drawn curve; a large one keeps it on the body\'s own edges)')
    cut: bpy.props.FloatProperty(name='Cut', default=1.0, min=0.0, update=path_changed)
    use_slip: bpy.props.BoolProperty(name='Slip', update=path_changed,
                                     description='Cost of a hem point that would part from the skin as a joint bends '
                                                 '(0: allowed, as the game pins hems now)')
    slip: bpy.props.FloatProperty(name='Slip', default=20.0, min=0.0, update=path_changed)
    use_reach: bpy.props.BoolProperty(name='Reach', update=path_changed,
                                      description='How far off the curve a body vertex may carry the hem, rig units')
    reach: bpy.props.FloatProperty(name='Reach', default=1.0, min=0.0, update=path_changed)
    use_slide: bpy.props.BoolProperty(name='Slide', update=path_changed,
                                      description='The whole loop moved along its bones, as a share of their length '
                                                  '(toward the tail: down a leg). The points stay where they are drawn')
    slide: bpy.props.FloatProperty(name='Slide', default=0.0, update=path_changed)


def garment_items(self, context):
    names = list(S.garments)
    if MODDER:   # theirs first, marked
        names = [g for g in names if not own_garment(g)] + [g for g in names if own_garment(g)]
    S.garment_items = [('(none)', '(none)', 'No garment shown')] + [
        (g, g if not MODDER or own_garment(g) else g + '  (yours)', ' '.join(gspec(g).get('loops', [])))
        for g in names]
    return S.garment_items


def garment_changed(self, context):
    g = garment_name(context)
    S.syncing = True
    spec = gspec(g) if g else {}
    context.scene.loop_seeds = ' '.join(spec.get('seeds', []))
    defs = spec.get('defs', '')
    context.scene.loop_defs = ' '.join(defs) if isinstance(defs, list) else defs
    context.scene.loop_layer = spec.get('layer', 'OnSkin') if spec.get('layer', 'OnSkin') in LAYER_NAMES else 'OnSkin'
    S.syncing = False
    clear_preview()
    schedule_garment()
    S.garment_due = time.time()
    tick()


def seeds_changed(self, context):
    if getattr(S, 'syncing', False):
        return
    g = garment_name(context)
    if not g:
        return
    bones = context.scene.loop_seeds.split()
    bad = [b for b in bones if b.split(':')[0] not in body().rig.data.bones]   # ("bone:share:side" seeds too)
    if bad or not bones:
        S.garment_error = 'no bone named %s' % ', '.join(bad) if bad else 'a garment needs a seed bone'
        bump()
        return
    if bones != gspec(g).get('seeds'):
        S.garments[g]['seeds'] = bones
        S.garments_changed = True
        schedule_garment()


LAYER_NAMES = ('Underwear', 'OnSkin', 'Middle', 'Shell', 'Webbing')


def defs_changed(self, context):
    g = garment_name(context)
    if S.syncing or not g:
        return
    defs = context.scene.loop_defs.strip()
    if defs != gspec(g).get('defs', ''):
        S.garments[g]['defs'] = defs
        S.garments_changed = True
        bump()


def layer_changed(self, context):
    g = garment_name(context)
    if S.syncing or not g:
        return
    if context.scene.loop_layer != gspec(g).get('layer', 'OnSkin'):
        S.garments[g]['layer'] = context.scene.loop_layer
        S.garments_changed = True
        schedule_garment()


def index_changed(self, context):
    if getattr(S, 'syncing', False):
        return
    objs = list(loop_coll().objects)
    i = context.scene.loop_index
    if 0 <= i < len(objs) and context.mode == 'OBJECT':
        show_only(objs[i])
        bump()


def redraw_only(self, context):
    bump()


def preview_toggled(self, context):
    schedule_garment()
    S.garment_due = time.time()
    tick()


def body_wire(self, context):
    o = bpy.data.objects.get('Body')
    if o:
        o.show_wire = context.scene.loop_body_wire
        o.show_all_edges = context.scene.loop_body_wire


# ----------------------------------------------------------------------------------------------------------- operators

def need_loop(context):
    return S.lc is not None and active_loop(context) is not None


class LOOPED_OT_edit_points(bpy.types.Operator):
    bl_idname = 'looped.edit_points'
    bl_label = 'Edit points'
    bl_description = 'Edit the active loop\'s points (G moves them over the skin)'

    @classmethod
    def poll(cls, context):
        return need_loop(context) and context.mode == 'OBJECT'

    def execute(self, context):
        obj = active_loop(context)
        for o in context.view_layer.objects:
            o.select_set(False)
        show_only(obj)
        pts, _ = read_ring(obj)
        obj.data.use_mirror_x = (not obj.get('loop_mirror')) and ring_is_symmetric(pts)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='VERT')
        return {'FINISHED'}


class LOOPED_OT_done(bpy.types.Operator):
    bl_idname = 'looped.done'
    bl_label = 'Done editing'
    bl_description = 'Back to Object Mode'

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        bpy.ops.object.mode_set(mode='OBJECT')
        return {'FINISHED'}


class LOOPED_OT_toggle_corner(bpy.types.Operator):
    bl_idname = 'looped.toggle_corner'
    bl_label = 'Toggle corner'
    bl_description = 'The selected points become sharp corners (a V neck), or round again'

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH' and active_loop(context) is not None

    def execute(self, context):
        obj = active_loop(context)
        bm = bmesh.from_edit_mesh(obj.data)
        layer = bm.verts.layers.float.get('corner') or bm.verts.layers.float.new('corner')
        sel = [v for v in bm.verts if v.select]
        if not sel:
            self.report({'WARNING'}, 'Select the points to make corners')
            return {'CANCELLED'}
        to = 0.0 if all(v[layer] > 0.75 for v in sel) else 1.0
        mirror_x = obj.data.use_mirror_x
        for v in sel:
            v[layer] = to
            if mirror_x:
                for w in bm.verts:
                    if (w.co - Vector((-v.co.x, v.co.y, v.co.z))).length < 1e-3:
                        w[layer] = to
        bmesh.update_edit_mesh(obj.data)
        S.stale.add(obj.name)
        tick()
        return {'FINISHED'}


class LOOPED_OT_symmetric(bpy.types.Operator):
    bl_idname = 'looped.symmetric'
    bl_label = 'Make symmetric'
    bl_description = 'Keep the loop\'s left (+x) half and make the right its mirror, so editing one side edits both'

    @classmethod
    def poll(cls, context):
        o = active_loop(context)
        return o is not None and not o.get('loop_mirror')

    def execute(self, context):
        obj = active_loop(context)
        pts, corners = read_ring(obj)
        sym = symmetrize(pts, corners)
        if not sym:
            self.report({'WARNING'}, 'The loop doesn\'t cross the middle twice')
            return {'CANCELLED'}
        write_ring(obj, *sym)
        obj.data.use_mirror_x = True
        tick()
        return {'FINISHED'}


class LOOPED_OT_even(bpy.types.Operator):
    bl_idname = 'looped.even'
    bl_label = 'Even out'
    bl_description = ('Respace the points evenly along the curve as it is now (corners kept), to the count set beside '
                      'it (0: one about every 1.4 rig units, as learnt loops have)')

    @classmethod
    def poll(cls, context):
        o = active_loop(context)
        return o is not None and o.name in S.cache and S.cache[o.name].curves

    def execute(self, context):
        obj = active_loop(context)
        info = S.cache[obj.name]
        curve = info.curves[0][0]
        m = context.scene.loop_count or auto_count(curve)
        corner_pts = [p for p, c in zip(info.ctrl, info.corners) if c]
        pts, flags = resample(curve, m, corner_pts)
        if not obj.get('loop_mirror') and S.lc.symmetric:
            pts, flags = symmetrize(pts, flags) or (pts, flags)
        write_ring(obj, pts, flags)
        obj.data.use_mirror_x = (not obj.get('loop_mirror')) and ring_is_symmetric(pts)
        tick()
        return {'FINISHED'}


FLAT_LIMB = 0.7   # a limb whose bone rises less than this of its length (the arms, held out) isn't cut level


def levelled(info, mirror, count):
    """(points, corner flags) of the loop made level: the body sliced flat through the drawn curve's mean height, round
    the same limb (or the trunk), as count points. Raises RingError where there is no such ring."""
    import common
    # (without the path's slide, which moves the points again when the result is laid)
    curve = common.lay_loop(body(), {k: v for k, v in info.entry.items() if k != 'path'})[0]
    mid = sum(curve, Vector()) / len(curve)
    if mirror:
        bones = [cp['bone'] for cp in info.entry['points']]
        head, tail = body().bone_line(max(set(bones), key=bones.count))
        if abs((tail - head).normalized().z) < FLAT_LIMB:
            raise RingError('this limb lies too flat to be cut level')
    p = min(curve, key=lambda q: abs(q.z - mid.z)).copy()
    p.z = mid.z
    contour = slice_body(p, Vector((0.0, 0.0, 1.0)), None)
    if contour is None:
        raise RingError('a level slice doesn\'t close round the body at this height')
    middle = sum(contour, Vector()) / len(contour)
    if (middle - mid).length > 2.0:
        raise RingError('a level slice at this height goes round another part of the body')
    pts, flags = resample(contour, count)
    if not mirror and not info.entry.get('asymmetric'):
        sym = symmetrize(pts, flags)
        if sym is None:
            raise RingError('a level slice at this height doesn\'t go round the middle')
        pts, flags = sym
    return pts, flags


class LOOPED_OT_level(bpy.types.Operator):
    bl_idname = 'looped.level'
    bl_label = 'Make level'
    bl_description = ('Redraw the loop as a horizontal ring at its mean height, instead of square to the limb. Dips and '
                      'corners (a V neck) are lost. Its settings are kept')

    @classmethod
    def poll(cls, context):
        o = active_loop(context)
        return o is not None and context.mode == 'OBJECT' and o.name in S.cache and bool(S.cache[o.name].curves)

    def execute(self, context):
        obj = active_loop(context)
        info = S.cache[obj.name]
        mirror = bool(obj.get('loop_mirror'))
        try:
            pts, flags = levelled(info, mirror, len(info.ctrl))
        except RingError as e:
            self.report({'WARNING'}, str(e))
            return {'CANCELLED'}
        write_ring(obj, pts, flags)
        obj.data.use_mirror_x = not mirror and ring_is_symmetric(pts)
        S.stale.add(obj.name)
        tick()
        return {'FINISHED'}


class LOOPED_OT_duplicate(bpy.types.Operator):
    bl_idname = 'looped.duplicate'
    bl_label = 'Duplicate'
    bl_description = 'A copy of the active loop under a new name, to make a variant without changing the garments using this one'

    @classmethod
    def poll(cls, context):
        return need_loop(context) and context.mode == 'OBJECT'

    def execute(self, context):
        src = active_loop(context)
        pts, corners = read_ring(src)
        obj = new_loop_object(unique_name(src.name + '_copy'), pts, corners, src.get('loop_mirror'))
        for k in path_defaults():
            setattr(obj.loop_path, 'use_' + k, getattr(src.loop_path, 'use_' + k))
            setattr(obj.loop_path, k, getattr(src.loop_path, k))
        obj.loop_path.exact = src.loop_path.exact
        show_only(obj)
        tick()
        return {'FINISHED'}


class LOOPED_OT_delete(bpy.types.Operator):
    bl_idname = 'looped.delete'
    bl_label = 'Delete loop'
    bl_description = 'Delete the active loop (refused on saving while a garment uses it)'

    @classmethod
    def poll(cls, context):
        return need_loop(context) and context.mode == 'OBJECT'

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        obj = active_loop(context)
        users = [g for g, s in S.garments.items() if obj.name in s.get('loops', [])]
        S.cache.pop(obj.name, None)
        bpy.data.objects.remove(obj)
        if users:
            self.report({'WARNING'}, 'Still used by %s: remove it from them before saving' % ', '.join(users))
        bump()
        return {'FINISHED'}


class LOOPED_OT_garment_loop(bpy.types.Operator):
    bl_idname = 'looped.garment_loop'
    bl_label = 'Garment loop'
    bl_description = 'Add the active loop to the shown garment, or take a loop off it'
    loop: bpy.props.StringProperty()
    remove: bpy.props.BoolProperty()

    def execute(self, context):
        g = garment_name(context)
        if not g:
            return {'CANCELLED'}
        loops = S.garments[g].setdefault('loops', list(gspec(g).get('loops', [])))
        name = self.loop or (active_loop(context).name if active_loop(context) else '')
        if self.remove and name in loops:
            loops.remove(name)
        elif not self.remove and name and name not in loops:
            loops.append(name)
        else:
            return {'CANCELLED'}
        S.garments_changed = True
        schedule_garment()
        S.garment_due = time.time()
        tick()
        return {'FINISHED'}


class LOOPED_OT_select(bpy.types.Operator):
    bl_idname = 'looped.select'
    bl_label = 'Select loop'
    bl_description = 'Make this loop the active one'
    loop: bpy.props.StringProperty()

    def execute(self, context):
        obj = bpy.data.objects.get(self.loop)
        if obj is None or context.mode != 'OBJECT':
            return {'CANCELLED'}
        show_only(obj)
        bump()
        return {'FINISHED'}


def format_garments(d):
    """garments.json as it is kept: one garment a line."""
    return '{\n' + ',\n'.join(' %s: %s' % (json.dumps(k, ensure_ascii=False), json.dumps(v, ensure_ascii=False))
                              for k, v in d.items()) + '\n}\n'


class LOOPED_OT_save(bpy.types.Operator):
    bl_idname = 'looped.save'
    bl_label = 'Save loops.json'
    bl_description = ('Write the loops (and garments.json, if a garment changed) back for build_v2.sh and loop_cut.py; '
                      'the old files are copied to Models/unused/loop_editor_backups first. Started by the loop tool: '
                      'into your library, every loop and garment you made or changed')

    def execute(self, context):
        tick()
        objs = loop_objects()
        problems = []
        entries = {}
        for o in objs:
            info = S.cache.get(o.name)
            if o.name.endswith(('.L', '.R')):
                problems.append('%s: a loop\'s name can\'t end in .L or .R' % o.name)
            if info is None or info.error or info.entry is None:
                problems.append('%s: %s' % (o.name, info.error if info else 'not worked out'))
                continue
            entries[o.name] = info.entry
        for g, spec in S.garments.items():
            for l in spec.get('loops', []):
                if l not in entries:
                    problems.append('%s uses %s, which is gone' % (g, l))
        if MODDER and user_stamps() != S.user_stamps:
            problems.insert(0, 'your library (%s) was changed outside this editor since it was loaded: Reload it '
                               '(this loses the edits made here) or put the change back' % USER_LIB)
        if problems:
            for p in problems:
                print('loop_editor: not saved: %s' % p)
            self.report({'ERROR'}, 'Not saved: ' + '; '.join(problems[:3]) + (' ...' if len(problems) > 3 else ''))
            return {'CANCELLED'}
        order = [n for n in S.file_loops if n in entries] + [n for n in entries if n not in S.file_loops]
        out = {n: entries[n] for n in order}
        stamp = time.strftime('%Y-%m-%d_%H%M%S')
        keep = os.path.join(BACKUPS, stamp)
        os.makedirs(keep, exist_ok=True)
        shutil.copy2(LOOPS_JSON, keep)
        shutil.copy2(GARMENTS_JSON, keep)
        with open(LOOPS_JSON, 'w') as f:
            json.dump(out, f, indent=1)
        wrote = ['loops.json (%d loops)' % len(out)]
        if S.garments_changed:
            with open(GARMENTS_JSON, 'w') as f:
                f.write(format_garments(S.garments))
            wrote.append('garments.json')
            S.garments_changed = False
        removed = [n for n in S.file_loops if n not in out]
        S.file_loops = out
        for o in objs:
            pts, corners = read_ring(o)
            o['loop_entry'] = json.dumps(out[o.name])
            o['loop_sig'] = signature(pts, corners, bool(o.get('loop_mirror')))
            o['loop_saved_name'] = o.name
        S.all_stale = True
        if MODDER:
            # Into their library: every loop and garment not as M3AT's own.
            tool().write_back(USER_LIB, work_folder(), S.own)
            S.user_stamps = user_stamps()
            wrote = ['your library (%s)' % USER_LIB]
        tick()
        self.report({'INFO'}, 'Wrote %s%s; old files in %s' % (
            ' and '.join(wrote), ', removed %s' % ', '.join(removed) if removed else '', keep))
        return {'FINISHED'}


class LOOPED_OT_reload(bpy.types.Operator):
    bl_idname = 'looped.reload'
    bl_label = 'Reload from files'
    bl_description = 'Throw away unsaved edits and load loops.json and garments.json again'

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        if MODDER:
            tool().merged_lib(USER_LIB, work_folder())   # (M3AT's with yours over it, as yours is now)
        load_loops()
        tick()
        start_active(context)
        S.garment_due = time.time()
        return {'FINISHED'}


class LOOPED_OT_new_garment(bpy.types.Operator):
    bl_idname = 'looped.new_garment'
    bl_label = 'New garment'
    bl_description = 'A garment of your own: like another (its loops, seeds and settings, changed here), or empty'
    name: bpy.props.StringProperty(name='Name', default='MyGarment',
                                   description='Its name, as garment_<Name>.txt: one no other mod uses (your mod\'s prefix)')
    like: bpy.props.EnumProperty(name='Like', items=lambda self, context: like_items())
    defs: bpy.props.StringProperty(name='Defs', description='The apparel it is drawn for: ThingDef defNames, space separated')

    def invoke(self, context, event):
        g = garment_name(context)
        if g:
            self.like = g
        return context.window_manager.invoke_props_dialog(self, width=420)

    def execute(self, context):
        name = self.name.strip()
        if not name or ' ' in name or name in S.garments:
            self.report({'ERROR'}, 'Give it a name of one word that no garment has')
            return {'CANCELLED'}
        spec = {'like': self.like} if self.like != '(empty)' else {'layer': 'OnSkin', 'loops': [], 'seeds': ['spine.002']}
        if self.defs.strip():
            spec['defs'] = self.defs.strip()
        S.garments[name] = spec
        S.garments_changed = True
        context.scene.loop_garment = name
        return {'FINISHED'}


_like_items = []


def like_items():
    _like_items[:] = [('(empty)', '(empty)', 'No loops yet: add them from the loop list')] + [
        (g, g, '') for g in S.garments]   # (kept: Blender needs an enum's strings to outlive the call)
    return _like_items


def saved_first(op, context):
    """Save before the loop tool reads the library; False if saving was refused."""
    if not unsaved():
        return True
    if bpy.ops.looped.save() != {'FINISHED'}:
        op.report({'ERROR'}, 'Not run: the library could not be saved (above)')
        return False
    return True


class LOOPED_OT_try(bpy.types.Operator):
    bl_idname = 'looped.try_garment'
    bl_label = 'Try'
    bl_description = ('Save, then cut the shown garment whole (with its skirt) and draw it at rest from four sides and '
                      'posed in eight clips; red is skin it covers at rest showing through in that pose')
    @classmethod
    def poll(cls, context):
        return MODDER is not None and S.job is None and garment_name(context) is not None

    def execute(self, context):
        if not saved_first(self, context):
            return {'CANCELLED'}
        g = garment_name(context)
        under = context.scene.loop_try_under.replace(',', ' ').split()
        out = os.path.join(USER_LIB, 'try', g)
        args = ['try', g, '--out', out] + (['--with', ','.join(under)] if under else [])

        def done(job):
            if job.code == 0 and os.path.isfile(os.path.join(out, 'posed.png')):
                S.pictures = out
                show_picture(os.path.join(out, 'posed.png'))
        S.job = Job('Try %s' % g, args, done)
        return {'FINISHED'}


class LOOPED_OT_build(bpy.types.Operator):
    bl_idname = 'looped.build'
    bl_label = 'Build'
    bl_description = 'Save, then write the garment as garment_<Name>.txt into your M3ATgarments folder, ready for the game'
    every: bpy.props.BoolProperty(description='Every garment of your library, not only the shown one')

    @classmethod
    def poll(cls, context):
        return MODDER is not None and S.job is None

    def execute(self, context):
        out = bpy.path.abspath(context.scene.loop_out).rstrip('/\\')
        if not out:
            self.report({'ERROR'}, 'Set Build into: your mod\'s M3ATgarments folder')
            return {'CANCELLED'}
        g = garment_name(context)
        if not self.every and g is None:
            self.report({'ERROR'}, 'Show a garment to build')
            return {'CANCELLED'}
        if not saved_first(self, context):
            return {'CANCELLED'}
        S.job = Job('Build %s' % ('all yours' if self.every else g), ['build', out] + ([] if self.every else [g]))
        return {'FINISHED'}


class LOOPED_OT_picture(bpy.types.Operator):
    bl_idname = 'looped.picture'
    bl_label = 'Picture'
    bl_description = 'Show this picture of the last Try'
    which: bpy.props.StringProperty()

    def execute(self, context):
        path = os.path.join(S.pictures or '', self.which + '.png')
        if not os.path.isfile(path):
            return {'CANCELLED'}
        show_picture(path)
        return {'FINISHED'}


class LOOPED_OT_log(bpy.types.Operator):
    bl_idname = 'looped.log'
    bl_label = 'Whole log'
    bl_description = 'The loop tool\'s whole output, in a Text Editor'

    def execute(self, context):
        t = log_text()
        wm = context.window_manager
        for w in wm.windows:
            for a in w.screen.areas:
                if a.type == 'TEXT_EDITOR':
                    a.spaces.active.text = t
                    return {'FINISHED'}
        before = set(wm.windows[:])
        bpy.ops.wm.window_new()
        new = [w for w in wm.windows if w not in before]
        if new:
            a = max(new[0].screen.areas, key=lambda x: x.width * x.height)
            a.type = 'TEXT_EDITOR'
            a.spaces.active.text = t
        return {'FINISHED'}


# ------------------------------------------------------------------------------------------------- placing a new loop

def view_region(context):
    area = context.area
    if area is None or area.type != 'VIEW_3D':
        for w in context.window_manager.windows:
            for a in w.screen.areas:
                if a.type == 'VIEW_3D':
                    area = a
                    break
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return area, region, area.spaces.active.region_3d


def slice_body(p, n, tri):
    """The body cut by the plane through p with normal n: the closed outline through the triangle tri (or nearest p),
    as points in order; None if it doesn't close."""
    b = body()
    V = b.co
    d = [(v - p).dot(n) for v in V]
    d = [x if abs(x) > 1e-9 else 1e-9 for x in d]
    adj = {}
    seg_of = {}
    for k, t in enumerate(b.tris):
        keys = []
        for i, j in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            if d[i] * d[j] < 0:
                keys.append((min(i, j), max(i, j)))
        if len(keys) == 2:
            a, c = keys
            adj.setdefault(a, []).append(c)
            adj.setdefault(c, []).append(a)
            seg_of[k] = a

    def at(key):
        i, j = key
        return V[i].lerp(V[j], d[i] / (d[i] - d[j]))
    if not adj:
        return None
    start = seg_of.get(tri)
    if start is None:
        start = min(adj, key=lambda k: (at(k) - p).length)
    out, prev, cur = [start], None, start
    for _ in range(len(adj) + 1):
        nxt = [k for k in adj[cur] if k != prev]
        if not nxt:
            return None   # an open outline: the plane leaves the body through a hole (the neck)
        prev, cur = cur, nxt[0]
        if cur == start:
            return [at(k) for k in out]
        out.append(cur)
    return None


def rotate(v, axis, deg):
    return Matrix.Rotation(math.radians(deg), 3, axis.normalized()) @ v


def preview_at(origin, way, mode='AUTO', tilt_a=0.0, tilt_b=0.0, count=0, level=False):
    """What placing a loop at the body under the ray origin + t way would place: the body sliced by a plane through the
    hit, round the limb there (mirrored to the left) or round the trunk; the slice as control points; their loop laid
    and cut (compute_info). mode: AUTO (by the weights there, as the cutter anchors points), TRUNK or LIMB; tilts in
    degrees (forward and back; sideways for limbs only, as a loop round the middle stays symmetric). level: round a limb,
    sliced horizontally rather than square to its bone (the trunk always is); the tilts are from there."""
    import common
    P = {}
    b = body()
    hit, normal, tri, _ = b.bvh.ray_cast(origin, way, 1e5)
    if hit is None:
        P['text'] = 'Point at the body'
        return P
    bc = common.bary(hit, [b.co[i] for i in b.tris[tri]])
    limbs = {}
    for k, v in b.weights_at(tri, bc).items():
        k = common.main_bone(k, b.rig)
        if k.split('.')[0] in common.LIMBS:
            limbs[k] = limbs.get(k, 0.0) + v
    limb = bool(limbs) and (mode == 'LIMB' or (mode == 'AUTO' and sum(limbs.values()) >= 0.5))
    p = hit.copy()
    if limb:
        bone = max(limbs, key=limbs.get)
        if bone.endswith('.R'):
            bone = bone[:-2] + '.L'
            p = flip(p)
            tri = b.bvh.find_nearest(p)[2]
        head, tail = b.bone_line(bone)
        axis = (tail - head).normalized()
        if level and abs(axis.z) < FLAT_LIMB:
            P['text'] = 'this limb lies too flat to be cut level (H: square to the bone)'
            return P
        if level:
            axis = Vector((0.0, 0.0, 1.0 if axis.z > 0 else -1.0))
        across = axis.cross(Vector((0.0, -1.0, 0.0)))
        if across.length < 1e-3:
            across = Vector((1.0, 0.0, 0.0))
        n = rotate(axis, across, tilt_a)
        n = rotate(n, axis.cross(across), tilt_b)
        what = 'round %s%s (mirrored to the right)' % (bone, ', level' if level else '')
    else:
        n = rotate(Vector((0.0, 0.0, 1.0)), Vector((1.0, 0.0, 0.0)), tilt_a)
        # Tilted sideways (tilt_b, + down to the figure's left), the slice is no longer the same both sides: an
        # asymmetric loop (a sash over one shoulder), left as sliced.
        n = rotate(n, Vector((0.0, 1.0, 0.0)), tilt_b)
        what = 'round the trunk'
    P['hit'] = p
    contour = slice_body(p, n, tri)
    if contour is None:
        P['text'] = '%s: the slice doesn\'t close round the body here; tilt it or move' % what
        return P
    P['contour'] = contour
    pts, flags = resample(contour, count or auto_count(contour))
    if not limb and not tilt_b:
        sym = symmetrize(pts, flags)
        if sym is None:
            P['text'] = '%s: the slice doesn\'t go round the middle; move, or Tab for a limb' % what
            return P
        pts, flags = sym
    e = entry_from_ring(pts, flags, limb)
    if not limb and tilt_b:
        e['asymmetric'] = True
    info = compute_info('placing', e)
    P['info'] = info
    P['pts'], P['flags'], P['mirror'] = pts, flags, limb
    P['asymmetric'] = not limb and bool(tilt_b)
    P['text'] = '%s | tilt %+.0f%s | %d points%s | %s' % (
        what, tilt_a, (', sideways %+.0f' % tilt_b) if tilt_b or limb else '', len(pts), '' if count else ' (auto)',
        hem_text(info))
    return P


class LOOPED_OT_place(bpy.types.Operator):
    bl_idname = 'looped.place'
    bl_label = 'Place a loop'
    bl_description = ('Hover over the body to see the ring that would be placed and the hem the cutter would cut on it; '
                      'click to place it')
    replace: bpy.props.BoolProperty(name='Replace the active loop', default=False)

    @classmethod
    def poll(cls, context):
        return S.lc is not None and context.mode == 'OBJECT'

    def invoke(self, context, event):
        if self.replace and active_loop(context) is None:
            self.report({'WARNING'}, 'No active loop to replace')
            return {'CANCELLED'}
        self.area, self.region, self.rv3d = view_region(context)
        self.tilt_a = 0.0
        self.tilt_b = 0.0
        self.mode = 'AUTO'
        self.lock = False
        self.level = context.scene.loop_level
        self.count = 0
        self.mouse = (event.mouse_x - self.region.x, event.mouse_y - self.region.y)
        S.place = {}
        context.window_manager.modal_handler_add(self)
        self.update(context)
        return {'RUNNING_MODAL'}

    def help(self):
        return ('Click: place   Ctrl+wheel / Up, Down: tilt   Shift+wheel / Left, Right: tilt sideways (limbs)   '
                'Alt+wheel / +, -: points   Tab: auto / trunk / limb   H: level / square to the limb   L: lock the place   R: reset   Esc: cancel')

    def update(self, context):
        try:
            origin = view3d_utils.region_2d_to_origin_3d(self.region, self.rv3d, self.mouse)
            way = view3d_utils.region_2d_to_vector_3d(self.region, self.rv3d, self.mouse)
            S.place = preview_at(origin, way, self.mode, self.tilt_a, self.tilt_b, self.count,
                                 self.level)
        except Exception as e:
            S.place = {'text': 'failed: %s' % e}
        S.batches.clear()
        mode = {'AUTO': 'auto', 'TRUNK': 'trunk only', 'LIMB': 'limb only'}[self.mode]
        self.area.header_text_set('Place a loop [%s%s]: %s' % (mode, ', locked' if self.lock else '',
                                                               S.place.get('text', '')))
        context.workspace.status_text_set(self.help())
        bump()

    def finish(self, context):
        S.place = None
        S.batches.clear()
        self.area.header_text_set(None)
        context.workspace.status_text_set(None)
        bump()

    def modal(self, context, event):
        t, v = event.type, event.value
        if t in {'MIDDLEMOUSE', 'TRACKPADPAN', 'TRACKPADZOOM', 'NDOF_MOTION'} or (
                t in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'} and not (event.ctrl or event.shift or event.alt)) or (
                t.startswith('NUMPAD_') and t not in {'NUMPAD_PLUS', 'NUMPAD_MINUS'}):
            return {'PASS_THROUGH'}
        if t == 'MOUSEMOVE':
            if not self.lock:
                self.mouse = (event.mouse_x - self.region.x, event.mouse_y - self.region.y)
                self.update(context)
            return {'RUNNING_MODAL'}
        if t in {'RIGHTMOUSE', 'ESC'} and v == 'PRESS':
            self.finish(context)
            return {'CANCELLED'}
        if t == 'LEFTMOUSE' and v == 'PRESS':
            P = S.place or {}
            if not P.get('info'):
                return {'RUNNING_MODAL'}
            self.finish(context)
            self.place(context, P)
            return {'FINISHED'}
        if v not in {'PRESS', 'NOTHING'} and not t.startswith('WHEEL'):
            return {'RUNNING_MODAL'}
        step = 1.0 if event.shift and t in {'UP_ARROW', 'DOWN_ARROW', 'LEFT_ARROW', 'RIGHT_ARROW'} else TILT_STEP
        up = t in {'WHEELUPMOUSE', 'UP_ARROW', 'RIGHT_ARROW', 'NUMPAD_PLUS', 'EQUAL', 'PLUS'}
        if t.startswith('WHEEL') and event.alt or t in {'NUMPAD_PLUS', 'NUMPAD_MINUS', 'EQUAL', 'MINUS', 'PLUS'}:
            now = self.count or auto_count((S.place or {}).get('contour') or [Vector()] * MIN_POINTS)
            self.count = max(4, now + (2 if up else -2))
        elif t.startswith('WHEEL') and event.ctrl or t in {'UP_ARROW', 'DOWN_ARROW'}:
            self.tilt_a += step if up else -step
        elif t.startswith('WHEEL') and event.shift or t in {'LEFT_ARROW', 'RIGHT_ARROW'}:
            self.tilt_b += step if up else -step
        elif t == 'TAB':
            self.mode = {'AUTO': 'TRUNK', 'TRUNK': 'LIMB', 'LIMB': 'AUTO'}[self.mode]
        elif t == 'H':
            self.level = context.scene.loop_level = not self.level
        elif t == 'L':
            self.lock = not self.lock
        elif t == 'R':
            self.tilt_a = self.tilt_b = 0.0
            self.count = 0
        else:
            return {'RUNNING_MODAL'}
        self.update(context)
        return {'RUNNING_MODAL'}

    def place(self, context, P):
        if self.replace:
            obj = active_loop(context)
            obj['loop_mirror'] = P['mirror']
            write_ring(obj, P['pts'], P['flags'])
            obj.data.use_mirror_x = not P['mirror']
            self.report({'INFO'}, 'Replaced %s' % obj.name)
        else:
            obj = new_loop_object(unique_name('new_loop'), P['pts'], P['flags'], P['mirror'])
            self.report({'INFO'}, 'Placed %s: rename it in the panel; add it to a garment to see the cut' % obj.name)
        show_only(obj)
        S.stale.add(obj.name)
        tick()


# ---------------------------------------------------------------------------------------------------------- the panel

def hem_text(info):
    if info.error:
        return info.error
    if not info.ok:
        return 'no closed hem found near the curve (the cutter falls back to a plain cut)'
    off, most, zig, slip = info.stats
    return '%d cut edges, %d on body vertices%s, off %.2f (most %.2f), zigzag %.3f, slip %.2f%s' % (
        info.crossings, info.on, '' if info.snapped is None else ' (%d snapped one by one)' % info.snapped,
        off, most, zig, slip,
        ('; ' + S.lc.landed_text(info.landed)) if getattr(info, 'landed', None) else '')


class LOOPED_UL_loops(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        info = S.cache.get(item.name)
        row = layout.row(align=True)
        bad = info is not None and (info.error or not info.ok or info.leak)
        row.label(text=item.name + (' *' if info and info.changed else ''),
                  icon='ERROR' if bad else ('MOD_MIRROR' if item.get('loop_mirror') else 'CURVE_BEZCIRCLE'))

    def filter_items(self, context, data, propname):
        items = getattr(data, propname)
        g = garment_name(context)
        flags = [self.bitflag_filter_item] * len(items)
        if context.scene.loop_only_garment and g:
            keep = set(gspec(g).get('loops', []))
            flags = [self.bitflag_filter_item if o.name in keep else 0 for o in items]
        if self.filter_name:
            f = self.filter_name.lower()
            flags = [fl if f in o.name.lower() else 0 for fl, o in zip(flags, items)]
        return flags, []


class LOOPED_PT_panel(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Loops'
    bl_label = 'Loop editor'

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        if S.lc is None:
            layout.label(text='Starting...')
            return
        # The garment.
        box = layout.box()
        row = box.row(align=True)
        row.prop(scene, 'loop_garment', text='Garment')
        row.prop(scene, 'loop_show_garment', text='', icon='HIDE_OFF' if scene.loop_show_garment else 'HIDE_ON')
        row.operator('looped.new_garment', text='', icon='ADD')
        g = garment_name(context)
        if g:
            spec = gspec(g)
            if MODDER and own_garment(g):
                r = box.row()
                r.label(text='M3AT\'s own: + makes one of yours', icon='INFO')
            elif S.garments[g].get('like'):
                box.label(text='Like %s, changed here' % S.garments[g]['like'])
            box.prop(scene, 'loop_defs', text='Defs')
            box.prop(scene, 'loop_layer', text='Layer')
            if spec.get('skirt'):
                box.label(text='Its skirt is not shown here: Try draws it' if MODDER else 'Its skirt is not shown here',
                          icon='INFO')
            col = box.column(align=True)
            for l in spec.get('loops', []):
                r = col.row(align=True)
                r.operator('looped.select', text=l, icon='CURVE_BEZCIRCLE').loop = l
                op = r.operator('looped.garment_loop', text='', icon='X')
                op.loop, op.remove = l, True
            act = active_loop(context)
            if act is not None and act.name not in spec.get('loops', []):
                op = col.operator('looped.garment_loop', text='Add %s to %s' % (act.name, g), icon='ADD')
                op.loop, op.remove = act.name, False
            box.prop(scene, 'loop_seeds', text='Seeds')
            if S.garment_error:
                r = box.row()
                r.alert = True
                r.label(text=S.garment_error, icon='ERROR')
            for l in S.garment_report:
                r = box.row()
                r.alert = not l.startswith(('LOOPCUT', 'EASED'))
                r.label(text=l[:160])
        if MODDER:   # (right under the garment: the panel runs long)
            self.draw_tool(context, layout.box())
        # The loops.
        layout.prop(scene, 'loop_only_garment', text='List only the garment\'s loops')
        layout.template_list('LOOPED_UL_loops', '', loop_coll(), 'objects', scene, 'loop_index', rows=6)
        act = active_loop(context)
        row = layout.row(align=True)
        row.operator('looped.place', text='Place new loop', icon='ADD').replace = False
        row.prop(scene, 'loop_level', toggle=True)
        r = row.row(align=True)
        r.enabled = act is not None
        r.operator('looped.place', text='Re-place active', icon='FILE_REFRESH').replace = True
        if act is not None:
            info = S.cache.get(act.name)
            box = layout.box()
            box.prop(act, 'name', text='Loop')
            box.label(text='Mirrored: drawn on the left (+x), the right its mirror' if act.get('loop_mirror')
                      else 'Round the middle')
            users = [gg for gg, s in S.garments.items() if act.name in s.get('loops', [])]
            box.label(text='Used by: ' + (', '.join(users) if users else 'no garment'))
            if own_loop(act.name):
                col = box.column(align=True)
                col.label(text='M3AT\'s loop: an edit is saved as yours', icon='INFO')
                col.label(text='and moves it in all your garments on it')
            try:
                src = json.loads(act['loop_entry']).get('from') if act.get('loop_entry') else 'placed here'
            except Exception:
                src = '?'
            box.label(text='From: %s%s' % (src, ' (edited, unsaved)' if info and info.changed else ''))
            if info is not None:
                col = box.column(align=True)
                bad = info.error or not info.ok
                text = hem_text(info)
                for part in ([text] if bad else text.split(', ', 2)):
                    r = col.row()
                    r.alert = bool(bad) or ('slip' in part and info.stats and info.stats[3] > SLIP_BAD)
                    r.label(text=part)
                if info.leak:
                    r = col.row()
                    r.alert = True
                    r.label(text='The curve doesn\'t close round the body (LEAK)')
            if context.mode == 'EDIT_MESH':
                col = box.column(align=True)
                col.operator('looped.toggle_corner', icon='SHARPCURVE')
                col.operator('looped.done', icon='CHECKMARK')
                col.label(text='G: move (snaps to the skin)   Subdivide: add a point')
                col.label(text='X > Dissolve Vertices: remove one')
                if act.data.use_mirror_x:
                    col.label(text='X mirror is on: both sides move together')
            else:
                col = box.column(align=True)
                col.operator('looped.edit_points', icon='EDITMODE_HLT')
                r = col.row(align=True)
                r.operator('looped.even')
                r.prop(scene, 'loop_count', text='Points')
                col.operator('looped.level', icon='REMOVE')
                if not act.get('loop_mirror'):
                    col.operator('looped.symmetric', icon='MOD_MIRROR')
                r = col.row(align=True)
                r.operator('looped.duplicate', icon='DUPLICATE')
                r.operator('looped.delete', icon='TRASH')
            sub = box.column(align=True)
            sub.label(text='How the hem follows the curve (unticked: the cutter\'s default;')
            sub.label(text='   slip cost now %g%s)' % (S.lc.PATH_SLIP, ', LOOP_SLIP' if 'LOOP_SLIP' in os.environ else ''))
            p = act.loop_path
            sub.prop(p, 'exact')
            for k in ('snap', 'each', 'off', 'turn', 'cut', 'slip', 'reach', 'slide'):
                r = sub.row(align=True)
                r.prop(p, 'use_' + k)
                rr = r.row(align=True)
                rr.enabled = getattr(p, 'use_' + k)
                rr.prop(p, k, text='')
        # Display and files.
        box = layout.box()
        r = box.row(align=True)
        r.prop(scene, 'loop_show_all', text='All loops')
        r.prop(scene, 'loop_xray', text='Through the body')
        r.prop(scene, 'loop_body_wire', text='Body edges')
        r = box.row(align=True)
        r.scale_y = 1.4
        r.operator('looped.save', text='Save' if MODDER else 'Save loops.json', icon='FILE_TICK')
        r.operator('looped.reload', text='', icon='FILE_REFRESH')
        if S.garments_changed:
            box.label(text='garments.json has unsaved changes' if not MODDER else 'Garments have unsaved changes', icon='INFO')
        if MODDER:
            box.label(text='Library: %s' % USER_LIB)

    def draw_tool(self, context, box):
        scene = context.scene
        box.label(text='Try and build (saves first)', icon='MATCLOTH')
        r = box.row(align=True)
        r.prop(scene, 'loop_try_under', text='Over')
        r = box.row(align=True)
        r.scale_y = 1.3
        r.operator('looped.try_garment', text='Try', icon='RENDER_STILL')
        if S.pictures:
            r.operator('looped.picture', text='Rest').which = 'rest'
            r.operator('looped.picture', text='Posed').which = 'posed'
        box.prop(scene, 'loop_out', text='Build into')
        r = box.row(align=True)
        r.operator('looped.build', text='Build this garment', icon='EXPORT').every = False
        r.operator('looped.build', text='Build all yours').every = True
        j = S.job
        lines = j.lines if j is not None else []
        if j is not None:
            box.label(text='%s: running, %.0f s' % (j.label, time.time() - j.started), icon='SORTTIME')
        elif bpy.data.texts.get(LOG_TEXT):
            lines = bpy.data.texts[LOG_TEXT].as_string().splitlines()
        if lines:
            col = box.column(align=True)
            warn = ('LEAK', 'PATH', 'RINGS', 'SEEDS', 'UNPLANNED', 'UNKNOWN', 'FAILED', 'Error', 'Traceback', 'no ')
            for l in lines[-LOG_LINES:]:
                r = col.row()
                r.alert = any(w in l for w in warn)
                r.label(text=l[:150])
            col.operator('looped.log', icon='TEXT')


# --------------------------------------------------------------------------------------------------------- starting up

CLASSES = (LoopPath, LOOPED_OT_edit_points, LOOPED_OT_done, LOOPED_OT_toggle_corner, LOOPED_OT_symmetric,
           LOOPED_OT_even, LOOPED_OT_level, LOOPED_OT_duplicate, LOOPED_OT_delete, LOOPED_OT_garment_loop, LOOPED_OT_select,
           LOOPED_OT_save, LOOPED_OT_reload, LOOPED_OT_place, LOOPED_OT_new_garment, LOOPED_OT_try, LOOPED_OT_build,
           LOOPED_OT_picture, LOOPED_OT_log, LOOPED_UL_loops, LOOPED_PT_panel)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Object.loop_path = bpy.props.PointerProperty(type=LoopPath)
    T = bpy.types.Scene
    T.loop_garment = bpy.props.EnumProperty(name='Garment', items=garment_items, update=garment_changed,
                                            description='The garment cut on the loops as they are now')
    T.loop_show_garment = bpy.props.BoolProperty(default=True, update=preview_toggled, description='Show the cut garment')
    T.loop_index = bpy.props.IntProperty(update=index_changed)
    T.loop_only_garment = bpy.props.BoolProperty(default=False)
    T.loop_show_all = bpy.props.BoolProperty(default=False, update=redraw_only, description='Draw every loop, faintly')
    T.loop_xray = bpy.props.BoolProperty(default=False, update=redraw_only,
                                         description='Draw the lines through the body too')
    T.loop_body_wire = bpy.props.BoolProperty(default=True, update=body_wire,
                                              description='Show the body\'s edges (a hem on them cuts no triangles)')
    T.loop_level = bpy.props.BoolProperty(name='Level', default=False,
                                          description='Place loops round a limb horizontally, not square to its bone (H while placing)')
    T.loop_count = bpy.props.IntProperty(default=0, min=0, max=200,
                                         description='Points for Even out (0: about one every 1.4 rig units)')
    T.loop_seeds = bpy.props.StringProperty(update=seeds_changed,
                                            description='Bones whose vertices are inside the garment, space-separated '
                                                        '(or bone:share:side, the skin there: spine:0.8:left)')
    T.loop_defs = bpy.props.StringProperty(update=defs_changed,
                                           description='The apparel it is drawn for: ThingDef defNames, space separated')
    T.loop_layer = bpy.props.EnumProperty(items=[(n, n, '') for n in LAYER_NAMES], default='OnSkin', update=layer_changed,
                                          description='How far off the skin it stands, so it goes over what is under it')
    T.loop_out = bpy.props.StringProperty(subtype='DIR_PATH', default=os.environ.get('M3AT_LOOPS_OUT', ''),
                                          description='Your mod\'s M3ATgarments folder (at its root)')
    T.loop_try_under = bpy.props.StringProperty(description='Garments to dress the body in first, for one worn over '
                                                            'them (a coat: Pants BasicShirt), drawn grey')
    S.handlers = [bpy.types.SpaceView3D.draw_handler_add(draw, (), 'WINDOW', 'POST_VIEW')]
    bpy.app.handlers.depsgraph_update_post.append(on_depsgraph)
    bpy.app.handlers.undo_post.append(on_undo)
    bpy.app.handlers.redo_post.append(on_undo)


def start_active(context):
    first = None
    g = garment_name(context)
    if g and gspec(g).get('loops'):
        first = bpy.data.objects.get(gspec(g)['loops'][0])
    if first is None and loop_objects():
        first = loop_objects()[0]
    if first is not None:
        show_only(first)


def prepare(save_copy=True):
    """Everything but the window: saves the editor's copy, readies the body, loads the loops."""
    S.rig_name = os.path.basename(bpy.data.filepath)
    for o in bpy.data.objects:
        if o.mode != 'OBJECT':
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.mode_set(mode='OBJECT')
    if save_copy:
        os.makedirs(os.path.dirname(EDITOR_BLEND), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=EDITOR_BLEND)
    import loop_cut
    S.lc = loop_cut
    b = loop_cut.body
    # The body at rest, unshaped: loops are laid on the rest mesh.
    b.rig.data.pose_position = 'REST'
    if b.me.shape_keys:
        for k in b.me.shape_keys.key_blocks[1:]:
            k.value = 0.0
    garments = json.load(open(GARMENTS_JSON))
    for o in bpy.data.objects:
        if o.name in garments and o.type == 'MESH':
            o.name = o.name + '_was'   # the cut preview takes the garment's name
    scene = bpy.context.scene
    for name in (COLL, PREVIEW_COLL):
        c = bpy.data.collections.get(name)
        if c is None:
            c = bpy.data.collections.new(name)
            scene.collection.children.link(c)
    for o in scene.objects:
        if o is not b.obj:
            o.hide_set(True)
    head = bpy.data.objects.get('Head')
    if head is not None:
        head.hide_set(False)
        head.hide_select = True
    b.obj.color = (0.86, 0.72, 0.62, 1.0)
    b.obj.show_wire = True
    b.obj.show_all_edges = True
    b.obj.hide_select = False
    ts = scene.tool_settings
    ts.use_snap = True
    ts.snap_elements = {'FACE_NEAREST'}
    ts.use_snap_self = False
    ts.use_snap_selectable = True
    load_loops()
    first = os.environ.get('M3AT_LOOPS_GARMENT') or ''
    if first not in S.garments and MODDER:   # (modders: the first of their own garments)
        first = next((g for g in S.garments if not own_garment(g)), '')
    if first not in S.garments:
        first = 'BasicShirt'
    if first in S.garments:
        scene.loop_garment = first
    tick()
    start_active(bpy.context)
    S.garment_due = time.time()


def setup():
    """Runs once Blender's window is up."""
    wm = bpy.context.window_manager
    win = wm.windows[0]
    area = next((a for a in win.screen.areas if a.type == 'VIEW_3D'), None)
    if area is None:
        area = max(win.screen.areas, key=lambda a: a.width * a.height)
        area.type = 'VIEW_3D'
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win, area=area, region=region):
        prepare()
        space = area.spaces.active
        space.shading.type = 'SOLID'
        space.shading.color_type = 'OBJECT'
        space.show_region_ui = True
        rv3d = space.region_3d
        rv3d.view_perspective = 'PERSP'
        rv3d.view_location = (0.0, 0.0, 12.0)
        rv3d.view_distance = 32.0
        from mathutils import Euler
        rv3d.view_rotation = Euler((math.radians(78), 0.0, math.radians(25))).to_quaternion()
    def sidebar_tab():   # the sidebar's tabs only exist once it has been drawn
        for r in area.regions:
            if r.type == 'UI':
                try:
                    r.active_panel_category = 'Loops'
                    r.tag_redraw()
                except Exception:
                    pass
    bpy.app.timers.register(sidebar_tab, first_interval=0.5)
    bpy.app.timers.register(tick, persistent=True)
    print('loop_editor: %d loops, %d garments; editing in %s' % (len(S.file_loops), len(S.garments), EDITOR_BLEND))
    return None


if __name__ == '__main__':
    register()
    bpy.app.timers.register(setup, first_interval=0.2)
