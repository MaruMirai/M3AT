#!/usr/bin/env python3
"""The picking page for the thumbnail cut-out library (cutout_library.py's folders): index.html in the library.

    python3 anim_scripts/cutout_index.py <library folder> [--title "..."]

Every take a card with its bodies side by side (chibi, stylized), each playing its loop over a background picked at the
top (pink, dark, white, grass, checker), filterable by body, action and race, each linking to its folder, still and
check picture. Takes named in <library>/drops.txt ("<take> <body|all> <why>") are listed at the end, not shown.
Stills (cutposes, <library>/stills/<take>/<body>/*.png) and example layouts (<library>/layouts/*.png|mp4) follow.
"""
import argparse
import glob
import html
import json
import os

# take: (action group, race, what it shows)
TAKES = {
    "shoot": ("guns", "human", "Hulk, flak vest and helmet, assault rifle bursts"),
    "revolver": ("guns", "human", "old Fat man, duster and cowboy hat, revolver"),
    "marine": ("guns", "human", "marine armour, helmet off, charge rifle"),
    "minigun": ("guns", "Pigskin", "Hulk Pigskin in cataphract armour, minigun"),
    "lance": ("guns", "Waster", "Waster in recon armour, charge lance"),
    "pistol": ("guns", "Genie", "Genie in a red jacket, autopistol"),
    "shotgun": ("guns", "human", "power armour with helmet, chain shotgun"),
    "sniper": ("guns", "Hussar", "Hussar in parka and tuque, sniper rifle"),
    "reload": ("guns", "human", "flak armour, machine gun: reloading, then firing"),
    "grenade": ("guns", "Impid", "Impid throwing frag grenades"),
    "bow": ("guns", "human", "tribal archer, recurve bow"),
    "swing": ("melee", "Yttakin", "Yttakin, longsword at sandbags"),
    "spear": ("melee", "Highmate", "Highmate in tribal wear and war veil, spear"),
    "punch": ("melee", "Dirtmole", "Hulk Dirtmole punching bare-handed"),
    "plasma": ("melee", "Highmate", "Highmate in a royal robe and coronet, plasma sword"),
    "zeus": ("melee", "human", "elder knight in prestige armour, zeushammer"),
    "axe": ("melee", "Neanderthal", "Neanderthal in a war mask, axe"),
    "knife": ("melee", "Sanguophage", "Sanguophage in a red duster, gladius"),
    "run": ("moving", "human", "woman sprinting, green jacket"),
    "runchild": ("moving", "child", "child sprinting, pigtails (a child: the same on both bodies)"),
    "walk": ("moving", "human", "woman walking in a dress and sun hat"),
    "winter": ("moving", "human", "bearded man walking in parka and tuque"),
    "jog": ("moving", "Yttakin", "Yttakin jogging with a spear"),
    "wade": ("moving", "human", "tribal archer wading through shallow water"),
    "swim": ("moving", "human", "swimming"),
    "crawl": ("moving", "human", "wounded soldier crawling"),
    "carry": ("moving", "Genie", "rescuer carrying a downed Genie"),
    "haul": ("work", "human", "hauling a stack of wood"),
    "chop": ("work", "Neanderthal", "Neanderthal felling a tree (tree not cut)"),
    "mine": ("work", "human", "miner with a pickaxe"),
    "cook": ("work", "Sanguophage", "Sanguophage roasting at a campfire"),
    "smith": ("work", "human", "Hulk smith hammering at a forge"),
    "tailor": ("work", "human", "older woman sewing at a tailoring bench"),
    "wave": ("life", "human", "waving and chatting at the camera"),
    "eat": ("life", "human", "Fat man in a cowboy hat eating a meal"),
    "fall": ("life", "human", "soldier knocked out, falling"),
    "harp": ("life", "Highmate", "Highmate playing the harp"),
    "drum": ("life", "Neanderthal", "Neanderthal drumming"),
    "talk": ("life", "Impid", "two chatting"),
    "kiiro": ("melee", "Kiiro", "Kiiro (cat ears, tail), two-handed sword"),
    "kiirogun": ("guns", "Kiiro", "Kiiro maid, SMG"),
    "milira": ("melee", "Milira", "Milira (wings, halo), spear"),
    "miliwalk": ("moving", "Milira", "Milira walking, wings"),
    "miho": ("guns", "Miho", "Miho (fox), pistol"),
    "ratkin": ("moving", "Ratkin", "Ratkin sprinting in a summer dress and straw hat"),
    "ratkingun": ("guns", "Ratkin", "Ratkin rifleman"),
    "wolfein": ("melee", "Wolfein", "Wolfein maid with a longsword"),
    "maru": ("moving", "Maru", "Maru walking in a hunting coat"),
    "wardog": ("guns", "War Dog", "War Dog (Cane Bellum) soldier, rifle"),
}
BODIES = ["chibi", "mainview", "mainview_flash", "mainview_flash4", "stylized"]   # (mainview: chibi takes from the main view, with the in-game screen-space outline, 2026-12-13)

