#!/usr/bin/env python3
"""Cuts autotest videos into one short video per clip and writes a page that plays them all.

Every rendered autotest video has a `<video>.mp4.clips.txt` beside it (AutoTest.ClipsLine, AUTOTEST builds since
2026-12-11): a line per frame, `frame tick step clip=weight ...`, the clips posed in that frame and their most weight.
For each clip this finds its stretches in every video (weight over a threshold, short gaps closed), picks the best one
(long enough, the clip strong and not shared with many others, a take named for it first), cuts it out with a little
before and after, and writes index.html: a dark page of looping videos, one per clip, grouped, with the grades of an
earlier review beside them when given.

  python3 anim_scripts/stylized/clip_reel.py <folder with runs> [--grades grades.tsv] [--clips anim.txt] [--title ...]

Writes <folder>/clips/*.mp4, <folder>/picks.json and <folder>/index.html. Videos without a .clips.txt are listed on
the page as whole-scenario videos only.
"""
import argparse
import html
import json
import os
import re
import subprocess
import sys
from collections import defaultdict

FPS = 30
LEAD = 0.6        # seconds kept before a stretch
TAIL = 0.6        # and after
LONGEST = 7.0     # seconds of the stretch itself kept at most
GAP = 12          # frames: stretches this close are one
THRESHOLD = 0.45  # weight for a frame to count

# Clips under every figure most of the time: never what a stretch is "of" unless it is the clip asked for.
BASE = {"idle", "idle_m", "walk", "walk_m", "run1", "run2", "run3", "run4", "run5", "run6"}

# Exported but never played by the game (dev_notes/clips.md): left off the page.
UNPLAYED = {"cover", "carry_tail_shiver"}


def base_name(clip):
    return clip.split("~")[0]


def read_clips(path):
    frames = []
    with open(path) as f:
        for line in f:
            p = line.split()
            if len(p) < 3:
                continue
            seen = {}
            for kv in p[3:]:
                k, _, v = kv.rpartition("=")
                try:
                    seen[k] = float(v)
                except ValueError:
                    pass
            frames.append((int(p[0]), int(p[1]), p[2], seen))
    return frames


def stretches(frames, clip):
    """(first, last) frame indices (0-based into frames) where clip is posed, gaps under GAP closed."""
    runs = []
    start = None
    last = None
    for i, (_, _, _, seen) in enumerate(frames):
        if seen.get(clip, 0.0) >= THRESHOLD:
            if start is None:
                start = i
            elif i - last > GAP:
                runs.append((start, last))
                start = i
            last = i
    if start is not None:
        runs.append((start, last))
    return runs


def score(frames, a, b, clip, video_name):
    length = (b - a + 1) / FPS
    if length < 0.25:
        return -1
    w = sum(frames[i][3].get(clip, 0.0) for i in range(a, b + 1)) / (b - a + 1)
    # how many other (non-base) clips share the stretch strongly: fewer is clearer
    others = 0.0
    for i in range(a, b + 1):
        others += sum(1 for k, v in frames[i][3].items() if v >= THRESHOLD and k != clip and base_name(k) not in BASE)
    others /= (b - a + 1)
    s = min(length, 4.0) * w / (1.0 + 0.35 * others)
    stem = video_name.lower()
    bc = base_name(clip).lower()
    if bc in stem or any(part and part in stem for part in bc.split("_")[:1] if len(part) > 3):
        s *= 1.3
    if stem.startswith("film_"):
        s *= 1.15   # (the takes are framed close on one pawn)
    return s


def probe_size(video):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames",
                              "-of", "csv=p=0", video], capture_output=True, text=True).stdout.strip()
        return int(out)
    except Exception:
        return 0


