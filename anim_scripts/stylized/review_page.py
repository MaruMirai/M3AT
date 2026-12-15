#!/usr/bin/env python3
"""A review page for re-filmed and fixed clips, in the clip reel's format (clip_reel.py: the same Approve / Reshoot /
Needs fixing buttons and notes, saved by review_server.py), each clip shown with the reviewer's earlier note and what
was done about it, its Humanoid take and, where the fix was for both bodies, its Chibi take beside it.

  python3 anim_scripts/stylized/review_page.py <folder> <spec.json> [--review old_review.json] [--title ...]

spec.json: a list of {"clip": name, "done": what was done, "body": "Humanoid" | "both" | "-", "result": short verdict,
"videos": [[label, path relative to folder], ...], "renders": [[label, path], ...] (optional stills or videos from
Blender)}. Writes <folder>/index.html. Made 2026-12-14 night (4_anim_review) for Maru's review(7) of the Humanoid reel.
"""
import argparse
import html
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clip_reel import REVIEW_BAR, REVIEW_JS, group_of, GROUPS  # noqa: E402

CSS = ("body{background:#1b1b1f;color:#ddd;font:15px sans-serif;margin:20px}h1{margin:0 0 6px}h2{margin:30px 0 8px;"
       "border-top:1px solid #444;padding-top:10px}p{margin:0 0 8px;color:#aaa}.g{display:flex;flex-wrap:wrap;gap:16px}"
       "figure{margin:0;width:880px;background:#222228;padding:8px;border-radius:6px;box-sizing:border-box}"
       ".vids{display:flex;gap:6px;flex-wrap:wrap}.vids div{flex:0 1 430px;min-width:280px}.vids span{font-size:12px;color:#999}"
       "video,img{width:100%;background:#000;border-radius:4px;display:block}"
       "figure.approve{outline:3px solid #3a7d44}figure.reshoot{outline:3px solid #b28704}figure.fix{outline:3px solid #b23a3a}"
       ".rv{margin-top:4px;display:flex;gap:4px}.rv button{flex:1;background:#2a2a30;color:#ccc;border:1px solid #555;"
       "border-radius:3px;padding:3px;cursor:pointer;font-size:12px}.rv button.on{color:#fff}"
       ".rv button.on[data-s=approve]{background:#3a7d44}.rv button.on[data-s=reshoot]{background:#b28704}"
       ".rv button.on[data-s=fix]{background:#b23a3a}figure textarea{width:100%;box-sizing:border-box;margin-top:4px;"
       "background:#111;color:#eee;border:1px solid #555;border-radius:3px;font:13px sans-serif;min-height:44px}"
       "#bar{position:sticky;top:0;z-index:9;background:#1b1b1fee;padding:8px 0;border-bottom:1px solid #444;"
       "display:flex;gap:12px;align-items:center}#bar button{background:#2f6fb2;color:#fff;border:0;border-radius:4px;"
       "padding:6px 16px;font-size:14px;cursor:pointer}#msg{color:#aaa;font-size:13px}"
       "figcaption{font-size:13px;color:#bbb;margin-top:6px;line-height:1.4}figcaption b{color:#fff;font-size:15px}"
       ".was{color:#d8b860}.did{color:#8fd19e}.body{color:#fff;padding:1px 6px;border-radius:3px;font-size:11px;"
       "margin-left:6px;background:#555}a{color:#8ab4f8}nav a{margin-right:10px}")


def media(label, path):
    if path.endswith((".mp4", ".webm")):
        tag = '<video src="%s#t=0.2" controls loop muted playsinline preload=metadata></video>' % html.escape(path)
    else:
        tag = '<a href="%s"><img src="%s" loading=lazy></a>' % (html.escape(path), html.escape(path))
    return '<div><span>%s</span>%s</div>' % (html.escape(label), tag)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("spec")
    ap.add_argument("--review")
    ap.add_argument("--title", default="Humanoid clip reel: Maru's review(7), re-filmed and fixed")
    ap.add_argument("--intro", default="")
    a = ap.parse_args()
    root = os.path.abspath(a.folder)
    spec = json.load(open(a.spec))
    old = json.load(open(a.review)) if a.review else {}
    groups = {}
    for e in spec:
        groups.setdefault(group_of(e["clip"].split("~")[0]), []).append(e)
    h = ["<!DOCTYPE html><meta charset=utf-8><title>%s</title><style>%s</style>" % (html.escape(a.title), CSS),
         "<h1>%s</h1>" % html.escape(a.title)]
    if a.intro:
        h.append("<p>%s</p>" % a.intro)
    h.append(REVIEW_BAR)
    order = [g for g, _ in GROUPS] + ["Other"]
    h.append("<nav>" + "".join('<a href="#g%d">%s</a>' % (i, html.escape(g)) for i, g in enumerate(order) if g in groups) + "</nav>")
    for i, g in enumerate(order):
        if g not in groups:
            continue
        h.append('<h2 id="g%d">%s</h2><div class=g>' % (i, html.escape(g)))
        for e in groups[g]:
            clip = e["clip"]
            was = old.get(clip, {})
            note = was.get("note") or ""
            status = was.get("status") or "not reviewed"
            vids = "".join(media(l, p) for l, p in e.get("videos", []) + e.get("renders", []))
            missing = [p for _, p in e.get("videos", []) + e.get("renders", []) if not os.path.exists(os.path.join(root, p))]
            if missing:
                print("missing for", clip, missing, file=sys.stderr)
            h.append('<figure data-clip="%s"><div class=vids>%s</div><figcaption><b>%s</b><span class=body>%s</span><br>'
                     '<span class=was>Your note (%s): %s</span><br><span class=did>Done: %s</span>%s</figcaption></figure>' % (
                         html.escape(clip), vids, html.escape(clip), html.escape(e.get("body", "")), html.escape(status),
                         html.escape(note) if note else "<i>none</i>", html.escape(e.get("done", "")),
                         ("<br>Result: " + html.escape(e["result"])) if e.get("result") else ""))
        h.append("</div>")
    h.append(REVIEW_JS)
    with open(os.path.join(root, "index.html"), "w") as f:
        f.write("\n".join(h))
    print("page:", os.path.join(root, "index.html"), len(spec), "clips")


if __name__ == "__main__":
    main()
