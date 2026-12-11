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


def cut(video, start_s, length_s, out):
    subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", "%.3f" % start_s, "-i", video,
                    "-t", "%.3f" % length_s, "-vf", "scale=960:-2", "-an", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "25", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], check=True)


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
    ap.add_argument("--title", default="Stylized body: every clip in the game")
    ap.add_argument("--intro", default="")
    ap.add_argument("--recut", action="store_true")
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
                cut(v, start, end - start, out)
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
    wanted = list(dict.fromkeys(list(grades.keys()) + sorted({base_name(c) for c in picks})))
    if order:
        rank = {c: i for i, c in enumerate(order)}
        wanted.sort(key=lambda c: rank.get(c, 10 ** 6))
    write_page(root, a, wanted, picks, grades, videos)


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
           "figure{margin:0;width:420px}video{width:420px;background:#000;border-radius:4px;display:block}"
           "figcaption{font-size:12px;color:#999;margin-top:3px;line-height:1.35}figcaption b{color:#eee;font-size:14px}"
           ".t{color:#fff;padding:1px 6px;border-radius:3px;font-size:11px;margin-left:6px}a{color:#8ab4f8}"
           ".miss{color:#c88}nav a{margin-right:10px}.was{color:#777}")
    h = ["<!DOCTYPE html><meta charset=utf-8><title>%s</title><style>%s</style>" % (html.escape(a.title), css),
         "<h1>%s</h1>" % html.escape(a.title)]
    if a.intro:
        h.append("<p>%s</p>" % a.intro)
    h.append("<p>%d of %d clips found in the game's videos; each video is the clip's best stretch, cut from the scenario that"
             " played it (its link under the video opens the whole scenario). Hover a video for its controls.</p>" % (seen, len(wanted)))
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
                h.append('<figure><video src="%s" controls loop muted autoplay playsinline preload=metadata></video>'
                         '<figcaption><b>%s</b>%s<br>from <a href="%s">%s</a> at %.1f s (%s)%s</figcaption></figure>' % (
                             html.escape(pk["file"]), html.escape(k), tag, html.escape(pk["video"]),
                             html.escape(os.path.basename(pk["video"])), pk["start"], html.escape(pk["step"]), note))
        h.append("</div>")
    h.append('<h2 id="missing">Not found in any video (%d)</h2><p class=miss>%s</p>' % (
        len(missing), ", ".join(html.escape(m) for m in missing)))
    h.append('<h2 id="whole">Whole scenario videos</h2><p>')
    h.append(" ".join('<a href="%s">%s</a>' % (html.escape(os.path.relpath(v, root)), html.escape(
        os.path.basename(os.path.dirname(os.path.dirname(v))) + "/" + os.path.basename(v))) for v in videos))
    h.append("</p>")
    with open(os.path.join(root, "index.html"), "w") as f:
        f.write("\n".join(h))
    print("page:", os.path.join(root, "index.html"), "-", seen, "of", len(wanted), "clips;", len(missing), "missing")


if __name__ == "__main__":
    main()