def cut(video, start_s, length_s, out, width=0, crf=20):
    """width 0 keeps the run's own size (1600x900 from the autotest); the first page (Dec 11) cut at 960 and crf 25,
    which Maru found too soft to judge by."""
    scale = ["-vf", "scale=%d:-2" % width] if width else []
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", "%.3f" % start_s, "-i", video,
                    "-t", "%.3f" % length_s] + scale + ["-an", "-c:v", "libx264", "-preset", "medium",
                    "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], check=True)


def clip_order(anim):
    """Clip names in anim.txt's order."""
    names = []
    if anim and os.path.exists(anim):
        with open(anim) as f:
            for line in f:
                if line.startswith("clip "):
                    names.append(line.split()[1])
    return names


GROUPS = [
    ("Getting about", r"^(walk|run\d|idle|limp|hop|crawl|wade|swim|tread|jump|land|bend)"),
    ("Drafted and weapons", r"^(drafted|draw_|hip_|shield|reload|throw|aim)"),
    ("Fighting and hits", r"^(melee|flinch|reel|daze|duck|dive|roll|cower|hunker|cover|toss|snowball)"),
    ("Carrying", r"^(carr)"),
    ("Work", r"^(work_|cast)"),
    ("Eating, drugs, reading", r"^(eat|smoke|pill|read|drunk)"),
    ("Social and life", r"^(talk|teach|wave|sad|lead|kiss|wed_|rub|burning|hurt_|dress_|pool_|lovin|spoon)"),
    ("Lying, falling, bodies", r"^(sleep|downed|dead|die|ragdoll|knockdown|getup|lie|sit|caged|tied|baby)"),
]


def group_of(clip):
    for name, rx in GROUPS:
        if re.match(rx, clip):
            return name
    return "Other"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--grades")
    ap.add_argument("--clips", help="anim.txt, for the clip list and order")
    ap.add_argument("--title", default="Humanoid body: every clip in the game")
    ap.add_argument("--intro", default="")
    ap.add_argument("--recut", action="store_true")
    ap.add_argument("--width", type=int, default=0, help="cut videos to this width (0: the run's own)")
    ap.add_argument("--crf", type=int, default=20)
    a = ap.parse_args()
    root = os.path.abspath(a.folder)
    out_dir = os.path.join(root, "clips")
    os.makedirs(out_dir, exist_ok=True)

    videos = []
    for dirpath, _, files in os.walk(os.path.join(root, "runs")):
        for fn in files:
            if fn.endswith(".mp4"):
                videos.append(os.path.join(dirpath, fn))
    videos.sort()

    # candidates per clip
    cands = defaultdict(list)
    for v in videos:
        side = v + ".clips.txt"
        if not os.path.exists(side):
            continue
        frames = read_clips(side)
        if not frames:
            continue
        names = set()
        for f in frames:
            names.update(f[3].keys())
        stem = os.path.splitext(os.path.basename(v))[0]
        for clip in names:
            if base_name(clip) in UNPLAYED:
                continue
            # (the quick test's map has corpses lying off camera, posed every frame: their poses only from the corpses run)
            if base_name(clip) == "dead" and "corpse" not in stem:
                continue
            for s0, s1 in stretches(frames, clip):
                sc = score(frames, s0, s1, clip, stem)
                if sc > 0:
                    cands[clip].append((sc, v, s0, s1, frames[s0][2]))

    picks = {}
    for clip, cs in cands.items():
        cs.sort(key=lambda c: -c[0])
        sc, v, s0, s1, step = cs[0]
        start = max(0.0, s0 / FPS - LEAD)
        end = min(s1 / FPS, s0 / FPS + LONGEST) + TAIL
        frames_total = probe_size(v)
        if frames_total:
            end = min(end, frames_total / FPS)
        safe = re.sub(r"[^A-Za-z0-9_.-]", "-", clip)
        out = os.path.join(out_dir, safe + ".mp4")
        if a.recut or not os.path.exists(out):
            try:
                cut(v, start, end - start, out, a.width, a.crf)
            except subprocess.CalledProcessError as e:
                print("cut failed", clip, e, file=sys.stderr)
                continue
        picks[clip] = {"video": os.path.relpath(v, root), "file": os.path.relpath(out, root), "start": round(start, 2),
                       "seconds": round(end - start, 2), "step": step, "score": round(sc, 2),
                       "others": len(cs) - 1}
    with open(os.path.join(root, "picks.json"), "w") as f:
        json.dump(picks, f, indent=1, sort_keys=True)

    grades = {}
    if a.grades and os.path.exists(a.grades):
        with open(a.grades) as f:
            next(f)
            for line in f:
                p = line.rstrip("\n").split("\t")
                if len(p) >= 3:
                    grades[p[0]] = (p[1], p[2])

    order = clip_order(a.clips)
    wanted = [c for c in dict.fromkeys(list(grades.keys()) + sorted({base_name(c) for c in picks})) if c not in UNPLAYED]
    if order:
        rank = {c: i for i, c in enumerate(order)}
        wanted.sort(key=lambda c: rank.get(c, 10 ** 6))
    write_page(root, a, wanted, picks, grades, videos)


# Review: each clip marked approve, reshoot or fix (the last two with a note). Save writes review.json beside the page
# when the page is served by anim_scripts/review_server.py (POST /save); opened as a file it downloads review.json
# instead. Clips approved in the saved review are hidden. Unsaved marks are kept in the browser (localStorage).
REVIEW_BAR = ('<div id=bar><button id=save>Save</button><label><input type=checkbox id=showok> show approved</label>'
              '<span id=count></span><span id=msg></span></div>')
REVIEW_JS = r"""<script>
const KEY = 'review:' + location.pathname;
let saved = {}, marks = {};
const figs = [...document.querySelectorAll('figure[data-clip]')];
function draw() {
  const show = document.getElementById('showok').checked;
  let n = {approve: 0, reshoot: 0, fix: 0};
  for (const f of figs) {
    const c = f.dataset.clip, m = marks[c] || {};
    f.className = m.status || '';
    if (m.status) n[m.status]++;
    f.querySelectorAll('.rv button').forEach(b => b.classList.toggle('on', b.dataset.s === m.status));
    const t = f.querySelector('textarea');
    t.style.display = m.status && m.status !== 'approve' ? '' : 'none';
    if (document.activeElement !== t) t.value = m.note || '';
    f.style.display = (saved[c] && saved[c].status === 'approve' && !show) ? 'none' : '';
  }
  document.getElementById('count').textContent =
    `${n.approve} approved, ${n.reshoot} to reshoot, ${n.fix} to fix, ${figs.length - n.approve - n.reshoot - n.fix} unmarked`;
}
function keep() { localStorage.setItem(KEY, JSON.stringify(marks)); draw(); }
for (const f of figs) {
  const rv = document.createElement('div'); rv.className = 'rv';
  for (const [s, label] of [['approve', 'Approve'], ['reshoot', 'Reshoot'], ['fix', 'Needs fixing']]) {
    const b = document.createElement('button'); b.dataset.s = s; b.textContent = label;
    b.onclick = () => {
      const c = f.dataset.clip, m = marks[c] || {};
      if (m.status === s) delete m.status; else m.status = s;
      m.when = new Date().toISOString().slice(0, 16);
      if (!m.status && !m.note) delete marks[c]; else marks[c] = m;
      keep();
      if (m.status && m.status !== 'approve') f.querySelector('textarea').focus();
    };
    rv.appendChild(b);
  }
  const t = document.createElement('textarea'); t.placeholder = 'What is wrong, or what to film';
  t.oninput = () => { const c = f.dataset.clip; marks[c] = marks[c] || {}; marks[c].note = t.value; keep(); };
  f.appendChild(rv); f.appendChild(t);
}
document.getElementById('showok').onchange = draw;
document.getElementById('save').onclick = async () => {
  const body = JSON.stringify(marks, null, 1), msg = document.getElementById('msg');
  try {
    const r = await fetch('save', {method: 'POST', headers: {'Content-Type': 'application/json'}, body});
    if (!r.ok) throw new Error(r.status);
    saved = JSON.parse(body); localStorage.removeItem(KEY);
    msg.textContent = 'Saved to review.json at ' + new Date().toLocaleTimeString();
  } catch (e) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([body], {type: 'application/json'})); a.download = 'review.json'; a.click();
    saved = JSON.parse(body);
    msg.textContent = 'Not served by review_server.py: review.json downloaded instead (move it beside this page).';
  }
  draw();
};
(async () => {
  try { const r = await fetch('review.json', {cache: 'no-store'}); if (r.ok) saved = await r.json(); } catch (e) {}
  marks = Object.assign(JSON.parse(JSON.stringify(saved)), JSON.parse(localStorage.getItem(KEY) || '{}'));
  draw();
})();
</script>"""


def write_page(root, a, wanted, picks, grades, videos):
    colours = {"fine": "#3a7d44", "small": "#b28704", "fixed": "#2f6fb2", "bad": "#b23a3a", "n/a": "#666",
               "not filmed": "#7a3a7a"}
    by_group = defaultdict(list)
    for clip in wanted:
        by_group[group_of(clip)].append(clip)
    missing = [c for c in wanted if c not in picks and not any(base_name(k) == c for k in picks)]
    seen = len(wanted) - len(missing)
    css = ("body{background:#1b1b1f;color:#ddd;font:15px sans-serif;margin:20px}h1{margin:0 0 6px}h2{margin:30px 0 8px;"
           "border-top:1px solid #444;padding-top:10px}p{margin:0 0 8px;color:#aaa}.g{display:flex;flex-wrap:wrap;gap:12px}"
           "figure{margin:0;width:560px}video{width:560px;background:#000;border-radius:4px;display:block}"
           "figure.approve{outline:3px solid #3a7d44}figure.reshoot{outline:3px solid #b28704}figure.fix{outline:3px solid #b23a3a}"
           ".rv{margin-top:4px;display:flex;gap:4px}.rv button{flex:1;background:#2a2a30;color:#ccc;border:1px solid #555;"
           "border-radius:3px;padding:3px;cursor:pointer;font-size:12px}.rv button.on{color:#fff}"
           ".rv button.on[data-s=approve]{background:#3a7d44}.rv button.on[data-s=reshoot]{background:#b28704}"
           ".rv button.on[data-s=fix]{background:#b23a3a}figure textarea{width:100%;box-sizing:border-box;margin-top:4px;"
           "background:#111;color:#eee;border:1px solid #555;border-radius:3px;font:13px sans-serif;min-height:44px}"
           "#bar{position:sticky;top:0;z-index:9;background:#1b1b1fee;padding:8px 0;border-bottom:1px solid #444;"
           "display:flex;gap:12px;align-items:center}#bar button{background:#2f6fb2;color:#fff;border:0;border-radius:4px;"
           "padding:6px 16px;font-size:14px;cursor:pointer}#msg{color:#aaa;font-size:13px}"
           "figcaption{font-size:12px;color:#999;margin-top:3px;line-height:1.35}figcaption b{color:#eee;font-size:14px}"
           ".t{color:#fff;padding:1px 6px;border-radius:3px;font-size:11px;margin-left:6px}a{color:#8ab4f8}"
           ".miss{color:#c88}nav a{margin-right:10px}.was{color:#777}")
    h = ["<!DOCTYPE html><meta charset=utf-8><title>%s</title><style>%s</style>" % (html.escape(a.title), css),
         "<h1>%s</h1>" % html.escape(a.title)]
    if a.intro:
        h.append("<p>%s</p>" % a.intro)
    h.append("<p>%d of %d clips found in the game's videos; each video is the clip's best stretch, cut from the scenario that"
             " played it (its link under the video opens the whole scenario). Click a video to play it.</p>" % (seen, len(wanted)))
    h.append(REVIEW_BAR)
    h.append("<nav>" + "".join('<a href="#%s">%s</a>' % (re.sub(r"\W", "", g), html.escape(g)) for g, _ in GROUPS + [("Other", "")]
                               if by_group.get(g)) + '<a href="#missing">Not found</a><a href="#whole">Whole videos</a></nav>')
    for g, _ in GROUPS + [("Other", "")]:
        clips = by_group.get(g)
        if not clips:
            continue
        h.append('<h2 id="%s">%s</h2><div class=g>' % (re.sub(r"\W", "", g), html.escape(g)))
        for clip in clips:
            keys = [k for k in sorted(picks) if base_name(k) == clip]
            if not keys:
                continue
            for k in keys:
                pk = picks[k]
                grade = grades.get(clip)
                tag = ""
                if grade:
                    tag = '<span class=t style="background:%s" title="grade in the Dec 9 night review">%s</span>' % (
                        colours.get(grade[0], "#555"), html.escape(grade[0]))
                note = '<br><span class=was>Dec 9: %s</span>' % html.escape(grade[1]) if grade and grade[1] else ""
                if os.path.basename(pk["video"]).startswith("clips_"):
                    note = '<br><span class=miss>no scenario plays it: shown over the idle from the waist up, without props</span>' + note
                h.append('<figure data-clip="%s"><video src="%s#t=0.3" controls loop muted playsinline preload=metadata></video>'
                         '<figcaption><b>%s</b>%s<br>from <a href="%s">%s</a> at %.1f s (%s)%s</figcaption></figure>' % (
                             html.escape(k), html.escape(pk["file"]), html.escape(k), tag, html.escape(pk["video"]),
                             html.escape(os.path.basename(pk["video"])), pk["start"], html.escape(pk["step"]), note))
        h.append("</div>")
    h.append('<h2 id="missing">Not found in any video (%d)</h2><p class=miss>%s</p>' % (
        len(missing), ", ".join(html.escape(m) for m in missing)))
    h.append('<h2 id="whole">Whole scenario videos</h2><p>')
    h.append(" ".join('<a href="%s">%s</a>' % (html.escape(os.path.relpath(v, root)), html.escape(
        os.path.basename(os.path.dirname(os.path.dirname(v))) + "/" + os.path.basename(v))) for v in videos))
    h.append("</p>")
    h.append(REVIEW_JS)
    with open(os.path.join(root, "index.html"), "w") as f:
        f.write("\n".join(h))
    print("page:", os.path.join(root, "index.html"), "-", seen, "of", len(wanted), "clips;", len(missing), "missing")


if __name__ == "__main__":
    main()