# Families of takes named by a pattern (2026-12-11): one Wolfein felling a tree in many hairstyles, many pistol shooters.
PISTOL_WHO = {"genie": ("Genie", "Genie in a red jacket"), "cowgirl": ("human", "cowgirl in a duster and cowboy hat"),
              "soldier": ("Hussar", "Hussar soldier, flak vest and helmet"), "impid": ("Impid", "Impid in power armour"),
              "sanguophage": ("Sanguophage", "Sanguophage in a red duster"), "yttakin": ("Yttakin", "Yttakin in a blue jacket"),
              "parka": ("human", "bearded man in parka and tuque"), "tribal": ("Neanderthal", "Neanderthal in tribal wear")}


def take_of(t):
    if t.startswith("wolfchop_"):
        hair = t[len("wolfchop_"):]
        return ("work", "Wolfein", "the same Wolfein felling a tree (tree left out), hair: " + ("her own" if hair == "own" else hair))
    if t.startswith("wave_"):
        return ("life", "human", "the same woman waving and chatting, bare-headed, hair: " + t[len("wave_"):])
    if t.startswith("pistol_") and t[len("pistol_"):] in PISTOL_WHO:
        race, what = PISTOL_WHO[t[len("pistol_"):]]
        return ("guns", race, what + ", autopistol")
    return ("other", "human", t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("library")
    ap.add_argument("--title", default="M3AT thumbnail cut-outs")
    a = ap.parse_args()
    lib = a.library
    drops = {}
    if os.path.exists(os.path.join(lib, "drops.txt")):
        for line in open(os.path.join(lib, "drops.txt")):
            parts = line.strip().split(None, 2)
            if len(parts) >= 2 and not line.startswith("#"):
                drops[(parts[0], parts[1])] = parts[2] if len(parts) > 2 else ""
    takes = sorted({os.path.basename(os.path.dirname(os.path.dirname(p))) for p in glob.glob(os.path.join(lib, "*", "*", "info.json"))},
                   key=lambda t: (list(TAKES).index(t) if t in TAKES else 900 if t.startswith(("wolfchop_", "pistol_", "wave_")) else 999, t))
    cards = []
    groups, races = set(), set()
    for t in takes:
        group, race, what = TAKES.get(t) or take_of(t)
        cells = []
        for b in BODIES:
            info_p = os.path.join(lib, t, b, "info.json")
            if not os.path.exists(info_p) or (t, b) in drops or (t, "all") in drops:
                continue
            info = json.load(open(info_p))
            base = f"{t}/{b}/{t}_{b}"
            cells.append(f'<div class="cell" data-body="{b}"><img loading="lazy" src="{base}_half.webp" data-full="{base}.webp" data-still="{base}_still.png">'
                         f'<div class="cap">{b} &middot; {info["seconds"]} s loop, {"one-shot, not a loop" if info["seam"] < 0 else "seam " + str(info["seam"])} &middot; '
                         f'<a href="{t}/{b}/">folder</a> <a href="{base}.webp">webp</a> <a href="{base}.apng">apng</a> '
                         f'<a href="{base}_still.png">still</a> <a href="{base}_check.png">check</a></div></div>')
        if not cells:
            continue
        groups.add(group)
        races.add(race)
        cards.append(f'<section class="card" data-group="{group}" data-race="{html.escape(race)}"><h3>{t} <small>{html.escape(what)}</small></h3>'
                     f'<div class="pair">{"".join(cells)}</div></section>')
    stills = []
    for p in sorted(glob.glob(os.path.join(lib, "stills", "*", "*", "*.png"))):
        rel = os.path.relpath(p, lib)
        parts = rel.split(os.sep)
        stills.append(f'<figure class="cell" data-body="{parts[2]}"><a href="{rel}"><img loading="lazy" src="{rel}" style="height:260px"></a>'
                      f'<figcaption>{parts[1]} &middot; {parts[2]} &middot; {os.path.splitext(parts[3])[0]}</figcaption></figure>')
    layouts = []
    names = sorted({os.path.basename(p)[:-4] for p in glob.glob(os.path.join(lib, "layouts", "*.mp4"))}
                   | {os.path.basename(p)[:-4] for p in glob.glob(os.path.join(lib, "layouts", "*.png")) if not p.endswith("_first.png")})
    for p in [os.path.join(lib, "layouts", n + e) for n in names for e in (".png", ".mp4") if os.path.exists(os.path.join(lib, "layouts", n + e))]:
        rel = os.path.relpath(p, lib)
        tag = (f'<video src="{rel}" autoplay loop muted playsinline style="width:640px"></video>' if p.endswith(".mp4")
               else f'<a href="{rel}"><img src="{rel}" style="width:640px"></a>')
        layouts.append(f'<figure>{tag}<figcaption>{os.path.basename(p)} ({os.path.getsize(p) // 1024} KB)</figcaption></figure>')
    dropped = "".join(f"<li>{html.escape(t)} ({b}): {html.escape(w)}</li>" for (t, b), w in sorted(drops.items()))
    buttons = lambda kind, vals: "".join(f'<button onclick="filt(\'{kind}\',\'{v}\')">{html.escape(v)}</button>' for v in ["all"] + sorted(vals))
    page = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{html.escape(a.title)}</title>
<style>
body{{font:14px sans-serif;margin:0;background:#1b1b20;color:#eee}}
header{{padding:8px 14px;position:sticky;top:0;background:#111;z-index:2;line-height:2}}
button{{margin-right:4px}} a{{color:#9cf}}
.stage{{padding:12px;display:flex;flex-wrap:wrap;gap:14px}}
.card{{background:rgba(0,0,0,.35);border-radius:8px;padding:6px 10px}}
.card h3{{margin:2px 0 6px;font-size:15px}} .card small{{font-weight:normal;color:#bbb}}
.pair{{display:flex;gap:10px;align-items:flex-end}}
.cell{{text-align:center}} .cell img{{height:var(--h,300px);display:block;margin:auto}}
.cap{{font-size:11px;color:#ccc;max-width:320px}}
.pink{{background:#ff00c8}}.white{{background:#fafafa}}.grass{{background:linear-gradient(#7ab4e8,#9cc8ee 35%,#5d8f3a 36%,#47712b) fixed}}
.check{{background:repeating-conic-gradient(#bbb 0 25%,#888 0 50%) 0 0/24px 24px}}.dark{{background:#26262c}}
h2{{padding:0 14px}}
</style></head><body>
<header>Background: <button onclick="bg('pink')">pink</button><button onclick="bg('dark')">dark</button><button onclick="bg('white')">white</button><button onclick="bg('grass')">grass</button><button onclick="bg('check')">checker</button>
&nbsp; Body: {buttons('body', BODIES)} &nbsp; Size: <button onclick="size(220)">S</button><button onclick="size(300)">M</button><button onclick="size(460)">L</button>
<button onclick="full()">full-size loops</button><button onclick="stills()">stills instead</button>
&nbsp; <button onclick="reshot()" style="font-weight:bold">Reshot only (main view beside old)</button><button onclick="everything()">show all</button><br>
Action: {buttons('group', groups)} &nbsp; Race: {buttons('race', races)}</header>
<p style="padding:0 14px">{len(cards)} takes. Each loop is seamless (the seam is the jump at the loop point in that take's own typical frame-to-frame change: under about 1 is invisible). Every frame, the full-size WebP/APNG and a still are in each take's folder.</p>
<h2 class="extra">Example layouts (1280x720: the still PNG, then its seamless animated loop as MP4; GIFs under 1 MB beside them in layouts/)</h2><div class="stage extra">{''.join(layouts) or '<p>none</p>'}</div>
<h2>Every take</h2><div class="stage dark" id="stage">{''.join(cards)}</div>
<h2 class="extra">Stills (2560x1440 photos, cut out)</h2><div class="stage dark extra" id="stills">{''.join(stills) or '<p>none</p>'}</div>
<h2>Dropped</h2><ul>{dropped or '<li>none</li>'}</ul>
<script>
const f={{body:'all',group:'all',race:'all'}};
function filt(k,v){{f[k]=v;
 document.querySelectorAll('.card').forEach(c=>{{const ok=(f.group=='all'||c.dataset.group==f.group)&&(f.race=='all'||c.dataset.race==f.race);
  let any=false;c.querySelectorAll('.cell').forEach(x=>{{const s=f.body=='all'||x.dataset.body==f.body;x.style.display=s?'':'none';any=any||s;}});
  c.style.display=ok&&any?'':'none';}});
 document.querySelectorAll('#stills .cell').forEach(x=>x.style.display=(f.body=='all'||x.dataset.body==f.body)?'':'none');}}
// The takes filmed again from the main view (in-game outlines), each beside its old chibi version; nothing else.
function reshot(){{document.querySelectorAll('.extra').forEach(e=>e.style.display='none');
 document.querySelectorAll('.card').forEach(c=>{{const has=c.querySelector('.cell[data-body="mainview"]')!=null;c.style.display=has?'':'none';
  c.querySelectorAll('.cell').forEach(x=>x.style.display=(x.dataset.body=='mainview'||x.dataset.body=='chibi')?'':'none');}});
 window.scrollTo(0,document.getElementById('stage').offsetTop-80);}}
function everything(){{document.querySelectorAll('.extra').forEach(e=>e.style.display='');f.body='all';f.group='all';f.race='all';filt('body','all');}}
function bg(c){{document.getElementById('stage').className='stage '+c;document.getElementById('stills').className='stage '+c;}}
function size(h){{document.documentElement.style.setProperty('--h',h+'px');}}
function full(){{document.querySelectorAll('.card img').forEach(i=>i.src=i.dataset.full);}}
function stills(){{document.querySelectorAll('.card img').forEach(i=>i.src=i.dataset.still);}}
bg('grass');
if(location.hash=='#reshot')reshot();
</script></body></html>"""
    open(os.path.join(lib, "index.html"), "w").write(page)
    print("wrote", os.path.join(lib, "index.html"), len(cards), "takes,", len(stills), "stills,", len(layouts), "layouts")


if __name__ == "__main__":
    main()
