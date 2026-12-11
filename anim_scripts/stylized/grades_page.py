"""The stylized body's clip grades as a page to open in a browser: grades.tsv (clip, grade, what, when) in the night's
folder, each row with its contact sheet (sheets/<clip>.jpg) and links to its videos found under survey/ (IK on) and
survey_off/ (IK off), and before/after fixes under fixes/.

  python3 grades_page.py <folder>      (writes <folder>/grades.html)"""
import os, sys, glob, html, json
D = sys.argv[1]
rows = [l.rstrip('\n').split('\t') for l in open(os.path.join(D, 'grades.tsv'))][1:]
stats = {}
for f in ('stats_on.json', 'stats_off.json'):
    p = os.path.join(D, f)
    stats[f] = json.load(open(p)) if os.path.exists(p) else {}
def vids(sub, clip):
    return sorted(os.path.relpath(p, D) for p in glob.glob(os.path.join(D, sub, '*', '*', 'clips_%s.mp4' % clip)))
colour = {'fine': '#2e7d32', 'small': '#b28704', 'bad': '#c62828', 'n/a': '#666', 'fixed': '#1565c0'}
order = {'bad': 0, 'small': 1, 'fixed': 2, 'fine': 3, 'n/a': 4}
rows.sort(key=lambda r: (order.get(r[1], 5), r[0]))
count = {}
for r in rows: count[r[1]] = count.get(r[1], 0) + 1
out = ['<!DOCTYPE html><html><head><meta charset="utf-8"><title>Stylized body: clip grades (2026-12-09 night)</title>',
       '<style>body{font:14px sans-serif;margin:16px;background:#fafafa}td{vertical-align:top;padding:6px;border-bottom:1px solid #ddd}'
       'img{max-width:1100px;display:block}.g{color:#fff;padding:2px 8px;border-radius:4px;font-weight:bold}a{margin-right:8px}</style></head><body>',
       '<h1>Stylized body: every clip graded in the game</h1>',
       '<p>Filmed with the <code>clips</code> autotest on <code>Models/unused/chibi_v2_stylized</code>, M3AT_BODYSTYLE=Stylized, the clip laid over the idle '
       '(lying, sitting and travelling clips play upright, without their placing or props). Grades: fine / small issue / bad; '
       '"fixed" means bad or small before tonight\'s StyleArms changes. Stills: 8 through the first play. Jitter: the drawn right elbow, '
       'largest step between frames and its count over 0.03 cells, IK on / off.</p>',
       '<p>Before | after in the game: ' + ' '.join('<a href="%s">%s</a>' % (f, os.path.basename(f)) for f in sorted(glob.glob(os.path.join(D, 'fixes', '*.mp4'))) for f in [os.path.relpath(f, D)])
       + ' ' + ' '.join('<a href="%s">%s</a>' % (os.path.relpath(f, D), os.path.basename(f)) for f in sorted(glob.glob(os.path.join(D, 'fixes', '*.jpg')))) + '</p>',
       '<p>' + ', '.join('%s: %d' % (k, v) for k, v in sorted(count.items(), key=lambda kv: order.get(kv[0], 5))) + '</p><table>']
for r in rows:
    clip, grade, what, when = (r + ['', '', ''])[:4]
    on, off = stats['stats_on.json'].get(clip), stats['stats_off.json'].get(clip)
    jit = ''
    if on: jit = 'step %.3f (%d)' % (on['max_step'], on['steps']) + (' / off %.3f (%d)' % (off['max_step'], off['steps']) if off else '')
    links = ''.join('<a href="%s">IK on</a>' % html.escape(v) for v in vids('survey', clip))
    links += ''.join('<a href="%s">IK off</a>' % html.escape(v) for v in vids('survey_off', clip))
    links += ''.join('<a href="%s">%s</a>' % (html.escape(v), html.escape(os.path.basename(os.path.dirname(os.path.dirname(v))))) for v in vids('fixes', clip))
    links += ''.join('<a href="%s">Blender</a>' % html.escape(os.path.relpath(p, D)) for p in sorted(glob.glob(os.path.join(D, 'blender_*', clip + '.mp4'))))
    sheet = 'sheets/%s.jpg' % clip
    img = '<img src="%s" loading="lazy">' % sheet if os.path.exists(os.path.join(D, sheet)) else ''
    out.append('<tr><td><b>%s</b><br><span class="g" style="background:%s">%s</span><br>%s<br>%s</td><td>%s<br><i>%s</i>%s</td></tr>' % (
        html.escape(clip), colour.get(grade, '#444'), html.escape(grade), html.escape(jit), links, html.escape(what), html.escape(when), img))
out.append('</table></body></html>')
open(os.path.join(D, 'grades.html'), 'w').write('\n'.join(out))
print(len(rows), 'rows')
